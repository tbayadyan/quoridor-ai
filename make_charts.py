"""Make PNG charts for the final report from the CSV files in results/.

Needs matplotlib (only this script does; the app itself needs nothing extra):
    pip install matplotlib
    python run_experiments.py
    python make_charts.py
"""

import csv
import os
import sys

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
AGENTS = ("Minimax", "Alpha-beta", "Alpha-beta + ordering")
COLORS = ("#6b46c1", "#2f855a", "#c05621")


def read(name):
    path = os.path.join(RESULTS, name)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def grouped(ax, groups, series_values, ylabel, log=False):
    width = 0.8 / len(AGENTS)
    for i, (agent, color) in enumerate(zip(AGENTS, COLORS)):
        xs = [g + (i - 1) * width for g in range(len(groups))]
        vals = [series_values[agent].get(g) for g in groups]
        xs, vals = zip(*[(x, v) for x, v in zip(xs, vals) if v is not None]) if any(
            v is not None for v in vals) else ((), ())
        ax.bar(xs, vals, width, label=agent, color=color)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups)
    ax.set_ylabel(ylabel)
    if log:
        ax.set_yscale("log")
    ax.grid(axis="y", alpha=0.3)


def main():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        sys.exit("matplotlib is not installed:  pip install matplotlib")

    summary = read("positions_summary.csv")
    games = read("games_summary.csv")
    if not summary and not games:
        sys.exit("No results found. Run  python run_experiments.py  first.")
    sizes = sorted({int(r["size"]) for r in summary + games})
    made = []

    for field, ylabel, log, fname in (
            ("avg_nodes", "average positions visited", True, "nodes_by_depth.png"),
            ("median_time_ms", "median decision time (ms)", True, "time_by_depth.png"),
            ("avg_pruning_pct", "positions saved vs minimax (%)", False, "pruning_by_depth.png")):
        rows = [r for r in summary if r["mode"] == "depth"]
        if not rows:
            continue
        fig, axes = plt.subplots(1, len(sizes), figsize=(4.2 * len(sizes), 3.6), squeeze=False)
        for ax, size in zip(axes[0], sizes):
            rs = [r for r in rows if int(r["size"]) == size]
            depths = sorted({r["setting"] for r in rs}, key=float)
            vals = {a: {} for a in AGENTS}
            for r in rs:
                if r[field] not in ("", None):
                    vals[r["agent"]][f"d={int(float(r['setting']))}"] = float(r[field])
            grouped(ax, [f"d={int(float(d))}" for d in depths], vals, ylabel, log)
            ax.set_title(f"{size}x{size}")
        axes[0][0].legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(os.path.join(RESULTS, fname), dpi=150)
        plt.close(fig)
        made.append(fname)

    rows = [r for r in summary if r["mode"] == "time"]
    if rows:
        fig, ax = plt.subplots(figsize=(6, 3.6))
        vals = {a: {} for a in AGENTS}
        for r in rows:
            vals[r["agent"]][f"{r['size']}x{r['size']}"] = float(r["avg_depth_reached"])
        grouped(ax, [f"{s}x{s}" for s in sizes], vals, "average depth reached")
        ax.set_title(f"Depth reached in {float(rows[0]['setting']):g} s per move")
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(os.path.join(RESULTS, "depth_in_time.png"), dpi=150)
        plt.close(fig)
        made.append("depth_in_time.png")

    if games:
        fig, ax = plt.subplots(figsize=(6, 3.6))
        vals = {a: {} for a in AGENTS}
        for r in games:
            vals[r["agent"]][f"{r['size']}x{r['size']}"] = float(r["win_rate_pct"])
        grouped(ax, [f"{s}x{s}" for s in sizes], vals, "win rate (%)")
        ax.set_title("AI-vs-AI games, equal time per move")
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(os.path.join(RESULTS, "win_rates.png"), dpi=150)
        plt.close(fig)
        made.append("win_rates.png")

    print("Saved in results/:", ", ".join(made))


if __name__ == "__main__":
    main()
