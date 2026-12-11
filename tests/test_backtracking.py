"""
Tests for the Backtracking category and the search checks it relies on
(validator.number_still_possible / broken_number_near). Run with:

    python -m unittest discover -s tests -t . -v
"""

import unittest
from pathlib import Path

import numpy as np

from src.board import Board
from src.runner import run_algorithm
from src.validator import broken_number_near, is_solution, number_still_possible

ROOT = Path(__file__).resolve().parent.parent
PUZZLE = ROOT / "puzzles" / "puzzle_01.txt"
SOLUTION = ROOT / "puzzles" / "puzzle_01.solution.txt"


class TestSearchChecks(unittest.TestCase):
    def test_lit_neighbour_kills_a_four(self):
        # The 4 at (1,1) needs bulbs on all four sides. A bulb at (0,0)
        # lights (0,1), so the 4 loses a slot and is dead.
        b = Board.from_string("...\n.4.\n...")
        s = b.blank_state()
        self.assertTrue(number_still_possible(b, s, (1, 1)))
        b.place_bulb(s, (0, 0))
        self.assertFalse(number_still_possible(b, s, (1, 1)))
        self.assertEqual(broken_number_near(b, s, [(0, 1)]), (1, 1))

    def test_bulb_next_to_zero_is_too_many(self):
        b = Board.from_string(".0.")
        s = b.blank_state()
        b.place_bulb(s, (0, 0))
        self.assertFalse(number_still_possible(b, s, (0, 1)))

    def test_blocked_cell_is_not_a_free_slot(self):
        # The 2 has exactly two white neighbours; ruling one out kills it.
        b = Board.from_string(".2.")
        s = b.blank_state()
        self.assertTrue(number_still_possible(b, s, (0, 1)))
        self.assertFalse(number_still_possible(b, s, (0, 1), blocked={(0, 0)}))
        self.assertEqual(broken_number_near(b, s, [(0, 0)], {(0, 0)}), (0, 1))

    def test_satisfied_number_is_alive(self):
        b = Board.from_string(".1.")
        s = b.blank_state()
        b.place_bulb(s, (0, 0))
        self.assertTrue(number_still_possible(b, s, (0, 1)))
        self.assertIsNone(broken_number_near(b, s, [(0, 0)]))


class TestBacktracking(unittest.TestCase):
    def test_solves_puzzle_01_like_the_reference(self):
        board = Board.from_file(PUZZLE)
        result = run_algorithm("backtracking", board)
        self.assertTrue(result.solved)
        self.assertEqual(result.category, "Backtracking")
        self.assertEqual(result.stats["result"], "solution found")
        reference = board.state_from_string(SOLUTION.read_text())
        self.assertTrue(np.array_equal(result.final_state, reference))
        # The replay contains the placements and the backtracks.
        notes = [f.note for f in result.frames]
        self.assertTrue(any(n.startswith("place") for n in notes))
        self.assertTrue(any(n.startswith("backtrack") for n in notes))

    def test_solves_the_bigger_puzzle_02(self):
        # 14x14 generated puzzle; may have several solutions, so only the
        # validator's verdict is checked (not equality with the file).
        board = Board.from_file(ROOT / "puzzles" / "puzzle_02.txt")
        reference = board.state_from_string(
            (ROOT / "puzzles" / "puzzle_02.solution.txt").read_text())
        self.assertTrue(is_solution(board, reference))
        result = run_algorithm("backtracking", board, record=False)
        self.assertTrue(result.solved)

    def test_reports_when_no_solution_exists(self):
        # The only white cell touches a 0, so nothing can ever light it.
        board = Board.from_string("0.")
        result = run_algorithm("backtracking", board, record=False)
        self.assertFalse(result.solved)
        self.assertEqual(result.stats["result"], "no solution exists")

    def test_node_limit_stops_the_search(self):
        board = Board.from_file(PUZZLE)
        result = run_algorithm("backtracking", board, record=False, max_nodes=5)
        self.assertFalse(result.solved)
        self.assertTrue(result.stats["result"].startswith("stopped"))
        self.assertEqual(result.iterations, 5)


if __name__ == "__main__":
    unittest.main()
