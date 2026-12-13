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
python main.py generate [--rows R --cols C --seed S --out puzzles/NAME]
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
  validity themselves (src/runner.py does both). snapshot() is also the
  pause/stop checkpoint (`RunControl` in src/recorder.py), so call it
  regularly in long loops. No default iteration limits: Backtracking and
  the MA run until done unless `max_nodes` / `max_generations` is passed.
- main.py calls `bootstrap.ensure_environment()` (stdlib only) before any
  src/ import: on a fresh clone it creates .venv, installs requirements and
  re-runs itself there. Keep main.py's top-level imports stdlib-only above it.
- Session run history lives only in memory (`SESSION_HISTORY` in
  dashboard/server.py), by design.
- `puzzles/puzzle_01.txt` and its `.solution.txt` were transcribed from
  image.png. Do not alter puzzle data.

## Status

Foundation done: encoding, board, validator, registry, recorder, runner,
dashboard (single + side-by-side compare mode), matplotlib visualization, tests.
Phase 3 started: category "Backtracking" has variant 1 `backtracking`
(row-major, prunes with `validator.broken_number_near`); further variants go
in the same category and module. Phases 4-5: GA and MA are implemented and
registered (`backtracking`, `genetic`, `memetic`; the GA was re-added to the
UI for the report's three-way comparison; Compare mode opens with
Backtracking vs MA). The MA reuses the GA loop via
`genetic_algorithm.evolve(improve=...)` and adds deduction + repair. The GA
fitness weights (5 missing / 3 extra / 1 per extra bulb in a segment / 1
unlit) are the team's choice; do not change them silently. Plain-GA
defaults (GA_* constants: population 150, add 0.5%, remove 2%, 1500
generations) were tuned up from 50/1%/5%/500; the MA keeps `evolve`'s. pseudocode/ holds
one file per algorithm. `puzzles/puzzle_02` (14x14) was generated from a
random valid bulb layout: solvable, may have several solutions, so tests
check it with the validator, not by equality. src/generator.py makes random solvable puzzles (random valid bulb layout
first, numbers read off it; uniqueness not checked), used by `main.py
generate`, tools/generate_puzzle.py and the dashboard Generate row
(in-memory `GENERATED_PUZZLES`). Phase 7: `python -m experiments.comparison` (8 puzzles:
puzzle_01/02 + generated 10x10/14x14, 10 seeds for GA/MA; was ~8 min, much longer since the GA
defaults became population 150 / 1500 generations; the committed results/ and
report section 5 still come from the old 50/1%/5%/500 GA, as the report says) writes
results/*.csv; `python -m experiments.results` makes results/summary.csv and
results/plots/. Report: docs/report/build_report.js (needs npm `docx`)
builds docs/report/Akari_Project_Report.docx from those plus the Graphviz
diagrams in docs/report/figures/src/.
Follow README section 8 phase order.
