"""bench.py — đo hiệu năng truy vấn cho 4 cấu hình index trên một bảng JSONB."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import platform
import socket
import statistics
import sys
import time

import psycopg

from db_env import RESULTS_DIR, get_dsn, validate_identifier

REPS = 7  # số lần đo cho mỗi truy vấn (sau 1 lần chạy làm nóng)

CONFIGS = {
    "C0_none": [],
    "C1_gin_ops": ["CREATE INDEX {t}_gin_ops ON {t} USING gin (data)"],
    "C2_gin_path": ["CREATE INDEX {t}_gin_path ON {t} USING gin (data jsonb_path_ops)"],
    "C3_btree_expr": [
        "CREATE INDEX {t}_brand ON {t} ((data->>'brand'))",
        "CREATE INDEX {t}_category ON {t} ((data->>'category'))",
        "CREATE INDEX {t}_color ON {t} ((data->>'color'))",
        "CREATE INDEX {t}_price ON {t} (((data->>'price')::numeric))",
    ],
}

# (mã, nhóm, độ chọn lọc, điều kiện / phần sau FROM)
QUERIES = [
    ("A1", "containment", "0.1%", """WHERE data @> '{"brand":"brand_7"}'"""),
    ("A2", "containment", "1%", """WHERE data @> '{"category":"cat_7"}'"""),
    ("A3", "containment", "10%", """WHERE data @> '{"color":"color_3"}'"""),
    ("A4", "containment", "50%", """WHERE data @> '{"in_stock":true}'"""),
    ("B1", "multi", "0.1%", """WHERE data @> '{"category":"cat_7","color":"color_3"}'"""),
    ("C1", "array", "3%", """WHERE data @> '{"tags":["tag_5"]}'"""),
    ("C2", "array", "0.09%", """WHERE data @> '{"tags":["tag_5","tag_9"]}'"""),
    ("D1", "key_exists", "0.1%", "WHERE data ? 'warranty'"),
    ("D2", "key_exists", "10%", "WHERE data ? 'discount'"),
    ("J1", "jsonpath", "0.1%", """WHERE data @@ '$.brand == "brand_7"'"""),
    ("E1", "equality", "0.1%", "WHERE data->>'brand' = 'brand_7'"),
    ("E2", "equality", "1%", "WHERE data->>'category' = 'cat_7'"),
    ("E3", "equality", "10%", "WHERE data->>'color' = 'color_3'"),
    ("E4", "multi", "0.1%", "WHERE data->>'category' = 'cat_7' AND data->>'color' = 'color_3'"),
    ("F1", "range", "0.1%", "WHERE (data->>'price')::numeric BETWEEN 0 AND 10"),
    ("F2", "range", "1%", "WHERE (data->>'price')::numeric BETWEEN 0 AND 100"),
    ("F3", "range", "10%", "WHERE (data->>'price')::numeric BETWEEN 0 AND 1000"),
    ("F4", "range", "50%", "WHERE (data->>'price')::numeric BETWEEN 0 AND 5000"),
    ("G1", "top_n", "10 rows", "ORDER BY (data->>'price')::numeric LIMIT 10"),
]

EQUIVALENT_PAIRS = [
    ("A1", "E1"),
    ("A2", "E2"),
    ("A3", "E3"),
    ("B1", "E4"),
]

PG_SETTINGS = [
    "shared_buffers",
    "work_mem",
    "maintenance_work_mem",
    "effective_cache_size",
    "max_parallel_workers_per_gather",
    "max_parallel_maintenance_workers",
    "jit",
]


def drop_secondary_indexes(cur: psycopg.Cursor, table: str) -> None:
    cur.execute(
        "SELECT indexrelid::regclass::text FROM pg_index "
        "WHERE indrelid = %s::regclass AND NOT indisprimary",
        (table,),
    )
    for (name,) in cur.fetchall():
        cur.execute(f"DROP INDEX {name}")


def explain(cur: psycopg.Cursor, sql: str) -> dict:
    cur.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql)
    raw = cur.fetchone()[0]
    return (raw if isinstance(raw, list) else json.loads(raw))[0]


def walk(node: dict) -> list[dict]:
    """Trả về danh sách mọi node trong cây plan."""
    nodes = [node]
    for child in node.get("Plans", []):
        nodes += walk(child)
    return nodes


def collect_env(cur: psycopg.Cursor, table: str, build_reps: int) -> dict:
    cur.execute("SELECT version()")
    pg_version = cur.fetchone()[0]
    settings = {}
    for param in PG_SETTINGS:
        cur.execute(f"SHOW {param}")
        settings[param] = cur.fetchone()[0]
    cur.execute(
        f"SELECT count(*), pg_total_relation_size(%s::regclass), pg_size_pretty(pg_total_relation_size(%s::regclass)) FROM {table}",
        (table, table),
    )
    row_count, table_size_bytes, table_size_pretty = cur.fetchone()
    return {
        "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "host": socket.gethostname(),
        "os": platform.platform(),
        "cpu": platform.processor() or os.environ.get("PROCESSOR_IDENTIFIER", ""),
        "cpu_logical_cores": os.cpu_count(),
        "table": table,
        "reps": REPS,
        "build_reps": build_reps,
        "warmup_runs": 1,
        "pg_version": pg_version,
        "settings": settings,
        "row_count": row_count,
        "table_size_bytes": table_size_bytes,
        "table_size_pretty": table_size_pretty,
    }


def check_equivalence(rows_by_cfg_query: dict[tuple[str, str], int]) -> bool:
    print("\n=== Kiểm tra tính tương đương số dòng (A1<->E1, A2<->E2, A3<->E3, B1<->E4) ===")
    all_ok = True
    for left, right in EQUIVALENT_PAIRS:
        left_counts = {rows_by_cfg_query[(cfg, left)] for cfg in CONFIGS}
        right_counts = {rows_by_cfg_query[(cfg, right)] for cfg in CONFIGS}
        passed = len(left_counts) == 1 and len(right_counts) == 1 and left_counts == right_counts
        status = "PASS" if passed else "FAIL"
        if not passed:
            all_ok = False
        print(f"  {left} <-> {right}: {status} ({left}={sorted(left_counts)}, {right}={sorted(right_counts)})")
    return all_ok


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Chạy benchmark 4 cấu hình index × 19 truy vấn.")
    parser.add_argument("table", help="Tên bảng đã nạp dữ liệu (ví dụ: products_100k)")
    parser.add_argument(
        "--build-reps",
        type=int,
        default=3,
        help="Số lần lặp đo thời gian tạo mỗi index để lấy trung vị (mặc định: 3)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    table = validate_identifier(args.table)
    build_reps = max(1, args.build_reps)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    results_csv = RESULTS_DIR / f"results_{table}.csv"
    build_csv = RESULTS_DIR / f"build_{table}.csv"
    plans_json = RESULTS_DIR / f"plans_{table}.json"
    env_json = RESULTS_DIR / f"env_{table}.json"

    plans_dump: dict[str, dict[str, dict]] = {}
    rows_by_cfg_query: dict[tuple[str, str], int] = {}

    with (
        psycopg.connect(get_dsn(), autocommit=True) as conn,
        conn.cursor() as cur,
        results_csv.open("w", newline="", encoding="utf-8") as fq,
        build_csv.open("w", newline="", encoding="utf-8") as fb,
    ):
        env_info = collect_env(cur, table, build_reps)
        env_json.write_text(json.dumps(env_info, indent=2, ensure_ascii=False), encoding="utf-8")

        wq, wb = csv.writer(fq), csv.writer(fb)
        wq.writerow(
            [
                "config",
                "query",
                "group",
                "selectivity",
                "median_ms",
                "min_ms",
                "max_ms",
                "rows",
                "plan_nodes",
                "indexes_used",
                "shared_hit",
                "shared_read",
                "recheck_removed",
                "lossy_blocks",
            ]
        )
        wb.writerow(
            ["config", "index", "build_s", "size_bytes", "build_min_s", "build_max_s", "build_reps"]
        )

        for cfg, ddls in CONFIGS.items():
            print(f"=== {cfg} ===")
            plans_dump[cfg] = {}
            drop_secondary_indexes(cur, table)
            for ddl in ddls:
                ddl = ddl.replace("{t}", table)
                name = ddl.split()[2]
                build_times: list[float] = []
                for rep in range(build_reps):
                    if rep > 0:
                        cur.execute(f"DROP INDEX IF EXISTS {name}")
                    t0 = time.perf_counter()
                    cur.execute(ddl)
                    build_times.append(time.perf_counter() - t0)
                cur.execute("SELECT pg_relation_size(%s::regclass)", (name,))
                size_bytes = cur.fetchone()[0]
                med_build = statistics.median(build_times)
                wb.writerow(
                    [
                        cfg,
                        name,
                        round(med_build, 3),
                        size_bytes,
                        round(min(build_times), 3),
                        round(max(build_times), 3),
                        build_reps,
                    ]
                )
                fb.flush()
                print(
                    f"  {name}: median={med_build:.2f}s "
                    f"(min={min(build_times):.2f}s, max={max(build_times):.2f}s, "
                    f"size={size_bytes / (1024**2):.2f} MB)"
                )

            cur.execute(f"VACUUM ANALYZE {table}")

            for code, group, sel, cond in QUERIES:
                sql = f"SELECT * FROM {table} {cond}"
                explain(cur, sql)  # chạy làm nóng, bỏ kết quả
                runs = [explain(cur, sql) for _ in range(REPS)]
                times = [r["Execution Time"] for r in runs]
                last_run = runs[-1]
                top = last_run["Plan"]
                nodes = walk(top)
                actual_rows = top["Actual Rows"]
                rows_by_cfg_query[(cfg, code)] = actual_rows
                plans_dump[cfg][code] = last_run

                wq.writerow(
                    [
                        cfg,
                        code,
                        group,
                        sel,
                        round(statistics.median(times), 3),
                        round(min(times), 3),
                        round(max(times), 3),
                        actual_rows,
                        " > ".join(n["Node Type"] for n in nodes),
                        " ".join(n["Index Name"] for n in nodes if "Index Name" in n),
                        top.get("Shared Hit Blocks", 0),
                        top.get("Shared Read Blocks", 0),
                        sum(n.get("Rows Removed by Index Recheck", 0) for n in nodes),
                        sum(n.get("Lossy Heap Blocks", 0) for n in nodes),
                    ]
                )
                fq.flush()
                print(f"  {code}: {statistics.median(times):.2f} ms ({nodes[0]['Node Type']})")

        drop_secondary_indexes(cur, table)

    plans_json.write_text(json.dumps(plans_dump, indent=2, ensure_ascii=False), encoding="utf-8")
    equiv_ok = check_equivalence(rows_by_cfg_query)

    print(f"\nĐã lưu: {results_csv}, {build_csv}, {plans_json}, {env_json}")
    if not equiv_ok:
        sys.exit(2)


if __name__ == "__main__":
    main()
