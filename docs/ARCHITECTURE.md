# Architecture

How the pieces fit together, and the contracts every algorithm must follow.
Read this before implementing Backtracking, GA or MA.

```text
puzzles/*.txt ──► Board (src/board.py) ──► algorithm solve(board, recorder)
                         │                         │ recorder.snapshot(state)
                         │                         ▼
                         │                 AlgorithmOutput(state, iterations, ...)
                         ▼                         │
                 validator.validate ◄──────────────┤   src/runner.py times the call
                         │                         ▼
                         └──────────────► RunResult (solved, time, report, frames)
                                                   │
                         ┌─────────────────────────┼─────────────────────┐
                         ▼                         ▼                     ▼
                  main.py run (CLI)     dashboard (replay + timer)   experiments/
```

## 1. Cell encoding (`src/encoding.py`)

Every state is a 2-D NumPy array of `int8` (one byte per cell). All
algorithms use **only** these codes:

| Code   | Meaning                                   | Constant       |
|--------|-------------------------------------------|----------------|
| `0..4` | numbered black cell; needs exactly N bulbs | the number     |
| `-1`   | black cell without a number                | `BLACK`        |
| `-2`   | empty white cell (no bulb, not lit)        | `EMPTY`        |
| `-3`   | illuminated white cell                     | `LIT`          |
| `-4`   | white cell holding a bulb                  | `BULB`         |

Handy consequences:

- `code >= -1` is black, `code <= -2` is white, `code >= 0` is numbered.
- Black cells never change; only white cells move between EMPTY/LIT/BULB.
- If a white cell is `LIT`, some bulb already sees it, so putting a bulb
  there would create a conflict. `state[cell] == EMPTY` is a fast "safe to
  place" check for Backtracking.
- A bulb cell counts as lit.

Always import the constants (`from src.encoding import BULB, EMPTY, ...`)
rather than writing raw numbers.

## 2. Puzzle file format (`puzzles/*.txt`)

Plain text, one grid row per line:

```text
# comment lines start with '#'
X . . X . . . . . X
. 3 . . . . 0 . . .
```

| Char  | Cell                  |
|-------|-----------------------|
| `.`   | white                 |
| `X`   | black, no number      |
| `0-4` | numbered black        |

Spaces between cells are optional. Rows must all have the same length.
The loader rejects unknown characters, ragged rows, and numbers that cannot
fit their white neighbours.

A *state* file (e.g. `puzzle_01.solution.txt`) uses the same alphabet plus
`*` for a bulb; load it with `board.state_from_string(text)`. Solution files
are for tests only. The dashboard lists every `puzzles/*.txt` except
`*.solution.txt`.

`puzzle_01` was transcribed from `image.png` (the assignment sheet), and its
solution from the right-hand grid there. The test suite checks that the
validator accepts that solution.

## 3. Board (`src/board.py`)

`Board` is the static puzzle plus precomputed geometry:

| Attribute / method                | Use                                              |
|-----------------------------------|--------------------------------------------------|
| `grid`                            | read-only encoded puzzle (whites = EMPTY)        |
| `white_cells`, `white_index`      | row-major white cells; index = GA/MA gene index  |
| `numbered_cells`                  | `{cell: required count}`                         |
| `adjacent_whites[cell]`           | white neighbours of a numbered cell              |
| `visible[cell]`                   | white cells a bulb at `cell` lights              |
| `blank_state()`                   | fresh writable state                             |
| `place_bulb(state, cell)`         | set BULB and light its line of sight             |
| `remove_bulb(state, cell)`        | remove and un-light cells no other bulb reaches  |
| `relight(state)`                  | recompute all LIT/EMPTY from bulbs               |
| `state_from_chromosome(genes)`    | GA/MA: binary genes → state                      |
| `chromosome_from_state(state)`    | state → binary genes                             |
| `render(state)`                   | text picture (`*` bulb, `+` lit)                 |

`place_bulb` does not refuse conflicts, because GA/MA must be able to
represent bad states. Backtracking should check `state[cell] == EMPTY` first.

## 4. Validator (`src/validator.py`): single source of truth

`validate(board, state)` returns a `ValidationReport` with:

- `unlit`: white cells nobody lights (rule 1)
- `conflicts`: pairs of bulbs that see each other (rule 3)
- `numbers`: `{cell: actual - required}` for wrong numbered cells (rule 4)
- `on_black`: bulbs on black cells (corruption)
- `is_valid`, `total_violations` (unlit + conflicts + Σ|number diff|)

It recomputes lighting from bulb positions and ignores stored LIT codes, so
a stale state can never be judged valid. GA/MA fitness should be built on
`total_violations` or its parts.

For searches that build a state step by step there are partial checks:
`number_still_possible(board, state, cell, blocked)` (False when a numbered
cell already has too many bulbs, or can no longer get enough because too few
neighbours are still EMPTY and not in `blocked`) and
`broken_number_near(board, state, changed, blocked)` (runs that check on the
numbers next to the cells that just changed). They prove a branch is dead,
never that it is alive. Do not write rule checks inside an algorithm:
add a helper here instead (e.g. `adjacent_bulb_count`).

## 5. Algorithm registry (`src/registry.py`)

Each algorithm is one function plus metadata:

```python
from src.registry import register, AlgorithmOutput

@register(key="backtracking", name="Backtracking (basic)",
          category="Backtracking",
          description="One sentence shown in the dashboard.")
def solve(board, recorder, **params) -> AlgorithmOutput:
    state = board.blank_state()
    ...
    recorder.snapshot(state, "placed (3, 4)", depth=5)   # for the replay
    ...
    return AlgorithmOutput(state=state, iterations=nodes,
                           fitness=None, stats={"backtracks": b})
```

- `key`: stable id for the CLI/API. `name`: display name. `category`: the
  group in the dashboard selector.
- `**params` must all have defaults (the dashboard runs with none). Take a
  `seed` param for GA/MA so runs are reproducible.
- Return the best state found even on failure. The runner and validator
  decide `solved`.
- Do not time yourself; the runner does it.
- New module? Add it to `ALGORITHM_MODULES` in `src/registry.py`.

Registered now: `backtracking` (category "Backtracking", variant 1: row-major
search with number pruning; pseudocode in `pseudocode/backtracking.md`),
`genetic`, `memetic` (stubs that raise `NotImplementedError`, shown as
"not implemented" in the UI) and
`demo_greedy` (a tiny working example used to test the pipeline; usually
does not solve).

## 6. Recording steps (`src/recorder.py`)

`recorder.snapshot(state, note="", **stats)` copies the state (rows×cols
bytes) into a `Frame`. Call it whenever something worth seeing happens:

- Backtracking: every bulb placed / removed (note "place" / "backtrack").
- GA: once per generation with the best individual's state
  (`generation=g, best_fitness=f`).
- MA: as GA, plus optionally after repair.

Frames are capped (`max_frames`, default 2000). Past the cap the recorder
keeps every 2nd frame and doubles its stride, so huge runs still replay
evenly. The runner always adds the initial puzzle as the first frame and the
returned state as the last one. `NullRecorder` (used by
`run_algorithm(..., record=False)` and the CLI) records nothing, for clean
benchmark timing.

## 7. Runner and timing (`src/runner.py`)

`run_algorithm(key, board, record=True, **params) -> RunResult`:

1. snapshot of the initial puzzle
2. `time.perf_counter()` around the algorithm call only (loading, validation
   and serialisation are excluded; snapshot copies are included when
   recording)
3. `validate()` the returned state
4. package `solved`, `elapsed_seconds`, `iterations`, `fitness`, `stats`,
   `report`, `final_state`, `frames`

`RunResult.summary()` is a flat dict without frames, meant for CSV rows in
`experiments/` (Phase 7).

## 8. Dashboard (`dashboard/`)

`python main.py dashboard` starts `dashboard/server.py` (standard library
`http.server`, no extra dependencies) at http://127.0.0.1:8000.

- Toolbar: puzzle selector (from `puzzles/`), **Single / Compare** mode
  switch, and one Run button.
- Each algorithm lives in a *pane* (algorithm selector grouped by category,
  timer, board, result). Single mode shows pane A; Compare mode shows panes
  A and B side by side on the same puzzle. In `app.js` a pane is the `Pane`
  class, built from the `<template id="pane-template">` in `index.html`.
- **Run** posts to `/api/run` once per pane. In Compare mode A runs first,
  then B (never at the same time, so neither timing is distorted). A live
  counter ticks while waiting, then each timer shows the server-measured
  `elapsed_seconds`. If one side fails (e.g. not implemented), the other
  side still shows its result.
- One shared playback bar (play/pause, step, scrub, speed) drives every
  pane. In Compare mode, **Sync** chooses how the two replays line up:
  *Same step* advances both one frame per tick, so the one that needed
  fewer recorded steps finishes first. *Finish together* stretches both to
  the same length so their paths can be compared. On each pane's final
  frame, cells involved in violations are outlined in red.
- Compare mode adds a comparison table (solved, time, iterations,
  violations, bulbs, frames; the better value gets a ✓) and a one-line
  verdict.
- **Session history**: every run's summary is stored in `SESSION_HISTORY`, a
  Python list in the server process. It is never saved to disk and
  disappears when the server stops (the "temporary until the session ends"
  requirement). Runs are serialised with a lock so timings never overlap.

Front-end files are `dashboard/static/index.html`, `app.js` and `style.css`.
`app.js` repeats the cell codes at the top; keep them in sync with
`src/encoding.py`.

## 9. Tests

```bash
python -m unittest discover -s tests -t . -v
```

`tests/test_foundation.py` covers parsing, encoding, lighting, the
validator (with the reference solution), the recorder cap, the registry and
the runner. Add a test file per algorithm (e.g. `tests/test_backtracking.py`)
that asserts the result is `solved` on `puzzle_01`.
