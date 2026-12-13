"""
Akari Puzzle Solver - command-line entry point.

    python main.py list                                   # registered algorithms
    python main.py run memetic                            # run on puzzles/puzzle_01.txt
    python main.py run backtracking -p puzzles/puzzle_01.txt --png out.png
    python main.py generate                               # random size puzzle
    python main.py generate --rows 10 --cols 12 --seed 7 --out puzzles/puzzle_03
    python main.py dashboard [--port 8000]                # web dashboard
"""

import argparse
import sys
from pathlib import Path

from bootstrap import ensure_environment

ensure_environment()  # fresh clone: creates .venv and installs requirements

from src.board import Board
from src.registry import list_algorithms
from src.runner import run_algorithm

DEFAULT_PUZZLE = str(Path(__file__).resolve().parent / "puzzles" / "puzzle_01.txt")


def cmd_list(_args) -> int:
    for algo in list_algorithms():
        print(f"{algo.key:<14} {algo.category:<28} {algo.name}")
    return 0


def cmd_run(args) -> int:
    board = Board.from_file(args.puzzle)
    try:
        result = run_algorithm(args.algorithm, board, record=False)
    except NotImplementedError as err:
        print(f"Not available: {err}", file=sys.stderr)
        return 2
    print(f"{result.algorithm_name} on {board.name}")
    print(f"  solved:     {result.solved}")
    print(f"  time:       {result.elapsed_seconds * 1000:.3f} ms")
    print(f"  iterations: {result.iterations}")
    print(f"  violations: {result.report.total_violations}")
    print(board.render(result.final_state))
    if args.png:
        from src.visualization import save_state_png
        save_state_png(board, result.final_state, args.png,
                       title=f"{result.algorithm_name} - {board.name}",
                       report=result.report)
        print(f"  image:      {args.png}")
    return 0 if result.solved else 1


def cmd_generate(args) -> int:
    from src.generator import generate_puzzle, write_files
    try:
        gen = generate_puzzle(args.rows, args.cols, args.seed, args.black_rate,
                              args.number_rate,
                              name=args.out.split("/")[-1] if args.out else None)
    except ValueError as err:
        print(f"Cannot generate: {err}", file=sys.stderr)
        return 2
    s = gen.summary()
    print(f"{s['name']}: {s['rows']}x{s['cols']}, seed {s['seed']}, "
          f"{s['white']} white, {s['numbered']} numbered, {s['bulbs']} bulbs "
          "in the built solution")
    print(gen.board.render())
    if args.out:
        for path in write_files(gen, args.out):
            print(f"  wrote {path}")
    return 0


def cmd_dashboard(args) -> int:
    from dashboard.server import serve
    serve(args.host, args.port)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Akari (Light Up) puzzle solver")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="list registered algorithms").set_defaults(func=cmd_list)

    run = sub.add_parser("run", help="run one algorithm once")
    run.add_argument("algorithm", help="algorithm key (see `list`)")
    run.add_argument("-p", "--puzzle", default=DEFAULT_PUZZLE)
    run.add_argument("--png", help="save the final state as an image")
    run.set_defaults(func=cmd_run)

    gen = sub.add_parser("generate", help="generate a random solvable puzzle")
    gen.add_argument("--rows", type=int, help="default: random 6-14")
    gen.add_argument("--cols", type=int, help="default: random 6-14")
    gen.add_argument("--seed", type=int, help="repeat a puzzle (default: random)")
    gen.add_argument("--black-rate", type=float, default=0.20,
                     help="share of black cells (default 0.20)")
    gen.add_argument("--number-rate", type=float, default=0.60,
                     help="share of black cells with a number (default 0.60)")
    gen.add_argument("--out", help="save as OUT.txt + OUT.solution.txt, "
                                   "e.g. puzzles/puzzle_03")
    gen.set_defaults(func=cmd_generate)

    dash = sub.add_parser("dashboard", help="start the web dashboard")
    dash.add_argument("--host", default="127.0.0.1")
    dash.add_argument("--port", type=int, default=8000)
    dash.set_defaults(func=cmd_dashboard)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
