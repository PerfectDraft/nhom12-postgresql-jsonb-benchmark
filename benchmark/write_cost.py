"""write_cost.py — tự động đo chi phí INSERT / UPDATE / VACUUM trên 5 cấu hình index (Bước 4)."""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import time

import psycopg

from bench import drop_secondary_indexes
from db_env import BENCH_DIR, RESULTS_DIR, get_dsn, validate_identifier

WRITE_CONFIGS = {
    "C0_none": [],
    "C1_gin_ops_fastupdate_on": [
        "CREATE INDEX {t}_gin_ops ON {t} USING gin (data) WITH (fastupdate = on)"
    ],
    "C1_gin_ops_fastupdate_off": [
        "CREATE INDEX {t}_gin_ops ON {t} USING gin (data) WITH (fastupdate = off)"
    ],
    "C2_gin_path": [
        "CREATE INDEX {t}_gin_path ON {t} USING gin (data jsonb_path_ops)"
    ],
    "C3_btree_expr": [
        "CREATE INDEX {t}_brand ON {t} ((data->>'brand'))",
        "CREATE INDEX {t}_category ON {t} ((data->>'category'))",
        "CREATE INDEX {t}_color ON {t} ((data->>'color'))",
        "CREATE INDEX {t}_price ON {t} (((data->>'price')::numeric))",
    ],
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Đo chi phí ghi INSERT / UPDATE / VACUUM.")
    parser.add_argument(
        "table",
        nargs="?",
        default="products_1m",
        help="Tên bảng để đo chi phí ghi (mặc định: products_1m)",
    )
    parser.add_argument(
        "--reps",
        type=int,
        default=3,
        help="Số lần lặp mỗi cấu hình để lấy trung vị (mặc định: 3)",
    )
    return parser.parse_args()


def timed_rollback_op(conn: psycopg.Connection, cur: psycopg.Cursor, sql: str) -> float:
    """Chạy một câu DML trong transaction rồi ROLLBACK, trả về thời gian tính bằng ms."""
    t0 = time.perf_counter()
    cur.execute(sql)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    conn.rollback()
    return elapsed_ms


def main() -> None:
    args = parse_args()
    table = validate_identifier(args.table)
    reps = max(1, args.reps)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    init_sql = (BENCH_DIR / "01_init_func.sql").read_text(encoding="utf-8")
    out_csv = RESULTS_DIR / f"write_cost_{table}.csv"
    out_raw = RESULTS_DIR / f"write_cost_{table}_raw.json"

    insert_sql = f"INSERT INTO {table} (data) SELECT gen_product(g) FROM generate_series(1, 10000) g"
    update_price_sql = (
        f"UPDATE {table} "
        "SET data = jsonb_set(data, '{price}', to_jsonb(round((random()*10000)::numeric, 2))) "
        "WHERE id <= 10000"
    )
    update_rating_sql = (
        f"UPDATE {table} "
        "SET data = jsonb_set(data, '{rating}', to_jsonb(round((1 + random()*4)::numeric, 1))) "
        "WHERE id <= 10000"
    )
    vacuum_sql = f"VACUUM {table}"

    raw_log: dict[str, list[dict[str, float]]] = {}

    with (
        psycopg.connect(get_dsn(), autocommit=True) as conn,
        conn.cursor() as cur,
        out_csv.open("w", newline="", encoding="utf-8") as fcsv,
    ):
        cur.execute(init_sql)
        writer = csv.writer(fcsv)
        writer.writerow(
            ["config", "insert_10k_ms", "update_price_ms", "update_rating_ms", "vacuum_ms", "reps"]
        )

        for cfg, ddls in WRITE_CONFIGS.items():
            print(f"=== write_cost: {cfg} ===")
            conn.autocommit = True
            drop_secondary_indexes(cur, table)
            for ddl in ddls:
                cur.execute(ddl.replace("{t}", table))
            cur.execute(f"VACUUM ANALYZE {table}")

            runs: list[dict[str, float]] = []
            for rep in range(1, reps + 1):
                conn.autocommit = False
                ins_ms = timed_rollback_op(conn, cur, insert_sql)
                upd_price_ms = timed_rollback_op(conn, cur, update_price_sql)
                upd_rating_ms = timed_rollback_op(conn, cur, update_rating_sql)

                conn.autocommit = True
                t0 = time.perf_counter()
                cur.execute(vacuum_sql)
                vac_ms = (time.perf_counter() - t0) * 1000.0

                run_record = {
                    "rep": rep,
                    "insert_10k_ms": round(ins_ms, 3),
                    "update_price_ms": round(upd_price_ms, 3),
                    "update_rating_ms": round(upd_rating_ms, 3),
                    "vacuum_ms": round(vac_ms, 3),
                }
                runs.append(run_record)
                print(
                    f"  rep {rep}: insert={ins_ms:.1f}ms | upd_price={upd_price_ms:.1f}ms | "
                    f"upd_rating={upd_rating_ms:.1f}ms | vacuum={vac_ms:.1f}ms"
                )

            raw_log[cfg] = runs
            med_ins = round(statistics.median(r["insert_10k_ms"] for r in runs), 3)
            med_price = round(statistics.median(r["update_price_ms"] for r in runs), 3)
            med_rating = round(statistics.median(r["update_rating_ms"] for r in runs), 3)
            med_vac = round(statistics.median(r["vacuum_ms"] for r in runs), 3)
            writer.writerow([cfg, med_ins, med_price, med_rating, med_vac, reps])

        conn.autocommit = True
        drop_secondary_indexes(cur, table)

    out_raw.write_text(json.dumps(raw_log, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nĐã lưu chi phí ghi: {out_csv} và {out_raw}")


if __name__ == "__main__":
    main()
