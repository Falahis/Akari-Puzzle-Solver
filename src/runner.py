"""
Runs one registered algorithm on one board: times it, validates the result
and packages everything into a RunResult (used by CLI, dashboard and the
experiments scripts).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from src.board import Board
from src.recorder import Frame, NullRecorder, Recorder
from src.registry import get_algorithm
from src.validator import ValidationReport, validate


@dataclass
class RunResult:
    algorithm: str              # registry key
    algorithm_name: str
    category: str
    puzzle: str
    solved: bool                # validator says the final state is a solution
    elapsed_seconds: float      # wall-clock time of the algorithm call only
    iterations: int
    fitness: float | None
    report: ValidationReport
    final_state: np.ndarray     # the state the algorithm returned
    stats: dict = field(default_factory=dict)
    frames: list[Frame] = field(default_factory=list)
    snapshot_calls: int = 0
    recorded: bool = True

    def summary(self) -> dict:
        """Everything except the frames (small, CSV/JSON friendly)."""
        return {
            "algorithm": self.algorithm,
            "algorithm_name": self.algorithm_name,
            "category": self.category,
            "puzzle": self.puzzle,
            "solved": self.solved,
            "elapsed_seconds": self.elapsed_seconds,
            "iterations": self.iterations,
            "fitness": self.fitness,
            "violations": self.report.total_violations,
            "snapshot_calls": self.snapshot_calls,
            "recorded": self.recorded,
            "stats": self.stats,
        }

    def to_dict(self) -> dict:
        return {**self.summary(),
                "report": self.report.to_dict(),
                "final_state": self.final_state.tolist(),
                "frames": [f.to_dict() for f in self.frames]}


def run_algorithm(key: str, board: Board, record: bool = True,
                  max_frames: int = 2000, **params) -> RunResult:
    """Run algorithm `key` on `board`.

    record=False uses a NullRecorder (no frames) for clean benchmark timing.
    The timer covers only the algorithm function itself; when recording is
    on it includes the (small) cost of copying snapshots.
    """
    algo = get_algorithm(key)
    recorder = Recorder(max_frames) if record else NullRecorder()
    recorder.snapshot(board.blank_state(), "Initial puzzle")

    start = time.perf_counter()
    output = algo.func(board, recorder, **params)
    elapsed = time.perf_counter() - start

    report = validate(board, output.state)
    recorder.final(output.state,
                   "Solved" if report.is_valid else "Finished (not a valid solution)")
    return RunResult(
        algorithm=algo.key, algorithm_name=algo.name, category=algo.category,
        puzzle=board.name, solved=report.is_valid, elapsed_seconds=elapsed,
        iterations=output.iterations, fitness=output.fitness, report=report,
        final_state=output.state.copy(),
        stats=output.stats, frames=recorder.frames,
        snapshot_calls=recorder.calls, recorded=recorder.enabled,
    )
