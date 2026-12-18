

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
