"""
Genetic Algorithm (Phase 4). Pseudocode: pseudocode/genetic.md.

Registered as `genetic` (category "Evolutionary"), so the dashboard and CLI
can run and compare it with Backtracking and the MA. The MA is built on it:
`evolve`, `fitness` and the operators below are the MA's GA part.

Chromosome: binary NumPy array, gene i <-> board.white_cells[i] (1 = bulb).
board.state_from_chromosome / chromosome_from_state convert to and from the
shared int8 state.

One generation:
    1. selection   tournament: pick `tournament_size` individuals at random,
                   the one with the lowest fitness becomes a parent
    2. crossover   "block" (default): swap a random rectangle of the grid
                   between the two parents; or "uniform": swap each gene
                   with probability `swap_rate`
    3. mutation    each gene flips on its own: a bulb is removed with
                   probability `remove_rate`, an empty cell gets a bulb with
                   probability `add_rate`
    4. evaluation  fitness of every child (lower is better, 0 = solved)
    The best `elite_count` individuals are copied unchanged into the next
    generation (elitism), so the best fitness never gets worse.

Fitness (penalties, lower is better), counted with validator helpers:
    numbered cell     5 per missing bulb, 3 per extra bulb
    line segment      (bulbs in it - 1) for every row/column run of white
                      cells holding more than one bulb (3 bulbs in a row -> 2)
    unlit white cell  1 each
Fitness 0 <=> the validator accepts the state (no bulbs on black is
guaranteed by the chromosome, which only covers white cells).

Reuse by the Memetic Algorithm: `evolve(..., improve=f)` calls f(state) on
every new individual (after mutation) before it is scored. The GA passes
improve=None; the MA passes its deterministic repair. Everything else
(selection, crossover, mutation, elitism, stopping) is the same code.
"""

from __future__ import annotations

import secrets
from typing import Callable

import numpy as np

from src.registry import AlgorithmOutput, register
from src.validator import number_violations, overloaded_segments, unlit_cells

# ----------------------------------------------------------------- fitness
MISSING_BULB_PENALTY = 5    # per bulb a numbered cell still needs
EXTRA_BULB_PENALTY = 3      # per bulb too many next to a numbered cell
SHARED_LINE_PENALTY = 1     # per bulb beyond the first in one line segment
UNLIT_PENALTY = 1           # per white cell nobody lights


def fitness_breakdown(board, state) -> dict:
    """Each penalty term separately (useful for the replay and debugging)."""
    missing = extra = 0
    for diff in number_violations(board, state).values():
        if diff < 0:
            missing += -diff
        else:
            extra += diff
    shared = sum(count - 1 for _, count in overloaded_segments(board, state))
    unlit = len(unlit_cells(board, state))
    return {
        "missing": missing, "extra": extra, "shared": shared, "unlit": unlit,
        "total": (MISSING_BULB_PENALTY * missing + EXTRA_BULB_PENALTY * extra
                  + SHARED_LINE_PENALTY * shared + UNLIT_PENALTY * unlit),
    }


def fitness(board, state) -> int:
    """Weighted penalty score of a state. 0 means a valid solution."""
    return fitness_breakdown(board, state)["total"]


# --------------------------------------------------------------- operators
def random_chromosome(board, rng: np.random.Generator, bulb_rate: float) -> np.ndarray:
    """Each white cell independently gets a bulb with probability bulb_rate."""
    return (rng.random(len(board.white_cells)) < bulb_rate).astype(np.uint8)


def tournament_select(population, scores, rng: np.random.Generator,
                      tournament_size: int) -> np.ndarray:
    """Pick `tournament_size` individuals at random; return the fittest."""
    picks = rng.integers(0, len(population), size=tournament_size)
    winner = min(picks, key=lambda i: scores[i])
    return population[winner]


def block_crossover(board, a: np.ndarray, b: np.ndarray,
                    rng: np.random.Generator):
    """Swap a random rectangle (rows r1..r2, columns c1..c2) between the
    parents. Neighbouring cells stay together, so a well-solved area (a
    satisfied number, a lit corner) is inherited as a whole."""
    r1, r2 = sorted(rng.integers(0, board.rows, size=2))
    c1, c2 = sorted(rng.integers(0, board.cols, size=2))
    rows, cols = _white_coords(board)
    inside = (rows >= r1) & (rows <= r2) & (cols >= c1) & (cols <= c2)
    return np.where(inside, b, a), np.where(inside, a, b)


def uniform_crossover(a: np.ndarray, b: np.ndarray, rng: np.random.Generator,
                      swap_rate: float):
    """Swap each gene between the parents with probability swap_rate."""
    swap = rng.random(len(a)) < swap_rate
    return np.where(swap, b, a), np.where(swap, a, b)


def mutate(genes: np.ndarray, rng: np.random.Generator,
           add_rate: float, remove_rate: float) -> np.ndarray:
    """Per gene: a bulb (1) turns off with probability remove_rate, an empty
    cell (0) gets a bulb with probability add_rate. Returns a new array."""
    roll = rng.random(len(genes))
    flip = np.where(genes == 1, roll < remove_rate, roll < add_rate)
    return np.where(flip, 1 - genes, genes).astype(np.uint8)


def _white_coords(board):
    """Row and column arrays of the white cells (gene order), cached."""
    cached = getattr(board, "_ga_white_coords", None)
    if cached is None:
        coords = np.array(board.white_cells, dtype=np.int16).reshape(-1, 2)
        cached = (coords[:, 0], coords[:, 1])
        board._ga_white_coords = cached
    return cached


# ------------------------------------------------------------- the GA loop
def evolve(board, recorder, *, improve: Callable | None = None,
           population_size: int = 50, max_generations: int | None = 500,
           init_bulb_rate: float = 0.05, crossover: str = "block",
           crossover_rate: float = 1.0, swap_rate: float = 0.05,
           add_rate: float = 0.01, remove_rate: float = 0.05,
           tournament_size: int = 3, elite_count: int = 2,
           seed: int | None = None, start_genes=None) -> AlgorithmOutput:
    """Generic generational loop shared by the GA and the MA.

    improve:     optional f(state) that changes a state in place (MA repair).
    start_genes: optional chromosome every individual starts from before its
                 random bulbs are added (the MA passes its forced bulbs).
    Stops when an individual reaches fitness 0 or after max_generations
    (None = no limit: runs until solved or stopped from outside).
    """
    if crossover not in ("block", "uniform"):
        raise ValueError(f"crossover must be 'block' or 'uniform', not {crossover!r}")
    if population_size < 2 or elite_count >= population_size:
        raise ValueError("need population_size >= 2 and elite_count < population_size")
    if seed is None:
        seed = secrets.randbits(32)     # still reported, so the run can be repeated
    rng = np.random.default_rng(seed)
    evaluations = 0

    def evaluate(genes):
        """Score one chromosome (after MA repair, if any)."""
        nonlocal evaluations
        evaluations += 1
        state = board.state_from_chromosome(genes)
        if improve is not None:
            improve(state)
            genes = board.chromosome_from_state(state)
        return genes, state, fitness(board, state)

    def next_population(raw):
        scored = [evaluate(g) for g in raw]
        return ([s[0] for s in scored], [s[1] for s in scored],
                [s[2] for s in scored])

    raw = [random_chromosome(board, rng, init_bulb_rate) for _ in range(population_size)]
    if start_genes is not None:
        raw = [np.maximum(g, start_genes).astype(np.uint8) for g in raw]
    population, states, scores = next_population(raw)

    best_i = int(np.argmin(scores))
    best_state, best_fit = states[best_i].copy(), scores[best_i]
    history = [best_fit]
    recorder.snapshot(best_state, f"generation 0: best fitness {best_fit}",
                      generation=0, best_fitness=best_fit)

    generation = 0
    while best_fit > 0 and (max_generations is None or generation < max_generations):
        generation += 1
        order = np.argsort(scores, kind="stable")
        children = [population[i].copy() for i in order[:elite_count]]
        while len(children) < population_size:
            a = tournament_select(population, scores, rng, tournament_size)
            b = tournament_select(population, scores, rng, tournament_size)
            if rng.random() < crossover_rate:
                if crossover == "block":
                    a, b = block_crossover(board, a, b, rng)
                else:
                    a, b = uniform_crossover(a, b, rng, swap_rate)
            children.append(mutate(a, rng, add_rate, remove_rate))
            children.append(mutate(b, rng, add_rate, remove_rate))
        population, states, scores = next_population(children[:population_size])

        best_i = int(np.argmin(scores))
        if scores[best_i] < best_fit:
            best_state, best_fit = states[best_i].copy(), scores[best_i]
        history.append(best_fit)
        recorder.snapshot(best_state,
                          f"generation {generation}: best fitness {best_fit}",
                          generation=generation, best_fitness=best_fit)

    stats = {
        "seed": int(seed),
        "generations": generation,
        "evaluations": evaluations,
        "best_fitness": int(best_fit),
        "best_breakdown": fitness_breakdown(board, best_state),
        "best_fitness_history": [int(f) for f in history],
        "result": ("solution found" if best_fit == 0
                   else f"stopped: {max_generations} generations reached"),
    }
    return AlgorithmOutput(state=best_state, iterations=generation,
                           fitness=float(best_fit), stats=stats)


# Plain-GA defaults (the MA keeps evolve's own defaults).
GA_POPULATION_SIZE = 150
GA_ADD_RATE = 0.005
GA_REMOVE_RATE = 0.02
GA_MAX_GENERATIONS = 1500


@register(
    key="genetic",
    name="Genetic Algorithm",
    category="Evolutionary",
    description="Plain GA: tournament selection, block crossover, bit-flip "
                "mutation and elitism on a binary bulb chromosome; no "
                "deduction or repair. Stops when solved or after "
                "max_generations (default 1500).",
)
def solve(board, recorder, **params) -> AlgorithmOutput:
    """Plain GA. Every keyword of `evolve` (except improve/start_genes) can be
    passed as a param, e.g. population_size=200, crossover="uniform".

    The plain GA's defaults differ from `evolve` (which the MA also uses):
    a bigger population, lower mutation and more generations. Measured on
    three 10x10 puzzles x 5 seeds: 50/1%/5%/500 solved 2/15, 150/0.5%/2%/1500
    solved 4/15; going lower still (200/0.3%/1%/2000) lost diversity and
    did worse on puzzle_01."""
    params.setdefault("population_size", GA_POPULATION_SIZE)
    params.setdefault("add_rate", GA_ADD_RATE)
    params.setdefault("remove_rate", GA_REMOVE_RATE)
    params.setdefault("max_generations", GA_MAX_GENERATIONS)
    params.pop("improve", None)
    params.pop("start_genes", None)
    return evolve(board, recorder, **params)
