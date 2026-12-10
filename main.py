"""
Akari Puzzle Solver - command-line entry point.

    python main.py list                                   # registered algorithms
    python main.py run demo_greedy                        # run on puzzles/puzzle_01.txt
    python main.py run backtracking -p puzzles/puzzle_01.txt --png out.png
    python main.py dashboard [--port 8000]                # web dashboard
"""

import argparse
import sys

from src.board import Board
from src.registry import list_algorithms
from src.runner import run_algorithm

DEFAULT_PUZZLE = "puzzles/puzzle_01.txt"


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

    dash = sub.add_parser("dashboard", help="start the web dashboard")
    dash.add_argument("--host", default="127.0.0.1")
    dash.add_argument("--port", type=int, default=8000)
    dash.set_defaults(func=cmd_dashboard)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
