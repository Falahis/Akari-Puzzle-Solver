"""
Tests for pausing / stopping a running algorithm (src/recorder.RunControl,
used through src/runner.run_algorithm(control=...)). Run with:

    python -m unittest discover -s tests -t . -v
"""

import threading
import time
import unittest

from src.board import Board
from src.encoding import BULB
from src.recorder import RunControl
from src.registry import AlgorithmOutput, register
from src.runner import run_algorithm

BOARD = Board.from_string("...\n.X.\n...")


@register(key="_test_pausing", name="test: pauses itself", category="_test")
def _pausing(board, recorder, **params):
    """Pauses its own run at step 2; a timer thread resumes it 0.3 s later."""
    state = board.blank_state()
    for i in range(5):
        if i == 2:
            recorder.control.pause()
            threading.Timer(0.3, recorder.control.resume).start()
        recorder.snapshot(state, f"step {i}")
    return AlgorithmOutput(state=state, iterations=5)


@register(key="_test_endless", name="test: never ends", category="_test")
def _endless(board, recorder, **params):
    """Moves a bulb around forever; only a stop can end it."""
    state = board.blank_state()
    cells = board.white_cells
    i = 0
    while True:
        if i:
            board.remove_bulb(state, cells[(i - 1) % len(cells)])
        board.place_bulb(state, cells[i % len(cells)])
        recorder.snapshot(state, f"bulb {i}", generation=i)
        i += 1
        time.sleep(0.001)


class TestRunControl(unittest.TestCase):
    def test_paused_time_is_not_counted(self):
        result = run_algorithm("_test_pausing", BOARD, control=RunControl())
        self.assertLess(result.elapsed_seconds, 0.2)       # the 0.3 s pause is excluded
        times = [f.t for f in result.frames]
        self.assertEqual(times, sorted(times))
        self.assertLessEqual(max(times), result.elapsed_seconds)

    def test_stop_returns_last_state(self):
        control = RunControl()
        threading.Timer(0.15, control.stop).start()
        result = run_algorithm("_test_endless", BOARD, control=control)
        self.assertEqual(result.stats["result"], "stopped by user")
        self.assertGreater(result.iterations, 0)
        self.assertEqual(int((result.final_state == BULB).sum()), 1)
        self.assertEqual(result.frames[-1].note, "Stopped")

    def test_stop_while_paused(self):
        control = RunControl()
        threading.Timer(0.05, control.pause).start()
        threading.Timer(0.25, control.stop).start()
        start = time.perf_counter()
        result = run_algorithm("_test_endless", BOARD, control=control)
        self.assertLess(time.perf_counter() - start, 2)
        self.assertEqual(result.stats["result"], "stopped by user")
        self.assertLess(result.elapsed_seconds, 0.2)

    def test_stop_without_recording(self):
        control = RunControl()
        threading.Timer(0.1, control.stop).start()
        result = run_algorithm("_test_endless", BOARD, record=False, control=control)
        self.assertEqual(result.stats["result"], "stopped by user")


class TestNoLimitsByDefault(unittest.TestCase):
    def test_defaults_have_no_limit(self):
        import inspect
        from src import backtracking
        self.assertIsNone(inspect.signature(backtracking.solve)
                          .parameters["max_nodes"].default)
        # The MA runs until solved unless max_generations is given.
        result = run_algorithm("memetic", Board.from_file("puzzles/puzzle_01.txt"),
                               record=False, seed=1)
        self.assertTrue(result.solved)


if __name__ == "__main__":
    unittest.main()
