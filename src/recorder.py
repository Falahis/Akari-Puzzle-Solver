"""
Step recorder: captures intermediate states so the dashboard can replay how
an algorithm reached its answer.

Algorithms call `recorder.snapshot(state, note, **stats)` at interesting
moments (a bulb placed, a backtrack, the best chromosome of a generation...).
A snapshot copies the int8 state (rows*cols bytes), so it is cheap, but the
total is capped: past `max_frames` the recorder keeps every 2nd frame and
doubles its stride, so long runs (thousands of GA generations) still produce
an evenly spaced replay of bounded size. The final state is always kept.

Every frame also stores `t`, the seconds since `start()` (called by the
runner right before it starts its timer), so the dashboard can replay a run
on a time axis: a frame is shown at the moment the algorithm produced it.

`NullRecorder` has the same interface and records nothing; use it for
benchmark runs so recording cost does not affect timing.

Pause / stop: a recorder can carry a `RunControl`. Every snapshot() call is
a checkpoint: while the control is paused, the algorithm waits inside
snapshot(); after stop(), snapshot() raises RunStopped, which unwinds the
algorithm (the runner catches it). Algorithms need no code for this, and
paused time is left out of frame times and of the runner's measured time.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

import numpy as np


YIELD_EVERY = 0.005    # seconds between explicit GIL hand-overs in a checkpoint


class RunStopped(Exception):
    """Raised inside snapshot() after RunControl.stop()."""


class RunControl:
    """Pause / resume / stop a run from another thread (the dashboard)."""

    def __init__(self):
        self._go = threading.Event()
        self._go.set()
        self.stopped = False
        self.paused_seconds = 0.0       # total time spent waiting while paused
        self._last_yield = time.perf_counter()

    @property
    def paused(self) -> bool:
        return not self._go.is_set()

    def pause(self) -> None:
        self._go.clear()

    def resume(self) -> None:
        self._go.set()

    def stop(self) -> None:
        self.stopped = True
        self._go.set()                  # wake a paused run so it can stop

    def checkpoint(self) -> None:
        """Called by the recorder at every snapshot."""
        # Hand the GIL to other threads every ~5 ms. CPython does not always
        # switch threads on its own during a long pure-Python search (seen:
        # 5 s stalls), which kept the server from answering pause / stop.
        now = time.perf_counter()
        if now - self._last_yield > YIELD_EVERY:
            self._last_yield = now
            time.sleep(0)
        if not self._go.is_set():
            t = time.perf_counter()
            self._go.wait()
            self.paused_seconds += time.perf_counter() - t
        if self.stopped:
            raise RunStopped


@dataclass
class Frame:
    state: np.ndarray
    note: str = ""
    stats: dict = field(default_factory=dict)
    step: int = 0          # index of the snapshot call that produced it
    t: float = 0.0         # seconds since the run started (0 before start)

    def to_dict(self) -> dict:
        return {"step": self.step, "t": self.t, "note": self.note,
                "stats": self.stats, "state": self.state.tolist()}


class Recorder:
    enabled = True

    def __init__(self, max_frames: int = 2000, control: RunControl | None = None):
        self.max_frames = max(2, max_frames)
        self.control = control
        self.last_state: np.ndarray | None = None   # latest snapshot (not a copy)
        self.last_stats: dict = {}
        self.frames: list[Frame] = []
        self.calls = 0          # total snapshot() calls, recorded or not
        self._stride = 1
        self._t0: float | None = None
        self._paused0 = 0.0

    def start(self) -> None:
        """Start the clock that timestamps frames (the runner calls it)."""
        self._paused0 = self.paused_seconds
        self._t0 = time.perf_counter()

    @property
    def paused_seconds(self) -> float:
        return self.control.paused_seconds if self.control else 0.0

    def _now(self) -> float:
        """Run time since start(), paused time excluded."""
        if self._t0 is None:
            return 0.0
        return time.perf_counter() - self._t0 - (self.paused_seconds - self._paused0)

    def _checkpoint(self, state, stats) -> None:
        if self.control is not None:
            self.last_state, self.last_stats = state, stats
            self.control.checkpoint()

    def snapshot(self, state: np.ndarray, note: str = "", **stats) -> None:
        self._checkpoint(state, stats)
        step = self.calls
        self.calls += 1
        if step % self._stride:
            return
        self.frames.append(Frame(state.copy(), note, stats, step, self._now()))
        if len(self.frames) > self.max_frames:
            self.frames = self.frames[::2]
            self._stride *= 2

    def final(self, state: np.ndarray, note: str = "Final state",
              at: float | None = None, **stats) -> None:
        """Always-kept last frame (called by the runner). `at` overrides its
        time; the runner passes the measured run time."""
        t = self._now() if at is None else at
        self.frames.append(Frame(state.copy(), note, stats, self.calls, t))
        self.calls += 1


class NullRecorder(Recorder):
    enabled = False

    def __init__(self, control: RunControl | None = None):
        super().__init__(control=control)

    def snapshot(self, state, note="", **stats) -> None:
        self._checkpoint(state, stats)
        self.calls += 1

    def final(self, state, note="Final state", at=None, **stats) -> None:
        pass
