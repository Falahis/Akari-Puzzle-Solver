"""
Centralized validation engine: the single source of truth for the Akari rules.

Every algorithm (and the dashboard) judges a state with these functions.
Do not re-implement rule checks inside an algorithm: call these, or extend
them here.

Only bulb positions matter for validation. Illumination is recomputed from
the bulbs, so a state with stale LIT/EMPTY codes is still judged correctly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from src.board import Board, Cell
from src.encoding import BULB, EMPTY


def _bulb_set(state: np.ndarray) -> set[Cell]:
    return {(int(r), int(c)) for r, c in zip(*np.nonzero(state == BULB))}


def bulbs_on_black(board: Board, state: np.ndarray) -> list[Cell]:
    """Bulbs illegally placed on black cells (state corruption check)."""
    return [cell for cell in board.black_cells if state[cell] == BULB]


def unlit_cells(board: Board, state: np.ndarray) -> list[Cell]:
    """Rule 1: white cells that no bulb illuminates."""
    bulbs = _bulb_set(state)
    return [cell for cell in board.white_cells
            if cell not in bulbs
            and not any(s in bulbs for s in board.visible[cell])]


def bulb_conflicts(board: Board, state: np.ndarray) -> list[tuple[Cell, Cell]]:
    """Rule 3: pairs of bulbs that see each other (each pair listed once)."""
    bulbs = _bulb_set(state)
    pairs = []
    for cell in sorted(bulbs):
        for other in board.visible[cell]:
            if other in bulbs and cell < other:
                pairs.append((cell, other))
    return pairs


def adjacent_bulb_count(board: Board, state: np.ndarray, cell: Cell) -> int:
    """How many bulbs touch a (numbered) black cell orthogonally."""
    return sum(1 for n in board.adjacent_whites[cell] if state[n] == BULB)


def overloaded_segments(board: Board, state: np.ndarray) -> list[tuple[tuple, int]]:
    """Rule 3 counted per line segment: [(segment, bulbs in it)] for every
    row/column run of white cells that holds more than one bulb. Three bulbs
    in one run are one entry with count 3 (bulb_conflicts would list the
    three pairs instead)."""
    out = []
    for segment in board.segments:
        count = sum(1 for cell in segment if state[cell] == BULB)
        if count > 1:
            out.append((segment, count))
    return out


def bulb_would_overfill(board: Board, state: np.ndarray, cell: Cell) -> bool:
    """True if a bulb on white `cell` would give one of its numbered
    neighbours more bulbs than its number (e.g. any cell next to a 0)."""
    return any(adjacent_bulb_count(board, state, number)
               >= board.numbered_cells[number]
               for number in board.adjacent_numbers[cell])


def number_violations(board: Board, state: np.ndarray) -> dict[Cell, int]:
    """Rule 4: {numbered cell: actual - required} for every wrong cell.
    Positive = too many bulbs, negative = too few."""
    out = {}
    for cell, need in board.numbered_cells.items():
        diff = adjacent_bulb_count(board, state, cell) - need
        if diff:
            out[cell] = diff
    return out


# ---------------------------------------------------------------- search checks
# Partial-state checks for algorithms that build a solution step by step
# (Backtracking, MA repair). They answer "is this branch
# already dead?", never "is this a solution?" (use validate() for that).

def number_still_possible(board: Board, state: np.ndarray, cell: Cell,
                          blocked=frozenset()) -> bool:
    """Can numbered cell `cell` still end up with exactly its number of bulbs?

    placed = bulbs already touching it
    open   = touching white cells that could still take a bulb: EMPTY in the
             state and not in `blocked` (cells the search has already decided
             to leave without a bulb). LIT cells are never open: a bulb there
             would see another bulb.

    Dead (False) when placed > need (too many already) or
    placed + open < need (not enough free neighbours left to ever reach it).
    True only means "not broken yet": a later step can still break it.
    """
    need = board.numbered_cells[cell]
    placed = open_ = 0
    for n in board.adjacent_whites[cell]:
        code = state[n]
        if code == BULB:
            placed += 1
        elif code == EMPTY and n not in blocked:
            open_ += 1
    return placed <= need and placed + open_ >= need


def broken_number_near(board: Board, state: np.ndarray, changed,
                       blocked=frozenset()) -> Cell | None:
    """After the white cells in `changed` changed (got a bulb, got lit, or
    were blocked), return the first numbered neighbour of any of them that
    can no longer be satisfied, or None if all of them are still possible.

    Only numbers touching a changed cell can have changed status, so this is
    the cheap check to run after every step of a search.
    """
    seen = set()
    for white in changed:
        for number in board.adjacent_numbers[white]:
            if number in seen:
                continue
            seen.add(number)
            if not number_still_possible(board, state, number, blocked):
                return number
    return None


@dataclass
class ValidationReport:
    unlit: list[Cell] = field(default_factory=list)
    conflicts: list[tuple[Cell, Cell]] = field(default_factory=list)
    numbers: dict[Cell, int] = field(default_factory=dict)
    on_black: list[Cell] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not (self.unlit or self.conflicts or self.numbers or self.on_black)

    @property
    def total_violations(self) -> int:
        """Unlit cells + conflicting pairs + sum of |number errors| (+ bulbs on
        black). This is the quantity GA/MA fitness should drive to 0."""
        return (len(self.unlit) + len(self.conflicts)
                + sum(abs(d) for d in self.numbers.values())
                + len(self.on_black))

    def to_dict(self) -> dict:
        return {
            "is_valid": self.is_valid,
            "total_violations": self.total_violations,
            "unlit": [list(c) for c in self.unlit],
            "conflicts": [[list(a), list(b)] for a, b in self.conflicts],
            "numbers": [{"cell": list(c), "diff": d}
                        for c, d in self.numbers.items()],
            "on_black": [list(c) for c in self.on_black],
        }


def validate(board: Board, state: np.ndarray) -> ValidationReport:
    """Full check of a state against all Akari rules."""
    if state.shape != board.grid.shape:
        raise ValueError(f"State shape {state.shape} != board {board.grid.shape}")
    return ValidationReport(
        unlit=unlit_cells(board, state),
        conflicts=bulb_conflicts(board, state),
        numbers=number_violations(board, state),
        on_black=bulbs_on_black(board, state),
    )


def is_solution(board: Board, state: np.ndarray) -> bool:
    return validate(board, state).is_valid
