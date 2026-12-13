"""
Phase 7: turn the CSVs of experiments/comparison.py into summary tables and
plots (results/). Run after the comparison:

    python -m experiments.results

Outputs:
    results/summary.csv          per puzzle x algorithm: success rate, times,
                                 iterations, final violations
    results/param_summary.csv    per parameter setting (puzzle_01)
    results/plots/*.png          figures used in the report
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.board import Board
from src.runner import run_algorithm
from src.visualization import draw_state

RES = Path("results")
PLOTS = RES / "plots"
# Fixed series colours (validated categorical slots 1-3), same in every figure.
COLOR = {"backtracking": "#257de0", "genetic": "#f47230", "memetic": "#00b894"}
LABEL = {"backtracking": "Backtracking", "genetic": "GA", "memetic": "MA"}
ALGOS = ["backtracking", "genetic", "memetic"]
TEXT2 = "#666666"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 10,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#999999", "axes.labelcolor": "#333333",
    "xtick.color": "#555555", "ytick.color": "#555555",
    "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
    "legend.frameon": False, "savefig.dpi": 200, "savefig.bbox": "tight",
})


def summarize(runs: pd.DataFrame) -> pd.DataFrame:
    g = runs.groupby(["puzzle", "algorithm"], sort=False)
    out = g.agg(size=("size", "first"), white_cells=("white_cells", "first"),
                runs=("solved", "size"), success_rate=("solved", "mean"),
                time_median_s=("time_s", "median"), time_mean_s=("time_s", "mean"),
                time_max_s=("time_s", "max"),
                iter_median=("iterations", "median"), iter_max=("iterations", "max"),
                violations_mean=("violations", "mean"),
                violations_min=("violations", "min")).reset_index()
    return out


def fig_time(summary: pd.DataFrame, order: list[str]) -> None:
    """Median time per puzzle (log scale), puzzles ordered by size; hollow
    marker = not every run solved."""
    fig, ax = plt.subplots(figsize=(6.6, 3.2))
    x = np.arange(len(order))
    for i, key in enumerate(ALGOS):
        d = summary[summary.algorithm == key].set_index("puzzle").loc[order]
        xs = x + (i - 1) * 0.22
        full = (d.success_rate == 1).to_numpy()
        ax.vlines(xs, 1e-4, d.time_median_s, color=COLOR[key], lw=2, alpha=0.35)
        ax.scatter(xs[full], d.time_median_s[full], s=40, color=COLOR[key],
                   edgecolor="white", linewidth=1.5, zorder=3, label=LABEL[key])
        ax.scatter(xs[~full], d.time_median_s[~full], s=44, facecolor="white",
                   edgecolor=COLOR[key], linewidth=2, zorder=3)
    ax.set_yscale("log")
    ax.set_ylim(5e-4, 200)
    labels = [f"{p.replace('gen_', '')}\n({int(summary[summary.puzzle == p].white_cells.iloc[0])})"
              for p in order]
    ax.set_xticks(x, labels, fontsize=8)
    ax.set_xlabel("Puzzle (white cells), ordered by size")
    ax.set_ylabel("Median time per run (s, log)")
    ax.set_title("Execution time per puzzle (hollow marker = not all runs solved)",
                 loc="left")
    ax.legend(ncol=3, loc="upper left")
    ax.grid(axis="x", visible=False)
    fig.savefig(PLOTS / "time_per_puzzle.png")
    plt.close(fig)


def fig_success(summary: pd.DataFrame, order: list[str]) -> None:
    fig, ax = plt.subplots(figsize=(6.6, 3.0))
    x = np.arange(len(order))
    w = 0.26
    for i, key in enumerate(ALGOS):
        d = summary[summary.algorithm == key].set_index("puzzle").loc[order]
        ax.bar(x + (i - 1) * w, d.success_rate * 100, w - 0.03,
               color=COLOR[key], label=LABEL[key])
    ax.set_xticks(x, [p.replace("gen_", "") for p in order], rotation=35, ha="right")
    ax.set_ylabel("Runs solved (%)")
    ax.set_ylim(0, 105)
    ax.set_title("Success rate per puzzle (GA, MA: 10 seeds; Backtracking: "
                 "1 deterministic run)", loc="left")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.32))
    ax.grid(axis="x", visible=False)
    fig.savefig(PLOTS / "success_rate.png")
    plt.close(fig)


def fig_violations(runs: pd.DataFrame, order: list[str]) -> None:
    """Final constraint violations of the GA's best individual (MA is 0 on
    every run, Backtracking either 0 or stopped by its node budget)."""
    fig, ax = plt.subplots(figsize=(6.6, 2.8))
    data = [runs[(runs.algorithm == "genetic") & (runs.puzzle == p)].violations
            for p in order]
    ax.boxplot(data, widths=0.5, patch_artist=True,
               boxprops=dict(facecolor="#fde3d4", edgecolor=COLOR["genetic"]),
               medianprops=dict(color=COLOR["genetic"], lw=2),
               whiskerprops=dict(color=COLOR["genetic"]),
               capprops=dict(color=COLOR["genetic"]),
               flierprops=dict(markeredgecolor=COLOR["genetic"]))
    ax.set_xticks(range(1, len(order) + 1),
                  [p.replace("gen_", "") for p in order], rotation=35, ha="right")
    ax.set_ylabel("Violations left")
    ax.set_title("GA: constraint violations left in the best individual "
                 "(10 seeds; MA = 0 everywhere)", loc="left")
    ax.grid(axis="x", visible=False)
    fig.savefig(PLOTS / "ga_violations.png")
    plt.close(fig)


def fig_convergence(curves: pd.DataFrame, puzzles: list[str]) -> None:
    fig, axes = plt.subplots(1, len(puzzles), figsize=(6.6, 2.9), sharey=False)
    for ax, puzzle in zip(np.atleast_1d(axes), puzzles):
        for key in ("genetic", "memetic"):
            hs = [json.loads(h) for h in
                  curves[(curves.puzzle == puzzle) & (curves.algorithm == key)].history]
            if not hs:
                continue
            n = max(len(h) for h in hs)
            # a solved run stays at 0 after it stops
            m = np.array([h + [h[-1]] * (n - len(h)) for h in hs], dtype=float)
            gens = np.arange(n) + 1
            for row in m:
                ax.plot(gens, row, color=COLOR[key], alpha=0.18, lw=0.8)
            ax.plot(gens, np.median(m, axis=0), color=COLOR[key], lw=2,
                    label=f"{LABEL[key]} (median of {len(hs)})")
        ax.set_xscale("log")
        ax.set_xlabel("Generation + 1 (log scale)")
        ax.set_title(puzzle, loc="left")
    np.atleast_1d(axes)[0].set_ylabel("Best fitness (penalty, 0 = solved)")
    np.atleast_1d(axes)[0].legend(loc="upper right")
    fig.suptitle("Convergence: best fitness per generation", x=0.01, ha="left",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(PLOTS / "convergence.png")
    plt.close(fig)


def fig_bt_nodes(runs: pd.DataFrame) -> None:
    d = runs[runs.algorithm == "backtracking"].sort_values("white_cells")
    fig, ax = plt.subplots(figsize=(6.2, 2.8))
    ok = d.solved == 1
    ax.scatter(d.white_cells[ok], d.iterations[ok], color=COLOR["backtracking"],
               s=36, edgecolor="white", linewidth=1.5, label="solved", zorder=3)
    ax.scatter(d.white_cells[~ok], d.iterations[~ok], facecolor="white",
               edgecolor=COLOR["backtracking"], linewidth=2, s=40,
               label="node budget (1,000,000) reached", zorder=3)
    ax.set_yscale("log")
    ax.set_xlabel("White cells in the puzzle")
    ax.set_ylabel("Search nodes (log scale)")
    ax.set_title("Backtracking: search nodes vs puzzle size", loc="left")
    ax.legend(loc="upper left")
    fig.savefig(PLOTS / "bt_nodes.png")
    plt.close(fig)


def summarize_params(study: pd.DataFrame) -> pd.DataFrame:
    g = study.groupby(["algorithm", "param", "value"], sort=False)
    return g.agg(runs=("solved", "size"), success_rate=("solved", "mean"),
                 time_median_s=("time_s", "median"),
                 generations_median=("iterations", "median"),
                 violations_mean=("violations", "mean")).reset_index()


def fig_puzzle() -> None:
    """puzzle_01 before and after (MA solution), for the problem section."""
    board = Board.from_file("puzzles/puzzle_01.txt")
    result = run_algorithm("memetic", board, record=False, seed=1)
    fig, axes = plt.subplots(1, 2, figsize=(6.0, 3.0))
    draw_state(board, board.blank_state(), ax=axes[0], title="puzzle_01 (input)")
    draw_state(board, result.final_state, ax=axes[1], title="Solution (validated)")
    fig.savefig(PLOTS / "puzzle_01.png")
    plt.close(fig)


def main() -> None:
    PLOTS.mkdir(parents=True, exist_ok=True)
    runs = pd.read_csv(RES / "runs.csv")
    curves = pd.read_csv(RES / "convergence.csv")
    summary = summarize(runs)
    summary.to_csv(RES / "summary.csv", index=False)
    order = list(dict.fromkeys(runs.sort_values("white_cells", kind="stable").puzzle))
    fig_time(summary, order)
    fig_success(summary, order)
    fig_violations(runs, order)
    fig_convergence(curves, ["puzzle_01", "puzzle_02"])
    fig_bt_nodes(runs)
    fig_puzzle()
    if (RES / "param_study.csv").exists():
        summarize_params(pd.read_csv(RES / "param_study.csv")).to_csv(
            RES / "param_summary.csv", index=False)
    print(summary.to_string(index=False))
    print(f"plots in {PLOTS}/")


if __name__ == "__main__":
    main()
