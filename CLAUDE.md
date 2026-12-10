# CLAUDE.md

Akari (Light Up) solver for a university AI project: Backtracking, Genetic
Algorithm and Memetic Algorithm on the same puzzle, with a web dashboard that
replays each solve step by step. README.md is the assignment brief and
development rules; docs/ARCHITECTURE.md is the technical design. Read both
before changing code.

## Commands

```bash
source .venv/bin/activate                       # Python 3.14, numpy/matplotlib/pandas
python -m unittest discover -s tests -t . -v    # tests (no pytest installed)
python main.py list                             # registered algorithms
python main.py run <key> [-p puzzle] [--png f]  # one run, no recording
python main.py dashboard [--port 8000]          # web dashboard
```

## Non-negotiable conventions

- Cell encoding (src/encoding.py), int8 NumPy states: `0..4` numbered black,
  `-1` black, `-2` empty, `-3` lit, `-4` bulb. Use the named constants. Every
  algorithm works on these states; GA/MA chromosomes convert via
  `board.state_from_chromosome` / `chromosome_from_state`.
- One `Board` for all algorithms (src/board.py); change bulbs only via
  `place_bulb` / `remove_bulb` / `relight` so LIT stays consistent.
- Rules are checked only in src/validator.py. Algorithms call it and never
  duplicate rule logic.
- Algorithms are `@register(key, name, category, description)` functions
  `solve(board, recorder, **params) -> AlgorithmOutput` listed in
  `ALGORITHM_MODULES` (src/registry.py). They call `recorder.snapshot(...)`
  for the dashboard replay, never time themselves, and never decide
  validity themselves (src/runner.py does both).
- Session run history lives only in memory (`SESSION_HISTORY` in
  dashboard/server.py), by design.
- `puzzles/puzzle_01.txt` and its `.solution.txt` were transcribed from
  image.png. Do not alter puzzle data.

## Status

Foundation done: encoding, board, validator, registry, recorder, runner,
dashboard (single + side-by-side compare mode), matplotlib visualization, tests.
Phase 3 started: category "Backtracking" has variant 1 `backtracking`
(row-major, prunes with `validator.broken_number_near`); further variants go
in the same category and module. `genetic` and `memetic` are registered
stubs (`NotImplementedError`). pseudocode/ holds one file per algorithm. `demo_greedy` is a
pipeline demo, not a real solver. experiments/ is still empty (Phase 7).
Follow README section 8 phase order.
