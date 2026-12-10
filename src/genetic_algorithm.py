"""
Genetic Algorithm solver (Phase 4) - NOT IMPLEMENTED YET.

Plan (see README section 4.2 and docs/ARCHITECTURE.md):
    * chromosome = binary NumPy array, gene i <-> board.white_cells[i]
      (board.state_from_chromosome / board.chromosome_from_state convert)
    * fitness from validator.validate(board, state).total_violations
      (0 = valid solution); never re-implement rule checks here
    * put the reusable operators (init population, selection, crossover,
      mutation, fitness) in module-level functions so memetic_algorithm.py
      can import them
    * call recorder.snapshot(best_state, f"generation {g}",
      generation=g, best_fitness=...) once per generation
    * accept a `seed` param so runs are reproducible
"""

from src.registry import AlgorithmOutput, register


@register(
    key="genetic",
    name="Genetic Algorithm",
    category="Evolutionary",
    description="Evolves binary chromosomes (one gene per white cell) with "
                "selection, crossover and mutation, minimising violations.",
)
def solve(board, recorder, **params) -> AlgorithmOutput:
    raise NotImplementedError("Genetic Algorithm is not implemented yet (Phase 4)")
