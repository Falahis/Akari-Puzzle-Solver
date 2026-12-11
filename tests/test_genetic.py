"""
Tests for the Genetic Algorithm (src/genetic_algorithm.py) and the validator
helpers it uses (overloaded_segments, bulb_would_overfill). Run with:

    python -m unittest discover -s tests -t . -v
"""

import unittest
from pathlib import Path

import numpy as np

from src.board import Board
from src.genetic_algorithm import (
    block_crossover, fitness, fitness_breakdown, mutate, random_chromosome,
    uniform_crossover,
)
from src.genetic_algorithm import solve as ga_solve
from src.recorder import NullRecorder, Recorder
from src.validator import bulb_would_overfill, is_solution, overloaded_segments

ROOT = Path(__file__).resolve().parent.parent
PUZZLE = ROOT / "puzzles" / "puzzle_01.txt"
SOLUTION = ROOT / "puzzles" / "puzzle_01.solution.txt"


class TestSegmentsAndHelpers(unittest.TestCase):
    def test_segments_are_cut_by_black_cells(self):
        b = Board.from_string("..X.\n....")
        rows = {s for s in b.segments if len({r for r, _ in s}) == 1}
        self.assertIn(((0, 0), (0, 1)), rows)
        self.assertIn(((0, 3),), rows)
        self.assertIn(((1, 0), (1, 1), (1, 2), (1, 3)), rows)
        self.assertIn(((1, 2),), b.segments)          # column 2 below the X

    def test_overloaded_segment_counts_bulbs(self):
        b = Board.from_string("....")
        s = b.state_from_bulbs([(0, 0), (0, 1), (0, 3)])
        self.assertEqual(overloaded_segments(b, s), [(b.segments[0], 3)])

    def test_bulb_would_overfill(self):
        b = Board.from_string(".1.")
        s = b.blank_state()
        self.assertFalse(bulb_would_overfill(b, s, (0, 0)))
        b.place_bulb(s, (0, 0))
        self.assertTrue(bulb_would_overfill(b, s, (0, 2)))


class TestFitness(unittest.TestCase):
    def test_reference_solution_scores_zero(self):
        b = Board.from_file(PUZZLE)
        ref = b.state_from_string(SOLUTION.read_text())
        self.assertEqual(fitness(b, ref), 0)

    def test_weights(self):
        b = Board.from_string(".1.")
        empty = b.blank_state()                       # 1 missing, 2 unlit
        self.assertEqual(fitness_breakdown(b, empty),
                         {"missing": 1, "extra": 0, "shared": 0, "unlit": 2,
                          "total": 5 + 2})
        both = b.state_from_bulbs([(0, 0), (0, 2)])   # 1 extra
        self.assertEqual(fitness(b, both), 3)
        row = Board.from_string("...")
        three = row.state_from_bulbs([(0, 0), (0, 1), (0, 2)])
        self.assertEqual(fitness(row, three), 2)      # 3 bulbs in a row -> 2

    def test_zero_iff_validator_accepts(self):
        b = Board.from_file(PUZZLE)
        rng = np.random.default_rng(0)
        ref = b.chromosome_from_state(b.state_from_string(SOLUTION.read_text()))
        for _ in range(200):
            genes = ref.copy()
            flips = rng.integers(0, len(genes), size=rng.integers(0, 3))
            genes[flips] ^= 1
            s = b.state_from_chromosome(genes)
            self.assertEqual(fitness(b, s) == 0, is_solution(b, s))


class TestOperators(unittest.TestCase):
    def setUp(self):
        self.board = Board.from_file(PUZZLE)
        self.rng = np.random.default_rng(1)
        n = len(self.board.white_cells)
        self.a = np.zeros(n, dtype=np.uint8)
        self.b = np.ones(n, dtype=np.uint8)

    def test_initial_rate(self):
        genes = random_chromosome(self.board, self.rng, 0.0)
        self.assertEqual(genes.sum(), 0)
        genes = random_chromosome(self.board, self.rng, 1.0)
        self.assertEqual(genes.sum(), len(genes))

    def test_crossovers_swap_genes_between_children(self):
        for c1, c2 in (block_crossover(self.board, self.a, self.b, self.rng),
                       uniform_crossover(self.a, self.b, self.rng, 0.5)):
            self.assertTrue(np.all(c1 + c2 == 1))     # each gene goes to one child

    def test_block_crossover_swaps_a_rectangle(self):
        c1, _ = block_crossover(self.board, self.a, self.b, self.rng)
        cells = [cell for cell, g in zip(self.board.white_cells, c1) if g]
        rows = [r for r, _ in cells]
        cols = [c for _, c in cells]
        inside = [cell for cell in self.board.white_cells
                  if min(rows) <= cell[0] <= max(rows)
                  and min(cols) <= cell[1] <= max(cols)]
        self.assertEqual(sorted(cells), sorted(inside))

    def test_mutation_rates(self):
        self.assertTrue(np.array_equal(mutate(self.a, self.rng, 0, 0), self.a))
        self.assertTrue(np.array_equal(mutate(self.a, self.rng, 1, 0), self.b))
        self.assertTrue(np.array_equal(mutate(self.b, self.rng, 0, 1), self.a))


class TestGeneticRuns(unittest.TestCase):
    """The GA is not registered (not in the UI), so it is called directly."""

    def test_solves_a_small_puzzle(self):
        # solvable (backtracking agrees); seed 0 solves it in a few generations
        b = Board.from_string(".1..\n...X\nX...\n..0.")
        out = ga_solve(b, NullRecorder(), seed=0)
        self.assertTrue(is_solution(b, out.state))
        self.assertEqual(out.fitness, 0)
        self.assertEqual(out.stats["result"], "solution found")

    def test_same_seed_same_run(self):
        b = Board.from_file(PUZZLE)
        runs = [ga_solve(b, NullRecorder(), seed=7, max_generations=20)
                for _ in range(2)]
        self.assertEqual(runs[0].stats["best_fitness_history"],
                         runs[1].stats["best_fitness_history"])
        self.assertTrue(np.array_equal(runs[0].state, runs[1].state))

    def test_elitism_and_generation_limit(self):
        b = Board.from_file(PUZZLE)
        recorder = Recorder()
        out = ga_solve(b, recorder, seed=3, max_generations=15)
        history = out.stats["best_fitness_history"]
        self.assertEqual(out.iterations, 15)
        self.assertEqual(len(history), 16)
        self.assertTrue(all(x >= y for x, y in zip(history, history[1:])))
        self.assertEqual(out.fitness, fitness(b, out.state))
        self.assertTrue(any(f.note.startswith("generation") for f in recorder.frames))


if __name__ == "__main__":
    unittest.main()
