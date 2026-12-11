"""
Backtracking Search solvers (Phase 3), category "Backtracking".

Every algorithm in this category explores the same search tree; variants
differ in the order they visit cells and in how early they cut dead
branches. Pseudocode: pseudocode/backtracking.md.

Variant 1: `backtracking` (basic)
    * A node is one state (the int8 board matrix). Moving down the tree
      changes it with board.place_bulb; moving back up undoes the change
      with board.remove_bulb. One state is reused, never copied.
    * Cells are visited in row-major order (left to right, top to bottom).
      A cell that is already LIT is skipped: it can never hold a bulb, since
      a bulb there would see another bulb.
    * Each EMPTY cell is a choice point with two branches:
        1. put a bulb on it (lights its row and column);
        2. leave it without a bulb (it joins `blocked`: still EMPTY in the
           state, but decided, so it no longer counts as a free slot).
    * After each branch, validator.broken_number_near checks the numbered
      cells next to every cell that just changed. If one is over-filled or
      can no longer be filled, the branch is cut.
    * The checks prove a branch is dead, never that it is alive, so a branch
      that passes may still fail much deeper. When both branches of a cell
      fail, the failure returns to the previous cell, possibly all the way
      to the first bulb. That return IS the backtracking.
    * At the end of the scan the validator decides whether the state is a
      solution (every cell lit). If not, the search backtracks again.
"""

from __future__ import annotations

from src.encoding import EMPTY
from src.registry import AlgorithmOutput, register
from src.validator import broken_number_near, is_solution


class _NodeLimitReached(Exception):
    """Raised to stop the search when it has used up `max_nodes`."""


@register(
    key="backtracking",
    name="Backtracking (basic)",
    category="Backtracking",
    description="Row-major depth-first search: tries every unlit cell with a "
                "bulb, then without, and cuts a branch as soon as a numbered "
                "cell gets too many bulbs or can no longer get enough.",
)
def solve(board, recorder, max_nodes: int | None = None, **params) -> AlgorithmOutput:
    """Depth-first search over the white cells in row-major order.

    max_nodes: optional limit on visited nodes (default: none, the search
               runs until it finishes; the dashboard can pause or stop it).
               Hitting it stops the search and returns the state it was in
               at that moment.
    """
    state = board.blank_state()
    cells = board.white_cells          # row-major scan order
    blocked: set = set()               # cells decided to stay bulb-free
    stats = {"nodes": 0, "backtracks": 0, "pruned": 0, "max_depth": 0}

    def search(k: int, depth: int) -> bool:
        """Decide cells[k:]. True when a solution is found (state then holds
        it); False when every choice failed (state is restored as it was)."""
        stats["nodes"] += 1
        if max_nodes is not None and stats["nodes"] > max_nodes:
            raise _NodeLimitReached
        stats["max_depth"] = max(stats["max_depth"], depth)

        # Lit cells are not choices: no bulb can ever go there.
        while k < len(cells) and state[cells[k]] != EMPTY:
            k += 1
        if k == len(cells):
            # Leaf: every cell is decided. The validator is the judge.
            return is_solution(board, state)

        cell = cells[k]

        # Branch 1: a bulb on `cell`. Changed cells are the bulb itself
        # (its numbered neighbours gain a bulb) and every cell it newly
        # lights (their numbered neighbours lose a free slot).
        newly_lit = [s for s in board.visible[cell] if state[s] == EMPTY]
        board.place_bulb(state, cell)
        dead = broken_number_near(board, state, [cell, *newly_lit], blocked)
        if dead is None:
            recorder.snapshot(state, f"place {cell}", depth=depth + 1,
                              nodes=stats["nodes"])
            if search(k + 1, depth + 1):
                return True
        else:
            stats["pruned"] += 1
            recorder.snapshot(state, f"place {cell}: dead, number at {dead}",
                              depth=depth + 1, nodes=stats["nodes"])
        board.remove_bulb(state, cell)
        stats["backtracks"] += 1
        recorder.snapshot(state, f"backtrack: remove {cell}", depth=depth,
                          nodes=stats["nodes"])

        # Branch 2: no bulb on `cell`. It stops being a free slot for its
        # numbered neighbours, so they are checked again.
        blocked.add(cell)
        dead = broken_number_near(board, state, [cell], blocked)
        if dead is None:
            if search(k + 1, depth + 1):
                return True
        else:
            stats["pruned"] += 1
        blocked.discard(cell)
        return False

    try:
        found = search(0, 0)
        stats["result"] = "solution found" if found else "no solution exists"
        final = state
    except _NodeLimitReached:
        stats["nodes"] = max_nodes
        stats["result"] = f"stopped: node limit ({max_nodes}) reached"
        final = state.copy()

    return AlgorithmOutput(state=final, iterations=stats["nodes"], stats=stats)
