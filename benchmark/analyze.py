"""analyze.py — gộp kết quả CSV từ results/, xuất bảng pivot và vẽ biểu đồ."""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd

from db_env import RESULTS_DIR

SEL = {"0.1%": 0.1, "1%": 1, "10%": 10, "50%": 50}


def load(prefix: str) -> pd.DataFrame:
    files = sorted(RESULTS_DIR.glob(f"{prefix}_*.csv"))
    if not files:
        raise FileNotFoundError(f"Không tìm thấy {prefix}_*.csv trong {RESULTS_DIR}")
    frames = []
    for path in files:
        table = path.stem[len(prefix) + 1 :]  # results_products_1m -> products_1m
        frames.append(pd.read_csv(path).assign(table=table))
    return pd.concat(frames, ignore_index=True)


def main() -> None:
    res = load("results")
    build = load("build")
    res["indexes_used"] = res["indexes_used"].fillna("")

    # 1) Bảng pivot: thời gian trung vị, đánh dấu (seq) khi không dùng index
    res["cell"] = res.apply(
        lambda r: f"{r.median_ms:.2f}" + ("" if r.indexes_used else " (seq)"),
        axis=1,
    )
    for table, df in res.groupby("table"):
        df.pivot(index="query", columns="config", values="cell").to_csv(
            RESULTS_DIR / f"pivot_{table}.csv"
        )

    # 2) Kích thước và thời gian tạo index (cộng dồn cả bộ C3)
    summary = (
        build.groupby(["table", "config"])
        .agg(
            size_mb=("size_bytes", lambda s: s.sum() / 2**20),
            build_s=("build_s", "sum"),
        )
        .round(2)
    )
    summary.to_csv(RESULTS_DIR / "index_summary.csv")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    summary["size_mb"].unstack().plot.bar(ax=axes[0], title="Kích thước index (MB)")
    axes[0].set_ylabel("MB")
    summary["build_s"].unstack().plot.bar(ax=axes[1], title="Thời gian tạo index (s)")
    axes[1].set_ylabel("Giây (s)")
    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "index_size_build.png", dpi=150)
    plt.close(fig)

    # 3) Thời gian theo độ chọn lọc: truy vấn chứa (A) với GIN, truy vấn bằng (E) và khoảng (F) với B-tree
    lines = [
        ("C0_none", "containment", "C0 – không index (A)"),
        ("C1_gin_ops", "containment", "C1 – GIN jsonb_ops (A)"),
        ("C2_gin_path", "containment", "C2 – GIN jsonb_path_ops (A)"),
        ("C3_btree_expr", "equality", "C3 – B-tree expression (E)"),
        ("C3_btree_expr", "range", "C3 – B-tree, lọc khoảng (F)"),
    ]
    for table, df in res.groupby("table"):
        fig, ax = plt.subplots(figsize=(7, 4.5))
        for cfg, grp, label in lines:
            d = df[(df.config == cfg) & (df["group"] == grp)]
            if d.empty:
                continue
            d = d.assign(x=d.selectivity.map(SEL)).sort_values("x")
            ax.plot(d.x, d.median_ms, marker="o", label=label)
        ax.set(
            xscale="log",
            yscale="log",
            xlabel="Độ chọn lọc (%)",
            ylabel="Thời gian trung vị (ms)",
            title=f"Thời gian theo độ chọn lọc – {table}",
        )
        ax.legend(fontsize=8)
        plt.tight_layout()
        plt.savefig(RESULTS_DIR / f"selectivity_{table}.png", dpi=150)
        plt.close(fig)

    print(summary)
    print(
        f"Đã xuất pivot_*.csv, index_summary.csv, index_size_build.png, selectivity_*.png vào {RESULTS_DIR}"
    )


if __name__ == "__main__":
    main()
