"""bench_skew.py — so sánh index JSONB trên dữ liệu phân bố đều và phân bố lệch.

Hai bảng cùng số dòng, cùng seed, cùng cấu trúc. Mỗi truy vấn được đo xen kẽ trên hai bảng
trong cùng một lượt để dao động của máy ảnh hưởng tới cả hai như nhau.
Script tạo lại bảng products_uniform_<n> và products_skew_<n>: chỉ dùng database thử nghiệm.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg

from bench import CONFIGS, collect_env, drop_secondary_indexes, explain, walk
from db_env import BENCH_DIR, RESULTS_DIR, get_dsn

ALL = ("C0_none", "C1_gin_ops", "C2_gin_path", "C3_btree_expr")
GIN = ("C0_none", "C1_gin_ops", "C2_gin_path")
BTREE = ("C0_none", "C3_btree_expr")


def build_queries() -> list[tuple[str, str, tuple[str, ...], str]]:
    """(mã, mô tả, cấu hình có thể phục vụ + C0, mệnh đề WHERE)."""
    queries = []
    for i, rank in enumerate((0, 1, 9, 60, 500), start=1):
        value = f"brand_{rank}"
        queries.append((f"SA{i}", f"brand={value} (@>)", GIN, f"""data @> '{{"brand":"{value}"}}'"""))
        queries.append((f"SE{i}", f"brand={value} (->>)", BTREE, f"data->>'brand' = '{value}'"))
    for i, (cat, color) in enumerate(((0, 0), (0, 9), (60, 9)), start=1):
        queries.append(
            (f"SB{i}", f"cat_{cat} + color_{color} (@>)", GIN,
             f"""data @> '{{"category":"cat_{cat}","color":"color_{color}"}}'""")
        )
        queries.append(
            (f"SM{i}", f"cat_{cat} + color_{color} (->>)", BTREE,
             f"data->>'category' = 'cat_{cat}' AND data->>'color' = 'color_{color}'")
        )
    for i, tag in enumerate((0, 60), start=1):
        queries.append((f"ST{i}", f"tags chứa tag_{tag}", GIN, f"""data @> '{{"tags":["tag_{tag}"]}}'"""))
    for i, high in enumerate((10, 100, 1000, 5000), start=1):
        queries.append(
            (f"SF{i}", f"price 0..{high}", BTREE, f"(data->>'price')::numeric BETWEEN 0 AND {high}")
        )
    return queries


def load(table: str, generator: str, rows: int) -> dict:
    with psycopg.connect(get_dsn(), autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS {table}")
        cur.execute(f"CREATE TABLE {table} (id bigserial PRIMARY KEY, data jsonb NOT NULL)")
        cur.execute("SELECT setseed(0.42)")
        cur.execute(
            f"INSERT INTO {table} (data) SELECT {generator}(g) FROM generate_series(1, %s) g", (rows,)
        )
        cur.execute(f"VACUUM ANALYZE {table}")
        top = {}
        for key in ("brand", "category", "color"):
            cur.execute(
                f"SELECT data->>'{key}', round(count(*) * 100.0 / %s, 3)::float8 FROM {table} "
                "GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 5",
                (rows,),
            )
            top[key] = dict(cur.fetchall())
        cur.execute(f"SELECT count(DISTINCT data->>'brand') FROM {table}")
        return {"rows": rows, "seed": 0.42, "distinct_brand": cur.fetchone()[0], "top5_pct": top}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=300_000)
    parser.add_argument("--reps", type=int, default=7)
    args = parser.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    label = f"{args.rows // 1000}k"
    tables = {"uniform": f"products_uniform_{label}", "skew": f"products_skew_{label}"}
    queries = build_queries()
    started = time.perf_counter()

    with psycopg.connect(get_dsn(), autocommit=True) as conn, conn.cursor() as cur:
        for name in ("01_init_func.sql", "05_init_func_skew.sql"):
            cur.execute((BENCH_DIR / name).read_text(encoding="utf-8"))

        # Bước nạp không được đo thời gian nên hai bảng nạp song song.
        with ThreadPoolExecutor(2) as pool:
            jobs = {
                "uniform": pool.submit(load, tables["uniform"], "gen_product", args.rows),
                "skew": pool.submit(load, tables["skew"], "gen_product_skew", args.rows),
            }
            dist = {dist_name: job.result() for dist_name, job in jobs.items()}
        print(f"Nạp xong sau {time.perf_counter() - started:.0f}s", flush=True)

        env = {name: collect_env(cur, table, 1) for name, table in tables.items()}
        for info in env.values():
            info["reps"] = args.reps
        results, index_rows, plans = [], [], {}

        for cfg in ALL:
            for name, table in tables.items():
                drop_secondary_indexes(cur, table)
                for ddl in CONFIGS[cfg]:
                    ddl = ddl.replace("{t}", table)
                    index = ddl.split()[2]
                    t0 = time.perf_counter()
                    cur.execute(ddl)
                    build_s = time.perf_counter() - t0
                    cur.execute("SELECT pg_relation_size(%s::regclass)", (index,))
                    index_rows.append([name, cfg, index, round(build_s, 3), cur.fetchone()[0]])
                cur.execute(f"VACUUM ANALYZE {table}")

            for code, desc, supported, where in queries:
                if cfg not in supported:
                    continue
                sql = {name: f"SELECT * FROM {table} WHERE {where}" for name, table in tables.items()}
                times = {name: [] for name in tables}
                last = {}
                for rep in range(args.reps + 1):
                    for name in tables:
                        run = explain(cur, sql[name])
                        if rep > 0:  # lượt đầu là warm-up
                            times[name].append(run["Execution Time"])
                        last[name] = run
                for name in tables:
                    top = last[name]["Plan"]
                    nodes = walk(top)
                    plans.setdefault(name, {}).setdefault(cfg, {})[code] = last[name]
                    results.append(
                        {
                            "dist": name,
                            "config": cfg,
                            "query": code,
                            "condition": desc,
                            "rows": int(top["Actual Rows"]),
                            "pct": round(top["Actual Rows"] * 100 / args.rows, 4),
                            "est_rows": top["Plan Rows"],
                            "median_ms": round(statistics.median(times[name]), 3),
                            "min_ms": round(min(times[name]), 3),
                            "max_ms": round(max(times[name]), 3),
                            "plan_nodes": " > ".join(n["Node Type"] for n in nodes),
                            "shared_hit": top.get("Shared Hit Blocks", 0),
                            "shared_read": top.get("Shared Read Blocks", 0),
                        }
                    )
            print(f"{cfg}: xong sau {time.perf_counter() - started:.0f}s", flush=True)

        for table in tables.values():
            drop_secondary_indexes(cur, table)

    # Mọi cấu hình, và cặp @> / ->> tương đương, phải trả về cùng số dòng.
    counts: dict[tuple[str, str], set[int]] = {}
    for row in results:
        key = row["query"].replace("SE", "SA").replace("SM", "SB")
        counts.setdefault((row["dist"], key), set()).add(row["rows"])
    bad = {k: v for k, v in counts.items() if len(v) != 1}
    print("Kiểm tra số dòng:", "PASS" if not bad else f"FAIL {bad}", f"({len(counts)} nhóm)")

    prefix = RESULTS_DIR / f"skew_{label}"
    with open(f"{prefix}_results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    with open(f"{prefix}_indexes.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["dist", "config", "index", "build_s", "size_bytes"])
        writer.writerows(index_rows)
    for suffix, payload in (("dist", dist), ("env", env), ("plans", plans)):
        with open(f"{prefix}_{suffix}.json", "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
    print(f"Tổng thời gian: {time.perf_counter() - started:.0f}s. Đã lưu {prefix}_*")
    if bad:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
