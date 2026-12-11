"""
Random puzzle generator, "solution first".

Instead of placing numbers and hoping they can be satisfied, the generator
builds a solved board first and reads the numbers off it:

1. walls    random black cells: each cell is black with probability
            `black_rate`, independently (no symmetry). symmetric=True
            mirrors them through the centre instead; only
            tools/generate_puzzle.py uses that, to rebuild puzzle_02
2. solution bulbs on random DARK (unlit) white cells until every white cell
            is lit. A dark cell is seen by no bulb, so a bulb there can
            never conflict: this loop always ends in a valid layout,
            without any search or backtracking
3. numbers  a random share `number_rate` of the black cells gets the true
            number of bulbs around it in that layout

Because the numbers come from a real solution, the puzzle is solvable by
construction (step 2 IS a solution, checked with the validator). It may
have other solutions too: uniqueness is not checked.

Used by `python main.py generate`, tools/generate_puzzle.py and the
dashboard's Generate panel.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from src.board import Board
from src.encoding import BLACK, BULB, CELL_DTYPE, CODE_TO_CHAR, EMPTY, LIT
from src.validator import is_solution

MIN_SIZE, MAX_SIZE = 3, 30          # allowed rows / cols
RANDOM_SIZE = (6, 14)               # range used when a dimension is not given
MAX_ATTEMPTS = 100                  # redraws when the walls leave no white cell


@dataclass
class GeneratedPuzzle:
    board: Board                    # the puzzle (walls + numbers)
    solution: np.ndarray            # the layout it was built from (a state)
    seed: int                       # repeat the puzzle with the same seed
    black_rate: float
    number_rate: float

    def summary(self) -> dict:
        b = self.board
        return {"name": b.name, "rows": b.rows, "cols": b.cols,
                "seed": self.seed, "black_rate": self.black_rate,
                "number_rate": self.number_rate,
                "white": len(b.white_cells), "black": len(b.black_cells),
                "numbered": len(b.numbered_cells),
                "bulbs": int((self.solution == BULB).sum())}


def _check(rows, cols, black_rate, number_rate):
    for label, n in (("rows", rows), ("cols", cols)):
        if n is not None and not MIN_SIZE <= n <= MAX_SIZE:
            raise ValueError(f"{label} must be between {MIN_SIZE} and {MAX_SIZE}, not {n}")
    if not 0 <= black_rate < 1:
        raise ValueError(f"black_rate must be in [0, 1), not {black_rate}")
    if not 0 <= number_rate <= 1:
        raise ValueError(f"number_rate must be in [0, 1], not {number_rate}")


def generate_puzzle(rows: int | None = None, cols: int | None = None,
                    seed: int | None = None, black_rate: float = 0.20,
                    number_rate: float = 0.60, name: str | None = None,
                    symmetric: bool = False) -> GeneratedPuzzle:
    """Build one solvable puzzle.

    rows, cols   board size; None picks a random size in RANDOM_SIZE
    seed         None draws a fresh one (reported, so the puzzle can be
                 repeated); the same arguments + seed give the same puzzle
    black_rate   share of cells that become black (point-symmetric pairs)
    number_rate  share of black cells that get a number
    name         defaults to gen_<rows>x<cols>_s<seed>
    symmetric    point-symmetric walls (off by default)
    """
    _check(rows, cols, black_rate, number_rate)
    if seed is None:
        seed = secrets.randbits(32)
    rng = np.random.default_rng(seed)
    if rows is None:
        rows = int(rng.integers(RANDOM_SIZE[0], RANDOM_SIZE[1] + 1))
    if cols is None:
        cols = int(rng.integers(RANDOM_SIZE[0], RANDOM_SIZE[1] + 1))

    for _ in range(MAX_ATTEMPTS):
        # 1. walls
        grid = np.full((rows, cols), EMPTY, dtype=CELL_DTYPE)
        if symmetric:   # decide each cell together with its mirror
            for r in range(rows):
                for c in range(cols):
                    mirror = (rows - 1 - r, cols - 1 - c)
                    if (r, c) <= mirror and rng.random() < black_rate:
                        grid[r, c] = grid[mirror] = BLACK
        else:           # every cell on its own
            grid[rng.random((rows, cols)) < black_rate] = BLACK
        if (grid == EMPTY).any():
            break
    else:
        raise ValueError("Could not leave any white cell; lower black_rate")

    # 2. a valid bulb layout: bulbs on random dark cells until all is lit
    walls = Board(grid)
    state = walls.blank_state()
    while True:
        dark = [c for c in walls.white_cells if state[c] == EMPTY]
        if not dark:
            break
        walls.place_bulb(state, dark[rng.integers(len(dark))])

    # 3. number a random share of the black cells with their true count
    for cell in walls.black_cells:
        if rng.random() < number_rate:
            grid[cell] = sum(state[n] == BULB for n in walls.neighbors(cell))

    board = Board(grid, name=name or f"gen_{rows}x{cols}_s{seed}")
    solution = np.where(grid >= BLACK, grid, state).astype(CELL_DTYPE)
    if not is_solution(board, solution):    # cannot happen; never ship a bad puzzle
        raise RuntimeError("generated layout is not a solution")
    return GeneratedPuzzle(board, solution, int(seed), black_rate, number_rate)


def puzzle_text(gen: GeneratedPuzzle) -> str:
    """Puzzle file contents (format of docs/ARCHITECTURE.md)."""
    s = gen.summary()
    return (f"# Akari puzzle {s['name']} ({s['rows']}x{s['cols']}), generated "
            f"(seed {s['seed']}, black_rate {s['black_rate']}, "
            f"number_rate {s['number_rate']}).\n"
            "# Built from a random valid bulb layout, so it is solvable; it may have\n"
            "# more than one solution.\n"
            "# Format: . white  X black  0-4 numbered black\n"
            + gen.board.render() + "\n")


def solution_text(gen: GeneratedPuzzle) -> str:
    rows = (" ".join("." if v == LIT else CODE_TO_CHAR[int(v)] for v in row)
            for row in gen.solution)
    return (f"# One solution of {gen.board.name} (the layout it was built from). "
            "* = bulb.\n# Other solutions may exist. Used by tests only.\n"
            + "\n".join(rows) + "\n")


def write_files(gen: GeneratedPuzzle, stem: str | Path) -> tuple[Path, Path]:
    """Write STEM.txt and STEM.solution.txt; returns both paths."""
    stem = Path(stem)
    puzzle, solution = stem.with_name(stem.name + ".txt"), \
        stem.with_name(stem.name + ".solution.txt")
    puzzle.write_text(puzzle_text(gen))
    solution.write_text(solution_text(gen))
    return puzzle, solution
