# Memetic Algorithm — pseudocode

Category: **Evolutionary + Local Search**. Code: `src/memetic_algorithm.py`.
The MA runs the GA loop of `pseudocode/genetic.md` unchanged (same chromosome,
fitness, selection, crossover, mutation, elitism) and adds:

1. **Deduction**: sure facts found once from the puzzle.
2. **Repair**: a deterministic local search run on every new individual
   before it is scored.

## 1. Deduction (once)

```
DEDUCE(board):
    forbidden <- neighbours of every 0
    forced    <- {}
    repeat until nothing changes:
        for each numbered cell N:
            open <- neighbours of N not in forbidden
            if |open| = number(N):  add open to forced        # a 4, a cornered 2
            if forced neighbours of N = number(N):
                add N's other neighbours to forbidden         # N is already full
        for each forced bulb B:
            add every cell B lights to forbidden              # would see B
        for each white cell C not decided yet:
            if every cell in C's row/column is forbidden:
                add C to forced                               # only C can light C
    return forced, forbidden
```

Every rule is a sure consequence of the puzzle, so `forced` cells hold a
bulb and `forbidden` cells hold none in every solution. On puzzle_01:
7 forced, 42 forbidden (tested against the reference solution).
Every initial individual starts with the forced bulbs.

## 2. Repair (every individual, every generation)

```
REPAIR(state):
    best <- state
    repeat at most 5 rounds:
        FIXED_CELLS(state)
        CONFLICTS(state)
        LIGHT(state, all white cells, allow_overfill = true)
        NUMBERS(state)
        if FITNESS(state) >= FITNESS(best): stop      # round did not help
        best <- state
    state <- best                                     # never worse than before

FIXED_CELLS:  bulbs on forced cells, no bulbs on forbidden cells

CONFLICTS:
    for each segment with 2+ bulbs:
        keep one: forced first, then the one next to most numbers that are
        not over-full (removing it would leave them short), then the first
        remove the others (never a forced one)

LIGHT(cells, allow_overfill):
    for each cell U in cells, row-major, that is still unlit:
        candidates <- U and the cells in U's row/column that are unlit and
                      not forbidden                  # unlit => no conflict
        safe <- candidates that would not over-fill a number
        pool <- safe, or candidates if safe is empty and allow_overfill
        pick from pool: most numbers it helps (still short of bulbs),
                        then most dark cells it lights
        place a bulb there

NUMBERS:
    for each numbered cell N, from 0 up to 4:
        while N has too many bulbs:
            remove the non-forced neighbour bulb whose removal leaves the
            fewest cells dark
            LIGHT(that bulb's row and column, allow_overfill = false)
        while N has too few bulbs:
            candidates <- neighbours without a bulb, not forbidden, that
                          would not over-fill another number
            pick: fewest bulbs it would see (conflicts), then fewest cells lit
            remove the (non-forced) bulbs it sees; place the bulb
```

### Why rounds, and why "keep the best"

The steps can undo each other: NUMBERS may remove a bulb that another
number needed or that lit a cell, and LIGHT may need a cell next to a full
number. A second round fixes most of these. Keeping the best state seen
makes repair a true local improvement: it can never return an individual
worse than it received it.

### Why `allow_overfill = false` after a removal

With the last resort allowed, the cell picked to re-light the removed bulb's
line could be that same bulb's cell, next to the same over-full number. The
while loop would remove it again, forever. A test-run hung exactly like this.

## Results (puzzle_01, 20 seeds, population 30)

Solved 20/20, median 3.5 generations (max 21), median 0.12 s (max 0.48 s).
The plain GA solved 0/6 in 500 generations (population 100).
(That was with the old GA settings; the current plain-GA defaults and their
tuning are in `pseudocode/genetic.md`.)
