"""
Puzzle representation shared by every algorithm.

A `Board` is the *static* puzzle: the size, which cells are black, which are
numbered, and precomputed geometry (neighbours, line of sight). It never
changes while solving.

A *state* is a NumPy int8 array (see src/encoding.py) describing one candidate
configuration of bulbs and lighting. Algorithms create states with
`board.blank_state()` and modify them with `place_bulb` / `remove_bulb`, which
keep the LIT cells consistent automatically.

Checking whether a state is a valid solution is NOT done here: that is the job
of src/validator.py (the single source of truth for the rules).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from src.encoding import (
    BLACK, BULB, CELL_DTYPE, CODE_TO_CHAR, EMPTY, FILE_CHAR_TO_CODE, LIT,
    STATE_CHAR_TO_CODE, is_numbered, is_white,
)

Cell = tuple[int, int]

_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))  # up, down, left, right


def _parse_lines(text: str, alphabet: dict[str, int], source: str) -> np.ndarray:
    """Turn puzzle text into an int8 grid. Ignores blank lines, '#' comments
    and spaces inside a row."""
    rows: list[list[int]] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].replace(" ", "").replace("\t", "")
        if not line:
            continue
        try:
            rows.append([alphabet[ch] for ch in line])
        except KeyError as err:
            raise ValueError(
                f"{source}:{line_no}: unknown cell character {err.args[0]!r}"
            ) from None
    if not rows:
        raise ValueError(f"{source}: no grid rows found")
    width = len(rows[0])
    for i, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(
                f"{source}: row {i} has {len(row)} cells, expected {width}"
            )
    return np.array(rows, dtype=CELL_DTYPE)


class Board:
    """The static puzzle plus precomputed helpers used by all algorithms.

    Attributes:
        name            puzzle name (file stem)
        grid            read-only int8 array: black/numbered codes, whites = EMPTY
        rows, cols      dimensions
        white_cells     list of white cells in row-major order. Index i in this
                        list is gene i of a GA/MA chromosome.
        white_index     {cell: index in white_cells}
        black_cells     list of all black cells (numbered or not)
        numbered_cells  {cell: required bulb count}
        adjacent_whites {numbered cell: list of orthogonal white neighbours}
        adjacent_numbers {white cell: list of orthogonal numbered neighbours}
                        (the numbers whose count can change when this cell
                        gets a bulb, gets lit, or is ruled out by a search)
        visible         {white cell: tuple of OTHER white cells it can see in
                        its row/column until a black cell blocks the view}
        segments        list of row and column runs of white cells between
                        black cells / the border (at most one bulb each)
    """

    def __init__(self, grid: np.ndarray, name: str = "puzzle"):
        grid = np.array(grid, dtype=CELL_DTYPE)
        if grid.ndim != 2 or grid.size == 0:
            raise ValueError("A board must be a non-empty 2-D grid")
        if np.any((grid < EMPTY) | (grid > 4)):
            raise ValueError(
                "A puzzle may only contain EMPTY, BLACK or 0..4 cells "
                "(no bulbs or lit cells)"
            )
        grid.setflags(write=False)

        self.name = name
        self.grid = grid
        self.rows, self.cols = grid.shape

        self.white_cells: list[Cell] = []
        self.black_cells: list[Cell] = []
        self.numbered_cells: dict[Cell, int] = {}
        for r in range(self.rows):
            for c in range(self.cols):
                code = int(grid[r, c])
                if is_white(code):
                    self.white_cells.append((r, c))
                else:
                    self.black_cells.append((r, c))
                    if is_numbered(code):
                        self.numbered_cells[(r, c)] = code
        self.white_index = {cell: i for i, cell in enumerate(self.white_cells)}

        self.adjacent_whites = {
            cell: [n for n in self.neighbors(cell) if self.is_white(n)]
            for cell in self.numbered_cells
        }
        self.adjacent_numbers = {cell: [] for cell in self.white_cells}
        for number, whites in self.adjacent_whites.items():
            for white in whites:
                self.adjacent_numbers[white].append(number)
        for cell, need in self.numbered_cells.items():
            if need > len(self.adjacent_whites[cell]):
                raise ValueError(
                    f"Numbered cell {cell} needs {need} bulbs but only has "
                    f"{len(self.adjacent_whites[cell])} white neighbours"
                )

        self.visible = {cell: tuple(self._line_of_sight(cell))
                        for cell in self.white_cells}
        self.segments = self._line_segments()

    # ------------------------------------------------------------ loading
    @classmethod
    def from_string(cls, text: str, name: str = "puzzle") -> "Board":
        return cls(_parse_lines(text, FILE_CHAR_TO_CODE, name), name=name)

    @classmethod
    def from_file(cls, path: str | Path) -> "Board":
        path = Path(path)
        return cls(_parse_lines(path.read_text(), FILE_CHAR_TO_CODE, str(path)),
                   name=path.stem)

    # ------------------------------------------------------------ geometry
    def in_bounds(self, cell: Cell) -> bool:
        r, c = cell
        return 0 <= r < self.rows and 0 <= c < self.cols

    def is_white(self, cell: Cell) -> bool:
        return is_white(int(self.grid[cell]))

    def neighbors(self, cell: Cell) -> list[Cell]:
        """Orthogonal neighbours (up, down, left, right) inside the grid."""
        r, c = cell
        out = []
        for dr, dc in _DIRECTIONS:
            n = (r + dr, c + dc)
            if self.in_bounds(n):
                out.append(n)
        return out

    def _line_of_sight(self, cell: Cell):
        """White cells a bulb at `cell` would light (excluding `cell` itself)."""
        for dr, dc in _DIRECTIONS:
            r, c = cell[0] + dr, cell[1] + dc
            while 0 <= r < self.rows and 0 <= c < self.cols and \
                    is_white(int(self.grid[r, c])):
                yield (r, c)
                r, c = r + dr, c + dc

    def _line_segments(self) -> list[tuple[Cell, ...]]:
        """Maximal runs of white cells in one row or one column, cut by black
        cells and the border. All bulbs in one segment see each other, so a
        segment may hold at most one bulb. Single-cell runs are included."""
        segments = []
        for lines in ([[(r, c) for c in range(self.cols)] for r in range(self.rows)],
                      [[(r, c) for r in range(self.rows)] for c in range(self.cols)]):
            for line in lines:
                run: list[Cell] = []
                for cell in line + [None]:      # None closes the last run
                    if cell is not None and self.is_white(cell):
                        run.append(cell)
                    elif run:
                        segments.append(tuple(run))
                        run = []
        return segments

    # ------------------------------------------------------------ states
    def blank_state(self) -> np.ndarray:
        """A fresh, writable state with no bulbs (all whites EMPTY)."""
        return self.grid.copy()

    def place_bulb(self, state: np.ndarray, cell: Cell) -> None:
        """Put a bulb on a white cell and light everything it can see.

        Does NOT refuse conflicts (GA/MA need to represent bad states too).
        Use `state[cell] == EMPTY` beforehand if you need a conflict-free
        placement: a LIT cell is already seen by another bulb.
        """
        if not self.is_white(cell):
            raise ValueError(f"Cannot place a bulb on black cell {cell}")
        state[cell] = BULB
        for seen in self.visible[cell]:
            if state[seen] == EMPTY:
                state[seen] = LIT

    def remove_bulb(self, state: np.ndarray, cell: Cell) -> None:
        """Remove a bulb and un-light cells no other bulb still reaches."""
        if state[cell] != BULB:
            raise ValueError(f"No bulb at {cell}")
        state[cell] = EMPTY
        for target in (cell, *self.visible[cell]):
            if state[target] == BULB:
                continue
            lit = any(state[s] == BULB for s in self.visible[target])
            state[target] = LIT if lit else EMPTY

    def relight(self, state: np.ndarray) -> None:
        """Recompute every LIT/EMPTY cell from the bulbs (in place)."""
        whites = state <= EMPTY
        state[whites & (state != BULB)] = EMPTY
        for cell in self.bulbs(state):
            for seen in self.visible[cell]:
                if state[seen] == EMPTY:
                    state[seen] = LIT

    def bulbs(self, state: np.ndarray) -> list[Cell]:
        """All cells holding a bulb, row-major."""
        return [(int(r), int(c)) for r, c in zip(*np.nonzero(state == BULB))]

    def state_from_bulbs(self, bulbs) -> np.ndarray:
        """Build a fully lit state from an iterable of bulb cells."""
        state = self.blank_state()
        for cell in bulbs:
            self.place_bulb(state, tuple(cell))
        return state

    # GA / MA chromosome helpers: gene i <-> white_cells[i]
    def state_from_chromosome(self, genes) -> np.ndarray:
        if len(genes) != len(self.white_cells):
            raise ValueError(f"Chromosome has {len(genes)} genes, "
                             f"board has {len(self.white_cells)} white cells")
        return self.state_from_bulbs(
            cell for cell, g in zip(self.white_cells, genes) if g)

    def chromosome_from_state(self, state: np.ndarray) -> np.ndarray:
        return np.array([1 if state[cell] == BULB else 0
                         for cell in self.white_cells], dtype=np.uint8)

    def state_from_string(self, text: str) -> np.ndarray:
        """Parse a state written in the file alphabet plus '*' for bulbs
        (e.g. a known solution). Black cells must match this board."""
        grid = _parse_lines(text, STATE_CHAR_TO_CODE, f"{self.name} state")
        if grid.shape != self.grid.shape:
            raise ValueError("State size does not match the board")
        base = np.where(grid <= EMPTY, EMPTY, grid)
        if not np.array_equal(base, self.grid):
            raise ValueError("State black cells do not match the board")
        return self.state_from_bulbs(zip(*np.nonzero(grid == BULB)))

    # ------------------------------------------------------------ display
    def render(self, state: np.ndarray | None = None) -> str:
        """Text picture of a state (or of the empty puzzle)."""
        state = self.grid if state is None else state
        return "\n".join(" ".join(CODE_TO_CHAR[int(v)] for v in row)
                         for row in state)

    def to_dict(self) -> dict:
        return {"name": self.name, "rows": self.rows, "cols": self.cols,
                "grid": self.grid.tolist()}

    def __repr__(self) -> str:
        return (f"Board({self.name!r}, {self.rows}x{self.cols}, "
                f"{len(self.white_cells)} white, "
                f"{len(self.numbered_cells)} numbered)")


# Re-exported for convenience: `from src.board import Board, BULB, ...`
__all__ = ["Board", "Cell", "BLACK", "BULB", "EMPTY", "LIT"]
