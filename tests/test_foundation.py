"""
Tests for the shared foundation: encoding, board, validator, registry,
recorder and runner.  Run with:

    python -m unittest discover -s tests -v
"""

import unittest
from pathlib import Path

import numpy as np

from src.board import Board
from src.encoding import BLACK, BULB, CELL_DTYPE, EMPTY, LIT
from src.recorder import NullRecorder, Recorder
from src.registry import AlgorithmOutput, list_algorithms, register
from src.runner import run_algorithm
from src.validator import validate

ROOT = Path(__file__).resolve().parent.parent
PUZZLE = ROOT / "puzzles" / "puzzle_01.txt"
SOLUTION = ROOT / "puzzles" / "puzzle_01.solution.txt"


class TestBoard(unittest.TestCase):
    def setUp(self):
        self.board = Board.from_file(PUZZLE)

    def test_dimensions_and_counts(self):
        b = self.board
        self.assertEqual((b.rows, b.cols), (10, 10))
        self.assertEqual(len(b.white_cells), 76)
        self.assertEqual(len(b.black_cells), 24)
        self.assertEqual(len(b.numbered_cells), 13)
        self.assertEqual(b.grid.dtype, CELL_DTYPE)

    def test_encoding_of_cells(self):
        b = self.board
        self.assertEqual(b.grid[0, 0], BLACK)
        self.assertEqual(b.grid[0, 1], EMPTY)
        self.assertEqual(b.grid[2, 1], 3)
        self.assertEqual(b.grid[9, 9], 0)
        self.assertEqual(b.numbered_cells[(6, 7)], 2)

    def test_grid_is_read_only(self):
        with self.assertRaises(ValueError):
            self.board.grid[0, 1] = BULB

    def test_line_of_sight_stops_at_black(self):
        # (0,1): row stops at the black (0,0) and (0,3); column runs down to (9,1)?
        seen = set(self.board.visible[(0, 1)])
        self.assertIn((0, 2), seen)
        self.assertNotIn((0, 4), seen)          # behind black (0,3)
        self.assertIn((1, 1), seen)
        self.assertNotIn((2, 1), seen)          # (2,1) is the black '3'
        self.assertNotIn((0, 1), seen)          # never sees itself

    def test_place_and_remove_bulb_keep_lighting_consistent(self):
        b = self.board
        s = b.blank_state()
        b.place_bulb(s, (0, 1))
        self.assertEqual(s[0, 1], BULB)
        self.assertEqual(s[0, 2], LIT)
        self.assertEqual(s[1, 1], LIT)
        b.place_bulb(s, (1, 2))                 # also lights (1,1)
        b.remove_bulb(s, (0, 1))
        self.assertEqual(s[0, 1], EMPTY)
        self.assertEqual(s[1, 1], LIT)          # still lit by (1,2)
        self.assertEqual(s[0, 2], LIT)          # lit by (1,2) via column
        relit = s.copy()
        b.relight(relit)
        np.testing.assert_array_equal(s, relit)

    def test_cannot_place_on_black(self):
        with self.assertRaises(ValueError):
            self.board.place_bulb(self.board.blank_state(), (0, 0))

    def test_chromosome_roundtrip(self):
        b = self.board
        s = b.state_from_string(SOLUTION.read_text())
        genes = b.chromosome_from_state(s)
        self.assertEqual(len(genes), 76)
        np.testing.assert_array_equal(b.state_from_chromosome(genes), s)

    def test_bad_files_rejected(self):
        with self.assertRaises(ValueError):
            Board.from_string(". . X\n. .")          # ragged
        with self.assertRaises(ValueError):
            Board.from_string(". ? .")               # unknown char
        with self.assertRaises(ValueError):
            Board.from_string("X 4 X\nX . X")        # 4 needs 4 white neighbours


class TestValidator(unittest.TestCase):
    def setUp(self):
        self.board = Board.from_file(PUZZLE)
        self.solution = self.board.state_from_string(SOLUTION.read_text())

    def test_reference_solution_is_valid(self):
        report = validate(self.board, self.solution)
        self.assertTrue(report.is_valid, report.to_dict())
        self.assertEqual(report.total_violations, 0)

    def test_empty_board_everything_unlit(self):
        report = validate(self.board, self.board.blank_state())
        self.assertEqual(len(report.unlit), 76)
        self.assertFalse(report.is_valid)

    def test_conflict_detected(self):
        s = self.solution.copy()
        self.board.place_bulb(s, (0, 2))        # sees bulb at (0,1)
        report = validate(self.board, s)
        self.assertIn(((0, 1), (0, 2)), report.conflicts)

    def test_number_violation_detected(self):
        s = self.solution.copy()
        self.board.remove_bulb(s, (2, 0))       # neighbour of the '3' at (2,1)
        report = validate(self.board, s)
        self.assertEqual(report.numbers.get((2, 1)), -1)

    def test_ignores_stale_lit_codes(self):
        s = self.board.blank_state()
        s[s == EMPTY] = LIT                     # claims everything is lit
        self.assertEqual(len(validate(self.board, s).unlit), 76)


class TestRecorder(unittest.TestCase):
    def test_frames_are_capped_and_evenly_spaced(self):
        rec = Recorder(max_frames=10)
        state = np.zeros((2, 2), dtype=CELL_DTYPE)
        for _ in range(100):
            rec.snapshot(state)
        self.assertLessEqual(len(rec.frames), 10)
        steps = [f.step for f in rec.frames]
        gaps = {b - a for a, b in zip(steps, steps[1:])}
        self.assertEqual(len(gaps), 1)
        self.assertEqual(rec.calls, 100)

    def test_snapshot_copies_state(self):
        rec = Recorder()
        state = np.zeros((2, 2), dtype=CELL_DTYPE)
        rec.snapshot(state)
        state[0, 0] = BULB
        self.assertEqual(rec.frames[0].state[0, 0], 0)

    def test_frames_carry_run_time(self):
        rec = Recorder()
        state = np.zeros((2, 2), dtype=CELL_DTYPE)
        rec.snapshot(state)                 # before start: t = 0
        rec.start()
        rec.snapshot(state)
        rec.snapshot(state)
        rec.final(state, at=5.0)
        times = [f.t for f in rec.frames]
        self.assertEqual(times[0], 0.0)
        self.assertEqual(times, sorted(times))
        self.assertEqual(times[-1], 5.0)
        self.assertIn("t", rec.frames[1].to_dict())

    def test_runner_frame_times_end_at_elapsed(self):
        board = Board.from_file(ROOT / "puzzles" / "puzzle_01.txt")
        result = run_algorithm("backtracking", board)
        times = [f.t for f in result.frames]
        self.assertEqual(times, sorted(times))
        self.assertEqual(times[-1], result.elapsed_seconds)
        self.assertLessEqual(max(times[:-1]), result.elapsed_seconds)

    def test_null_recorder_keeps_nothing(self):
        rec = NullRecorder()
        rec.snapshot(np.zeros((1, 1)))
        self.assertEqual(rec.frames, [])


@register("_test_reference", "Reference (test only)", "Test")
def _reference_solver(board, recorder, **params):
    state = board.state_from_string(SOLUTION.read_text())
    recorder.snapshot(state, "loaded reference")
    return AlgorithmOutput(state=state, iterations=1)


class TestRegistryAndRunner(unittest.TestCase):
    def setUp(self):
        self.board = Board.from_file(PUZZLE)

    def test_required_algorithms_registered(self):
        keys = {a.key for a in list_algorithms()}
        self.assertTrue({"backtracking", "genetic", "memetic"} <= keys)

    def test_runner_validates_and_times(self):
        result = run_algorithm("_test_reference", self.board)
        self.assertTrue(result.solved)
        self.assertGreaterEqual(result.elapsed_seconds, 0)
        self.assertEqual(result.frames[0].note, "Initial puzzle")
        np.testing.assert_array_equal(result.frames[-1].state, result.final_state)

    def test_runner_reports_invalid_results(self):
        # a search stopped after 5 nodes returns an unfinished state
        result = run_algorithm("backtracking", self.board, max_nodes=5)
        self.assertFalse(result.solved)
        self.assertEqual(result.solved, result.report.is_valid)
        self.assertGreater(len(result.frames), 2)

    def test_runner_without_recording(self):
        result = run_algorithm("_test_reference", self.board, record=False)
        self.assertEqual(result.frames, [])
        self.assertTrue(result.solved)


if __name__ == "__main__":
    unittest.main()
