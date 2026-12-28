"""Nạp dữ liệu JSONB tổng hợp với seed cố định (0.42) và kiểm tra phân bố."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import psycopg

from db_env import BENCH_DIR, RESULTS_DIR, get_dsn, validate_identifier


def main() -> None:
    if len(sys.argv) != 3:
        print("Cách dùng: python load_data.py <table_name> <num_rows>")
        sys.exit(1)

    table = validate_identifier(sys.argv[1])
    num_rows = int(sys.argv[2])
    if num_rows <= 0:
        raise ValueError("num_rows phải > 0")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    init_sql = (BENCH_DIR / "01_init_func.sql").read_text(encoding="utf-8")

    with psycopg.connect(get_dsn(), autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(init_sql)

        print(f"Đang nạp {num_rows:,} dòng vào bảng {table} (seed=0.42)...")
        t0 = time.perf_counter()
        cur.execute(f"DROP TABLE IF EXISTS {table}")
        cur.execute(f"CREATE TABLE {table} (id bigserial PRIMARY KEY, data jsonb NOT NULL)")
        cur.execute("SELECT setseed(0.42)")
        cur.execute(
            f"INSERT INTO {table} (data) SELECT gen_product(g) FROM generate_series(1, %s) g",
            (num_rows,),
        )
        insert_s = round(time.perf_counter() - t0, 3)

        t1 = time.perf_counter()
        cur.execute(f"VACUUM ANALYZE {table}")
        vacuum_s = round(time.perf_counter() - t1, 3)

        cur.execute(
            "SELECT count(*), pg_total_relation_size(%s::regclass), pg_size_pretty(pg_total_relation_size(%s::regclass)) "
            f"FROM {table}",
            (table, table),
        )
        row_count, size_bytes, size_pretty = cur.fetchone()

        cur.execute(
            f"""
            SELECT
                round(count(*) FILTER (WHERE data->>'brand' = 'brand_7')   * 100.0 / count(*), 3) AS brand_pct,
                round(count(*) FILTER (WHERE data->>'category' = 'cat_7')  * 100.0 / count(*), 3) AS cat_pct,
                round(count(*) FILTER (WHERE data->>'color' = 'color_3')   * 100.0 / count(*), 3) AS color_pct,
                round(count(*) FILTER (WHERE (data->>'in_stock')::boolean) * 100.0 / count(*), 3) AS stock_pct,
                round(count(*) FILTER (WHERE data->'tags' ? 'tag_5')       * 100.0 / count(*), 3) AS tag_pct,
                round(count(*) FILTER (WHERE data ? 'discount')            * 100.0 / count(*), 3) AS discount_pct,
                round(count(*) FILTER (WHERE data ? 'warranty')            * 100.0 / count(*), 3) AS warranty_pct
            FROM {table}
            """
        )
        dist_cols = [desc.name for desc in cur.description]
        dist_vals = [float(v) for v in cur.fetchone()]
        distribution = dict(zip(dist_cols, dist_vals))

        cur.execute(f"SELECT data FROM {table} LIMIT 1")
        sample_row = cur.fetchone()[0]

    payload = {
        "table": table,
        "seed": 0.42,
        "requested_rows": num_rows,
        "actual_rows": row_count,
        "insert_s": insert_s,
        "vacuum_analyze_s": vacuum_s,
        "table_size_bytes": size_bytes,
        "table_size_pretty": size_pretty,
        "distribution_pct": distribution,
        "sample_data": sample_row,
    }
    out_path = RESULTS_DIR / f"dist_{table}.json"
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Hoàn tất {table}: {row_count:,} dòng | {size_pretty} | insert={insert_s}s | vacuum={vacuum_s}s")
    print("Phân bố thực tế (%):", distribution)
    print(f"Đã lưu báo cáo phân bố: {out_path}")


if __name__ == "__main__":
    main()
