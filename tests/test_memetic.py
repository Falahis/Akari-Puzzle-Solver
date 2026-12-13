"""
Tests for the Memetic Algorithm (src/memetic_algorithm.py): fixed-cell
deduction, deterministic repair, and full runs. Run with:

    python -m unittest discover -s tests -t . -v
"""

import unittest
from pathlib import Path

import numpy as np

from src.board import Board
from src.genetic_algorithm import fitness
from src.memetic_algorithm import Repairer, deduce_fixed_cells
from src.runner import run_algorithm
from src.validator import overloaded_segments, unlit_cells

ROOT = Path(__file__).resolve().parent.parent
PUZZLE = ROOT / "puzzles" / "puzzle_01.txt"
SOLUTION = ROOT / "puzzles" / "puzzle_01.solution.txt"


def repairer(board):
    return Repairer(board, *deduce_fixed_cells(board))


class TestDeduction(unittest.TestCase):
    def test_four_forces_all_neighbours(self):
        b = Board.from_string("...\n.4.\n...")
        forced, forbidden = deduce_fixed_cells(b)
        self.assertEqual(forced, {(0, 1), (1, 0), (1, 2), (2, 1)})
        # the corners are lit by the forced bulbs, so no bulb can go there
        self.assertEqual(forbidden, {(0, 0), (0, 2), (2, 0), (2, 2)})

    def test_zero_forbids_and_cornered_cell_is_forced(self):
        # (0,0) sees only (1,0), which touches the 0: only a bulb on (0,0)
        # itself can light it.
        b = Board.from_string(".X\n.0")
        forced, forbidden = deduce_fixed_cells(b)
        self.assertIn((1, 0), forbidden)
        self.assertIn((0, 0), forced)

    def test_deductions_agree_with_the_reference(self):
        b = Board.from_file(PUZZLE)
        forced, forbidden = deduce_fixed_cells(b)
        bulbs = set(b.bulbs(b.state_from_string(SOLUTION.read_text())))
        self.assertTrue(forced)
        self.assertTrue(forced <= bulbs)
        self.assertFalse(forbidden & bulbs)


class TestRepair(unittest.TestCase):
    def test_removes_conflicts_and_lights_cells(self):
        b = Board.from_string(".....\n.X.X.\n.....")
        s = b.state_from_bulbs([(0, 0), (0, 4)])      # conflict, row 2 dark
        repairer(b)(s)
        self.assertEqual(overloaded_segments(b, s), [])
        self.assertEqual(unlit_cells(b, s), [])

    def test_fixes_an_overfull_number(self):
        b = Board.from_string(".0.\n.X.")
        s = b.state_from_bulbs([(0, 0), (0, 2)])
        repairer(b)(s)
        self.assertEqual(fitness(b, s), 0)

    def test_never_worse_and_lighting_stays_consistent(self):
        b = Board.from_file(PUZZLE)
        rep = repairer(b)
        rng = np.random.default_rng(5)
        for _ in range(100):
            genes = (rng.random(len(b.white_cells)) < 0.3).astype(np.uint8)
            s = b.state_from_chromosome(genes)
            before = fitness(b, s)
            rep(s)
            self.assertLessEqual(fitness(b, s), before)
            relit = s.copy()
            b.relight(relit)
            self.assertTrue(np.array_equal(relit, s))

    def test_deterministic(self):
        b = Board.from_file(PUZZLE)
        rep = repairer(b)
        genes = (np.random.default_rng(9).random(len(b.white_cells)) < 0.2)
        s1 = b.state_from_chromosome(genes.astype(np.uint8))
        s2 = s1.copy()
        rep(s1)
        rep(s2)
        self.assertTrue(np.array_equal(s1, s2))


class TestMemeticRuns(unittest.TestCase):
    def test_solves_a_puzzle_the_ga_struggles_with(self):
        # The plain GA solves this 5x5 in only 2 of 5 seeds (old 500-generation
        # defaults).
        b = Board.from_string("..1..\n.X...\n....0\n2..X.\n.....")
        for seed in range(5):
            self.assertTrue(run_algorithm("memetic", b, record=False,
                                          seed=seed).solved, f"seed {seed}")

    def test_solves_the_bigger_puzzle_02(self):
        b = Board.from_file(ROOT / "puzzles" / "puzzle_02.txt")
        for seed in range(3):
            self.assertTrue(run_algorithm("memetic", b, record=False,
                                          seed=seed).solved, f"seed {seed}")

    def test_solves_puzzle_01(self):
        b = Board.from_file(PUZZLE)
        for seed in range(3):
            result = run_algorithm("memetic", b, seed=seed)
            self.assertTrue(result.solved, f"seed {seed}")
            self.assertEqual(result.category, "Evolutionary + Local Search")
            self.assertEqual(result.stats["result"], "solution found")
        notes = [f.note for f in result.frames]
        self.assertTrue(any(n.startswith("deduction") for n in notes))


if __name__ == "__main__":
    unittest.main()
