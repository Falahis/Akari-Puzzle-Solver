"""
Greedy placement - a DEMO algorithm, not one of the three required solvers.

It exists to exercise the whole pipeline (registry -> runner -> recorder ->
dashboard replay -> validator) before the real algorithms are written, and
as a minimal example of the algorithm contract. It usually does NOT solve a
puzzle; the dashboard will show it as "not a valid solution".

Strategy: scan white cells row by row; put a bulb on each cell that is still
EMPTY (so no conflict) unless that would overfill a neighbouring number.
"""

from src.registry import AlgorithmOutput, register
from src.validator import adjacent_bulb_count
from src.encoding import EMPTY


@register(
    key="demo_greedy",
    name="Greedy Placement (demo)",
    category="Demo",
    description="Pipeline demo: places a bulb on every still-dark cell if "
                "no numbered neighbour would be overfilled. Rarely solves.",
)
def solve(board, recorder, **params) -> AlgorithmOutput:
    state = board.blank_state()
    steps = 0
    numbered_near = {cell: [n for n in board.neighbors(cell)
                            if n in board.numbered_cells]
                     for cell in board.white_cells}
    for cell in board.white_cells:
        steps += 1
        if state[cell] != EMPTY:
            continue
        if any(adjacent_bulb_count(board, state, n) >= board.numbered_cells[n]
               for n in numbered_near[cell]):
            continue
        board.place_bulb(state, cell)
        recorder.snapshot(state, f"bulb at {cell}", bulbs=len(board.bulbs(state)))
    return AlgorithmOutput(state=state, iterations=steps)
