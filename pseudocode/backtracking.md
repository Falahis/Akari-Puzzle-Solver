# Backtracking — pseudocode

Category: **Backtracking**. Every variant searches the same tree; they differ
in cell order and in how early they cut dead branches.
Code: `src/backtracking.py`. Shared checks: `src/validator.py`.

## Terms

- **Node**: one state, the board matrix (`EMPTY`, `LIT`, `BULB`, black cells).
  Going down the tree changes it; going back up undoes the change.
- **Choice point**: a white cell that is still `EMPTY` when the scan reaches
  it. A `LIT` cell is never a choice, because a bulb there would see another bulb.
- **blocked**: cells the search decided to leave without a bulb. They are
  still `EMPTY` in the matrix, but they are no longer free slots.
- **placed(N)**: bulbs touching numbered cell N.
- **open(N)**: neighbours of N that are `EMPTY` and not blocked.

## Shared check (validator)

```
NUMBER_STILL_POSSIBLE(N):
    return placed(N) <= need(N)                  # not too many already
       and placed(N) + open(N) >= need(N)        # enough free slots left

BROKEN_NUMBER_NEAR(changed_cells):
    for each numbered cell N next to any cell in changed_cells:
        if not NUMBER_STILL_POSSIBLE(N):
            return N                             # branch is dead
    return none
```

Only numbers next to a changed cell can change status, so checking just
those is enough. Passing this check means "not broken yet", not "will work".

## Variant 1: `backtracking` (basic)

```
SOLVE(board):
    state   <- blank board
    cells   <- white cells, left to right, top to bottom
    blocked <- {}
    if SEARCH(0): return state                  # solution found
    else:         return "no solution exists"

SEARCH(k):
    skip forward while cells[k] is LIT          # not a choice
    if k = end of cells:
        return VALIDATOR.is_solution(state)     # leaf: is every cell lit?

    c <- cells[k]                               # the cell we decide now

    # ---------- Branch 1: try a bulb on c ----------
    newly_lit <- the EMPTY cells in c's row and column
                 (stopping at black cells); the bulb will light them
    PLACE_BULB(c)                               # c becomes BULB, newly_lit become LIT

    changed <- c + newly_lit                    # these cells just stopped being free
    if no number next to a changed cell is broken:
        result <- SEARCH(k + 1)                 # decide the next cell
        if result = true:
            return true                         # solved: stop everything

    # we get here if the branch was dead, or the search below it failed
    REMOVE_BULB(c)                              # undo: c and newly_lit become EMPTY again

    # ---------- Branch 2: try NO bulb on c ----------
    add c to blocked                            # c stays EMPTY but is no longer a free slot

    if no number next to c is broken:
        result <- SEARCH(k + 1)                 # decide the next cell
        if result = true:
            return true                         # solved: stop everything

    remove c from blocked                       # undo: c is undecided again

    # ---------- both branches failed ----------
    return false                                # the cell before c must change its choice
```

### Why it can go back very far

The check only proves that a branch is dead. A branch that passes it can
still fail much deeper. Example: a `2` still has two free neighbours, but one
of them also touches a `0`. When the scan reaches that cell, a bulb breaks the
`0` and no bulb breaks the `2`. Both branches die, so `SEARCH` returns false
to the previous cell, which tries its other branch. This repeats as far up
as needed, possibly to the first bulb.

### Complexity

- Worst case: O(2^w) nodes, where w = number of white cells (two branches each).
- Each step costs O(row + column length) to light cells and check numbers.
- Pruning lowers the number of nodes actually visited, not the worst case.
  Measured on puzzle_01 (76 white cells): 566 nodes, 498 cut branches.
