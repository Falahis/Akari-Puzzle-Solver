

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
    cells = board.white_cells          
    blocked: set = set()              
    stats = {"nodes": 0, "backtracks": 0, "pruned": 0, "max_depth": 0}

    def search(k: int, depth: int) -> bool:
        """Decide cells[k:]. True when a solution is found (state then holds
        it); False when every choice failed (state is restored as it was)."""
        stats["nodes"] += 1
        if max_nodes is not None and stats["nodes"] > max_nodes:
            raise _NodeLimitReached
        stats["max_depth"] = max(stats["max_depth"], depth)

        
        while k < len(cells) and state[cells[k]] != EMPTY:
            k += 1
        if k == len(cells):
            
            return is_solution(board, state)

        cell = cells[k]

        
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
