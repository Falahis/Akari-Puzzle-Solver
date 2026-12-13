# Genetic Algorithm — pseudocode

Category: **Evolutionary**. Code: `src/genetic_algorithm.py`.
Shared checks: `src/validator.py`. The Memetic Algorithm reuses all of this
(see `pseudocode/memetic.md`).

## Terms

- **Chromosome**: one bit per white cell, in row-major order (`board.white_cells`).
  `1` = bulb, `0` = no bulb. Converted to a state with `board.state_from_chromosome`.
- **Segment**: a run of white cells in one row or column between black cells
  or the border (`board.segments`). All bulbs in one segment see each other.
- **Fitness**: a penalty score, lower is better, `0` = valid solution.

## Fitness

```
FITNESS(state):
    score <- 0
    for each numbered cell N:
        d <- bulbs next to N - number(N)
        if d < 0: score += 5 * (-d)              # missing bulbs
        if d > 0: score += 3 * d                 # extra bulbs
    for each segment S with k > 1 bulbs:
        score += k - 1                           # 3 bulbs in one run -> 2
    score += number of unlit white cells         # 1 each
    return score
```

`FITNESS = 0` exactly when the validator accepts the state (tested).

## Operators

```
RANDOM_CHROMOSOME:      each gene = 1 with probability init_bulb_rate (5%)

TOURNAMENT_SELECT(pop): pick 3 individuals at random, return the fittest

BLOCK_CROSSOVER(A, B):  (default)
    pick rows r1 <= r2 and columns c1 <= c2 at random
    child1 <- A, with every gene inside the rectangle taken from B
    child2 <- B, with every gene inside the rectangle taken from A

UNIFORM_CROSSOVER(A, B): (crossover="uniform")
    for each gene: swap it between the children with probability swap_rate (5%)

MUTATE(genes):
    for each gene:
        if 1: set to 0 with probability remove_rate (2%)
        if 0: set to 1 with probability add_rate   (0.5%)
```

## Main loop

```
GA(board):
    population <- 150 random chromosomes (population_size)
    score every individual
    best <- the fittest
    for generation 1 .. 1500, while FITNESS(best) > 0:
        next <- copies of the 2 fittest (elitism: best never gets worse)
        while next is not full:
            A, B <- TOURNAMENT_SELECT twice
            A, B <- CROSSOVER(A, B)                 # crossover_rate = 1.0
            add MUTATE(A), MUTATE(B) to next
        population <- next;  score every individual
        best <- fittest seen so far
        snapshot(best)                           # one replay frame per generation
    return best
```

## Default tuning (3 puzzles of 10x10: puzzle_01, gen_10x10_s1, gen_10x10_s3; 5 seeds each)

| Population / add / remove / generations | Solved | Time per run |
|-----------------------------------------|--------|--------------|
| 50 / 1% / 5% / 500 (old default)        | 2/15   | ~4 s         |
| 150 / 0.5% / 2% / 1500 (default)        | 4/15   | ~35 s        |
| 200 / 0.3% / 1% / 2000                  | 4/15   | ~55 s        |

The last row solved gen_10x10_s3 more often but none of puzzle_01 or
gen_10x10_s1: too little mutation, the population loses diversity.

## Earlier parameter notes (puzzle_01, 6 seeds, 500 generations, old population 50)

| Setting                          | Solved | Best fitness (median) |
|----------------------------------|--------|-----------------------|
| block, add 20% / remove 5%       | 0/6    | 28                    |
| block, add 1% / remove 5%        | 0/6    | 2.5                   |
| uniform 5%, add 1% / remove 5%   | 0/6    | 3.5                   |
| uniform 50%, add 1% / remove 5%  | 0/6    | 3.5                   |

Mutation rates are per gene, so the expected number of bulbs settles where
adds and removals balance: density = add / (add + remove). 20%/5% gives 80%
of the white cells as bulbs (a solution has about 26%), so that setting never
gets close. The plain GA gets near a solution but usually stalls a few
penalty points away: the missing step is the targeted repair the MA adds.

## Complexity

- One fitness evaluation: O(white cells × line length).
- One generation: population_size evaluations (about 15 ms for 100 on puzzle_01).
