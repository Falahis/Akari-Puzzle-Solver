"""
Phase 7 experiments: run Backtracking, the GA and the MA on the same test
puzzles under the same conditions and save one CSV row per run.

    python -m experiments.comparison            # full set (about 10 minutes)
    python -m experiments.comparison --quick    # 2 seeds, small puzzles only

Outputs (results/):
    runs.csv           main comparison: every algorithm x puzzle x seed
    convergence.csv    best fitness per generation for every GA / MA run
    param_study.csv    GA / MA parameter variations on puzzle_01

Conditions shared by every run: same Board object per puzzle, same
validator (src/runner.py judges every final state), no recording
(NullRecorder), wall-clock time of the solve call only. Budgets keep runs
finite: Backtracking max_nodes=1,000,000; GA 1500 generations (its default);
MA 1000 generations (its default is no limit).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from src.board import Board
from src.generator import generate_puzzle
from src.runner import run_algorithm

OUT = Path("results")
SEEDS = list(range(1, 11))                 # 10 runs per stochastic algorithm
BT_MAX_NODES = 1_000_000
MA_MAX_GENERATIONS = 1000

# Parameter study (puzzle_01, 10 seeds each). Every other param = default.
PARAM_STUDY = [
    ("genetic", "population_size", [50, 100, 150]),
    ("genetic", "add_rate", [0.0025, 0.005, 0.01]),
    ("genetic", "crossover", ["block", "uniform"]),
    ("memetic", "population_size", [10, 30, 60]),
    ("memetic", "repair_rounds", [1, 3, 5]),
]


def test_puzzles(quick: bool = False) -> list[tuple[str, Board]]:
    """The fixed test set: the two puzzle files plus generated puzzles of
    growing size (fixed generator seeds, so the set is reproducible)."""
    cases = [("puzzle_01", Board.from_file("puzzles/puzzle_01.txt"))]
    if not quick:
        cases.append(("puzzle_02", Board.from_file("puzzles/puzzle_02.txt")))
    sizes = (10,) if quick else (10, 14)
    for n in sizes:
        for s in (1, 2, 3):
            gen = generate_puzzle(n, n, seed=s)
            cases.append((gen.board.name, gen.board))
    return cases


def _row(puzzle: str, board: Board, result, seed, extra: dict | None = None) -> dict:
    st = result.stats
    return {
        "puzzle": puzzle,
        "size": f"{board.rows}x{board.cols}",
        "white_cells": len(board.white_cells),
        "numbered_cells": len(board.numbered_cells),
        "algorithm": result.algorithm,
        "seed": "" if seed is None else seed,
        "solved": int(result.solved),
        "time_s": round(result.elapsed_seconds, 6),
        "iterations": result.iterations,          # nodes or generations
        "evaluations": st.get("evaluations", ""),
        "violations": result.report.total_violations,
        "fitness": "" if result.fitness is None else int(result.fitness),
        "pruned": st.get("pruned", ""),
        "backtracks": st.get("backtracks", ""),
        "forced": st.get("forced_bulbs", ""),
        "forbidden": st.get("forbidden_cells", ""),
        "result": st.get("result", ""),
        **(extra or {}),
    }


def run_one(key: str, board: Board, seed, **params):
    if key == "backtracking":
        return run_algorithm(key, board, record=False, max_nodes=BT_MAX_NODES)
    if key == "memetic":
        params.setdefault("max_generations", MA_MAX_GENERATIONS)
    return run_algorithm(key, board, record=False, seed=seed, **params)


def main(quick: bool = False) -> None:
    OUT.mkdir(exist_ok=True)
    seeds = SEEDS[:2] if quick else SEEDS
    runs, curves, study = [], [], []

    for name, board in test_puzzles(quick):
        r = run_one("backtracking", board, None)
        runs.append(_row(name, board, r, None))
        print(f"{name:<16} backtracking solved={r.solved} "
              f"{r.elapsed_seconds:.3f}s nodes={r.iterations}", flush=True)
        for key in ("genetic", "memetic"):
            for seed in seeds:
                r = run_one(key, board, seed)
                runs.append(_row(name, board, r, seed))
                curves.append({"puzzle": name, "algorithm": key, "seed": seed,
                               "history": json.dumps(r.stats["best_fitness_history"])})
            solved = sum(x["solved"] for x in runs[-len(seeds):])
            print(f"{name:<16} {key:<12} solved {solved}/{len(seeds)}", flush=True)

    if not quick:
        board = Board.from_file("puzzles/puzzle_01.txt")
        for key, param, values in PARAM_STUDY:
            for value in values:
                for seed in seeds:
                    r = run_one(key, board, seed, **{param: value})
                    study.append(_row("puzzle_01", board, r, seed,
                                      {"param": param, "value": value}))
                print(f"study {key} {param}={value} done", flush=True)

    for path, rows in (("runs.csv", runs), ("convergence.csv", curves),
                       ("param_study.csv", study)):
        if rows:
            with open(OUT / path, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
            print(f"wrote {OUT / path} ({len(rows)} rows)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--quick", action="store_true", help="small smoke run")
    main(ap.parse_args().quick)
