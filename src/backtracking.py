"""
Backtracking Search solver (Phase 3) - NOT IMPLEMENTED YET.

Plan (see README section 4.1 and docs/ARCHITECTURE.md):
    * work on one state from board.blank_state()
    * place bulbs with board.place_bulb / board.remove_bulb
      (a cell with state == EMPTY can take a bulb without conflict;
       state == LIT means another bulb already sees it)
    * prune with numbered-cell counts (validator.adjacent_bulb_count)
    * call recorder.snapshot(state, note, depth=...) on every place/remove
      so the dashboard can replay the search
    * finish with a state that validator.validate() accepts
"""

from src.registry import AlgorithmOutput, register


@register(
    key="backtracking",
    name="Backtracking Search",
    category="Systematic Search",
    description="Depth-first search over bulb placements with constraint "
                "pruning; backtracks on any violated rule.",
)
def solve(board, recorder, **params) -> AlgorithmOutput:
    raise NotImplementedError("Backtracking Search is not implemented yet (Phase 3)")
