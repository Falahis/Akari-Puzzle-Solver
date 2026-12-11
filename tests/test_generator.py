"""
Tests for the random puzzle generator (src/generator.py) and the
dashboard's in-memory generated puzzles. Run with:

    python -m unittest discover -s tests -t . -v
"""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.board import Board
from src.encoding import BULB
from src.generator import (MAX_SIZE, RANDOM_SIZE, generate_puzzle,
                           write_files)
from src.runner import run_algorithm
from src.validator import is_solution

ROOT = Path(__file__).resolve().parent.parent


class TestGenerator(unittest.TestCase):
    def test_specified_size_and_solvable(self):
        for rows, cols, seed in ((5, 5, 1), (7, 11, 2), (12, 4, 3), (20, 20, 4)):
            gen = generate_puzzle(rows, cols, seed=seed)
            self.assertEqual((gen.board.rows, gen.board.cols), (rows, cols))
            # The layout it was built from is a solution of the puzzle.
            self.assertTrue(is_solution(gen.board, gen.solution))

    def test_random_size_in_range(self):
        for seed in range(20):
            gen = generate_puzzle(seed=seed)
            for n in (gen.board.rows, gen.board.cols):
                self.assertTrue(RANDOM_SIZE[0] <= n <= RANDOM_SIZE[1])
            self.assertTrue(is_solution(gen.board, gen.solution))

    def test_one_dimension_given(self):
        gen = generate_puzzle(rows=9, seed=3)
        self.assertEqual(gen.board.rows, 9)
        self.assertTrue(RANDOM_SIZE[0] <= gen.board.cols <= RANDOM_SIZE[1])

    def test_same_seed_same_puzzle(self):
        a, b = generate_puzzle(seed=42), generate_puzzle(seed=42)
        self.assertEqual(a.board.name, b.board.name)
        self.assertTrue(np.array_equal(a.board.grid, b.board.grid))
        self.assertFalse(np.array_equal(
            a.board.grid, generate_puzzle(a.board.rows, a.board.cols, seed=43).board.grid))

    def test_reproduces_puzzle_02(self):
        # puzzle_02 was made by tools/generate_puzzle.py 14 14 2 ... 0.25 0.7
        gen = generate_puzzle(14, 14, seed=2, black_rate=0.25, number_rate=0.7,
                              symmetric=True)
        file = Board.from_file(ROOT / "puzzles" / "puzzle_02.txt")
        self.assertTrue(np.array_equal(gen.board.grid, file.grid))

    def test_walls_not_symmetric_by_default(self):
        mirrored = 0
        for seed in range(10):
            black = generate_puzzle(10, 13, seed=seed).board.grid >= -1
            mirrored += np.array_equal(black, black[::-1, ::-1])
        self.assertEqual(mirrored, 0)

    def test_symmetric_option(self):
        black = generate_puzzle(10, 13, seed=8, symmetric=True).board.grid >= -1
        self.assertTrue(np.array_equal(black, black[::-1, ::-1]))

    def test_rates(self):
        no_walls = generate_puzzle(6, 6, seed=1, black_rate=0.0)
        self.assertEqual(len(no_walls.board.black_cells), 0)
        all_numbered = generate_puzzle(8, 8, seed=1, number_rate=1.0)
        self.assertEqual(len(all_numbered.board.numbered_cells),
                         len(all_numbered.board.black_cells))
        no_numbers = generate_puzzle(8, 8, seed=1, number_rate=0.0)
        self.assertEqual(len(no_numbers.board.numbered_cells), 0)

    def test_bad_arguments(self):
        for kwargs in ({"rows": 2}, {"cols": MAX_SIZE + 1}, {"black_rate": 1.0},
                       {"black_rate": -0.1}, {"number_rate": 1.5}):
            with self.assertRaises(ValueError, msg=kwargs):
                generate_puzzle(**kwargs)

    def test_backtracking_solves_generated(self):
        gen = generate_puzzle(7, 7, seed=5)
        result = run_algorithm("backtracking", gen.board, record=False)
        self.assertTrue(result.solved)

    def test_write_files_round_trip(self):
        gen = generate_puzzle(8, 9, seed=6)
        with tempfile.TemporaryDirectory() as tmp:
            puzzle, solution = write_files(gen, Path(tmp) / "puzzle_x")
            board = Board.from_file(puzzle)
            self.assertTrue(np.array_equal(board.grid, gen.board.grid))
            state = board.state_from_string(solution.read_text())
            self.assertTrue(np.array_equal(state == BULB, gen.solution == BULB))
            self.assertTrue(is_solution(board, state))


class TestDashboardGenerate(unittest.TestCase):
    def setUp(self):
        from dashboard import server
        self.server = server
        server.GENERATED_PUZZLES.clear()

    def tearDown(self):
        self.server.GENERATED_PUZZLES.clear()

    def test_generated_puzzle_is_listed_and_loadable(self):
        out = self.server.generate_session_puzzle(
            {"rows": "6", "cols": 8, "seed": 9, "black_rate": 0.2, "number_rate": ""})
        self.assertEqual((out["rows"], out["cols"], out["seed"]), (6, 8, 9))
        self.assertIn(out["name"], self.server.puzzle_names())
        self.assertIn("puzzle_01", self.server.puzzle_names())
        board = self.server.load_puzzle(out["name"])
        self.assertEqual(board.grid.tolist(), out["grid"])

    def test_blank_fields_mean_random(self):
        out = self.server.generate_session_puzzle({"rows": "", "cols": None})
        self.assertTrue(RANDOM_SIZE[0] <= out["rows"] <= RANDOM_SIZE[1])

    def test_bad_field(self):
        with self.assertRaises(ValueError):
            self.server.generate_session_puzzle({"rows": "abc"})
        with self.assertRaises(ValueError):
            self.server.generate_session_puzzle({"rows": 1})


if __name__ == "__main__":
    unittest.main()
