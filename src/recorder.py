"""
Step recorder: captures intermediate states so the dashboard can replay how
an algorithm reached its answer.

Algorithms call `recorder.snapshot(state, note, **stats)` at interesting
moments (a bulb placed, a backtrack, the best chromosome of a generation...).
A snapshot copies the int8 state (rows*cols bytes), so it is cheap, but the
total is capped: past `max_frames` the recorder keeps every 2nd frame and
doubles its stride, so long runs (thousands of GA generations) still produce
an evenly spaced replay of bounded size. The final state is always kept.

`NullRecorder` has the same interface and records nothing; use it for
benchmark runs so recording cost does not affect timing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Frame:
    state: np.ndarray
    note: str = ""
    stats: dict = field(default_factory=dict)
    step: int = 0          # index of the snapshot call that produced it

    def to_dict(self) -> dict:
        return {"step": self.step, "note": self.note, "stats": self.stats,
                "state": self.state.tolist()}


class Recorder:
    enabled = True

    def __init__(self, max_frames: int = 2000):
        self.max_frames = max(2, max_frames)
        self.frames: list[Frame] = []
        self.calls = 0          # total snapshot() calls, recorded or not
        self._stride = 1

    def snapshot(self, state: np.ndarray, note: str = "", **stats) -> None:
        step = self.calls
        self.calls += 1
        if step % self._stride:
            return
        self.frames.append(Frame(state.copy(), note, stats, step))
        if len(self.frames) > self.max_frames:
            self.frames = self.frames[::2]
            self._stride *= 2

    def final(self, state: np.ndarray, note: str = "Final state", **stats) -> None:
        """Always-kept last frame (called by the runner)."""
        self.frames.append(Frame(state.copy(), note, stats, self.calls))
        self.calls += 1


class NullRecorder(Recorder):
    enabled = False

    def __init__(self):
        super().__init__()

    def snapshot(self, state, note="", **stats) -> None:
        self.calls += 1

    def final(self, state, note="Final state", **stats) -> None:
        pass
