"""
Algorithm registry: how the app (CLI + dashboard) discovers solvers.

Every algorithm is a plain function decorated with @register:

    from src.registry import register, AlgorithmOutput

    @register(key="backtracking", name="Backtracking Search",
              category="Systematic Search",
              description="Depth-first search with constraint pruning.")
    def solve(board, recorder, **params) -> AlgorithmOutput:
        state = board.blank_state()
        ...
        recorder.snapshot(state, "placed bulb at (3, 4)", depth=7)
        ...
        return AlgorithmOutput(state=state, iterations=n)

Contract for an algorithm function:
    * `board`    the shared src.board.Board (read-only)
    * `recorder` a src.recorder.Recorder; call recorder.snapshot(state, ...)
                 whenever the state changes in a way worth showing
    * `**params` optional tuning knobs (population size, seed, ...); always
                 give them defaults so the dashboard can run with none
    * returns an AlgorithmOutput. Do NOT time yourself and do NOT decide
      validity yourself: src/runner.py times the call and src/validator.py
      judges the final state.

To add a new algorithm module, write it and add its import path to
ALGORITHM_MODULES below.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

# Modules that contain @register-ed algorithms. Imported by load_algorithms().
ALGORITHM_MODULES = [
    "src.backtracking",
    "src.genetic_algorithm",
    "src.memetic_algorithm",
    "src.demo_greedy",
]


@dataclass
class AlgorithmOutput:
    """What an algorithm function returns."""
    state: np.ndarray                   # final (best) state found
    iterations: int = 0                 # nodes expanded / generations / steps
    fitness: float | None = None        # GA / MA only
    stats: dict = field(default_factory=dict)  # anything algorithm-specific


@dataclass(frozen=True)
class Algorithm:
    key: str            # stable id used by CLI/API, e.g. "backtracking"
    name: str           # display name
    category: str       # grouping in the dashboard selector
    description: str
    func: Callable      # solve(board, recorder, **params) -> AlgorithmOutput

    def to_dict(self) -> dict:
        return {"key": self.key, "name": self.name,
                "category": self.category, "description": self.description}


_REGISTRY: dict[str, Algorithm] = {}


def register(key: str, name: str, category: str, description: str = ""):
    """Decorator that adds a solve function to the registry."""
    def decorator(func: Callable) -> Callable:
        if key in _REGISTRY and _REGISTRY[key].func is not func:
            raise ValueError(f"Algorithm key {key!r} registered twice")
        _REGISTRY[key] = Algorithm(key, name, category, description, func)
        return func
    return decorator


def load_algorithms() -> None:
    """Import every module in ALGORITHM_MODULES so their @register runs."""
    for module in ALGORITHM_MODULES:
        importlib.import_module(module)


def list_algorithms() -> list[Algorithm]:
    load_algorithms()
    return sorted(_REGISTRY.values(), key=lambda a: (a.category, a.name))


def get_algorithm(key: str) -> Algorithm:
    load_algorithms()
    try:
        return _REGISTRY[key]
    except KeyError:
        raise KeyError(f"Unknown algorithm {key!r}. Known: "
                       f"{', '.join(sorted(_REGISTRY))}") from None
