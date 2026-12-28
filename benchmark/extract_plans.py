"""extract_plans.py — trích văn bản EXPLAIN (ANALYZE, BUFFERS) cho các ca tiêu biểu (Bước 5.3)."""

from __future__ import annotations

import argparse

import psycopg

from bench import CONFIGS, QUERIES, drop_secondary_indexes
from db_env import RESULTS_DIR, get_dsn, validate_identifier

SAMPLE_PLAN_CODES = {
    "C0_none": ["A1", "A4", "G1"],
    "C1_gin_ops": ["A1", "A4", "B1", "D1"],
    "C2_gin_path": ["A1", "A4", "B1", "D1"],
    "C3_btree_expr": ["E1", "E4", "F1", "G1"],
}

GIN_LIMIT_SQL_COND = "WHERE data @? '$.price ? (@ < 10)'"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Trích xuất EXPLAIN (ANALYZE, BUFFERS) dạng văn bản.")
    parser.add_argument(
        "table",
        nargs="?",
        default="products_1m",
        help="Tên bảng cần trích plan (mặc định: products_1m)",
    )
    return parser.parse_args()


def fetch_explain_text(cur: psycopg.Cursor, sql: str) -> str:
    cur.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql)  # warm-up
    cur.fetchall()
    cur.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql)
    return "\n".join(row[0] for row in cur.fetchall())


def main() -> None:
    args = parse_args()
    table = validate_identifier(args.table)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    query_map = {code: (group, sel, cond) for code, group, sel, cond in QUERIES}
    out_txt = RESULTS_DIR / f"explain_samples_{table}.txt"
    sections: list[str] = []

    with psycopg.connect(get_dsn(), autocommit=True) as conn, conn.cursor() as cur:
        for cfg, codes in SAMPLE_PLAN_CODES.items():
            print(f"=== extract_plans: {cfg} ===")
            drop_secondary_indexes(cur, table)
            for ddl in CONFIGS[cfg]:
                cur.execute(ddl.replace("{t}", table))
            cur.execute(f"VACUUM ANALYZE {table}")

            cases: list[tuple[str, str]] = []
            for code in codes:
                group, sel, cond = query_map[code]
                cases.append((f"{code} ({group}, {sel})", f"SELECT * FROM {table} {cond}"))
            if cfg in ("C1_gin_ops", "C2_gin_path"):
                cases.append(
                    ("GIN_RANGE_LIMIT (jsonpath range)", f"SELECT * FROM {table} {GIN_LIMIT_SQL_COND}")
                )

            for title, sql in cases:
                plan_text = fetch_explain_text(cur, sql)
                sections.append(f"=== [{cfg}] {title} ===\nSQL: {sql}\n\n{plan_text}\n")

        drop_secondary_indexes(cur, table)

    out_txt.write_text("\n".join(sections), encoding="utf-8")
    print(f"Đã lưu các mẫu EXPLAIN (ANALYZE, BUFFERS): {out_txt}")


if __name__ == "__main__":
    main()
