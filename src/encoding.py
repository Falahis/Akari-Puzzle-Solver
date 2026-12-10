"""
Cell encoding shared by every part of the project.

A board *state* is a 2-D NumPy array of small signed integers (int8, one byte
per cell). Every algorithm reads and writes states using ONLY these codes.

    0..4  numbered black cell  (exactly N bulbs must touch it orthogonally)
    -1    black cell with no number (just a wall)
    -2    empty white cell      (no bulb, not lit)
    -3    illuminated white cell (no bulb, lit by at least one bulb)
    -4    white cell holding a bulb (a bulb cell also counts as lit)

Useful properties of this layout:
    * value >= -1  -> black cell  (blocks light, can never hold a bulb)
    * value <= -2  -> white cell  (can be EMPTY, LIT or BULB)
    * value >= 0   -> numbered black cell, the value IS the constraint
    * placing a bulb on a LIT cell means another bulb already sees it,
      so "state[r, c] == EMPTY" is a fast "no conflict here" test.

Black cells never change during solving; only white cells move between
EMPTY / LIT / BULB.
"""

import numpy as np

# The dtype used for every state array (values fit easily in -4..4).
CELL_DTYPE = np.int8

# Black cells
BLACK = -1          # black cell without a number
MIN_NUMBER = 0      # numbered black cells use the values 0..4 directly
MAX_NUMBER = 4

# White cells
EMPTY = -2          # white, unlit, no bulb
LIT = -3            # white, illuminated, no bulb
BULB = -4           # white, contains a bulb

# Human-readable names (used by the dashboard legend, logs and docs).
CODE_NAMES = {
    0: "black, needs 0 bulbs",
    1: "black, needs 1 bulb",
    2: "black, needs 2 bulbs",
    3: "black, needs 3 bulbs",
    4: "black, needs 4 bulbs",
    BLACK: "black (no number)",
    EMPTY: "empty white",
    LIT: "illuminated white",
    BULB: "bulb",
}

# Characters used in puzzle files (see docs/ARCHITECTURE.md, "Puzzle file format").
FILE_CHAR_TO_CODE = {
    ".": EMPTY,
    "X": BLACK,
    "x": BLACK,
    "0": 0, "1": 1, "2": 2, "3": 3, "4": 4,
}
# Extra characters accepted only when reading a *state* (e.g. a known solution).
STATE_CHAR_TO_CODE = {**FILE_CHAR_TO_CODE, "*": BULB, "+": LIT}
CODE_TO_CHAR = {EMPTY: ".", BLACK: "X", LIT: "+", BULB: "*",
                0: "0", 1: "1", 2: "2", 3: "3", 4: "4"}


def is_black(code: int) -> bool:
    """True for any black cell, numbered or not."""
    return code >= BLACK


def is_numbered(code: int) -> bool:
    """True for a black cell that carries a 0..4 constraint."""
    return code >= MIN_NUMBER


def is_white(code: int) -> bool:
    """True for a white cell in any of its states (EMPTY, LIT, BULB)."""
    return code <= EMPTY
