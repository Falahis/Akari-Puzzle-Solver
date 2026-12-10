"""
Memetic Algorithm solver (Phase 5) - NOT IMPLEMENTED YET.

Plan (see README section 4.3 and docs/ARCHITECTURE.md):
    * reuse the GA operators from src/genetic_algorithm.py
    * add deterministic repair / local search on each chromosome:
        - numbered-cell repair (e.g. a '4' gets all four neighbours)
        - illumination repair (an unlit cell with a single possible
          light source gets that bulb)
        - conflict repair (remove/relocate one of two bulbs that see
          each other)
    * snapshot the best state per generation, and optionally after repair
      (note="after repair") so the dashboard shows the repair effect
"""

from src.registry import AlgorithmOutput, register


@register(
    key="memetic",
    name="Memetic Algorithm",
    category="Evolutionary + Local Search",
    description="Genetic Algorithm plus deterministic repair and local "
                "search applied to chromosomes every generation.",
)
def solve(board, recorder, **params) -> AlgorithmOutput:
    raise NotImplementedError("Memetic Algorithm is not implemented yet (Phase 5)")
