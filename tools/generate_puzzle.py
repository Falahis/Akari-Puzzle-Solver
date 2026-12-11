"""Generate a solvable Akari puzzle (several solutions allowed).

    python tools/generate_puzzle.py ROWS COLS SEED OUT_STEM [BLACK_RATE] [NUMBER_RATE]
    python tools/generate_puzzle.py 14 14 2 puzzles/puzzle_02 0.25 0.7   # puzzle_02

Kept for the command above; the logic lives in src/generator.py (see there
for how it works). `python main.py generate` does the same with optional
arguments, including a random size, and without symmetry.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.generator import generate_puzzle, write_files

rows, cols, seed, out = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
black_rate = float(sys.argv[5]) if len(sys.argv) > 5 else 0.20
number_rate = float(sys.argv[6]) if len(sys.argv) > 6 else 0.60

# symmetric=True: the walls of puzzle_02 were made point-symmetric
gen = generate_puzzle(rows, cols, seed, black_rate, number_rate,
                      name=Path(out).name, symmetric=True)
write_files(gen, out)
s = gen.summary()
print(gen.board.render())
print(f"{s['white']} white, {s['numbered']} numbered, {s['bulbs']} bulbs")
