"""
Memetic Algorithm solver (Phase 5), category "Evolutionary + Local Search".
Pseudocode: pseudocode/memetic.md.

The MA is the GA of src/genetic_algorithm.py (same chromosome, fitness,
selection, crossover, mutation and loop, through `evolve`) plus two things
the GA does not have:

A. Fixed-cell deduction (once, before evolution). Sure facts about every
   solution, found from the puzzle alone and repeated until nothing changes:
     * neighbours of a 0 can never hold a bulb               -> forbidden
     * a number whose open neighbours (not forbidden) are exactly as many as
       its number needs all of them (a 4, a 2 in a corner)   -> forced
     * a number that already has all its bulbs forced: its other
       neighbours                                             -> forbidden
     * cells lit by a forced bulb cannot hold a bulb          -> forbidden
     * a white cell whose every other light source (its row and column) is
       forbidden can only be lit by a bulb on itself          -> forced
   Every individual starts with the forced bulbs, and repair keeps them.

B. Deterministic repair (on every new individual, after mutation), in
   rounds. A round is:
     1. fixed cells    forced bulbs on, forbidden cells off
     2. conflicts      every row/column segment with 2+ bulbs keeps one
                       (forced first, then the one touching most numbers
                       that are not over-full) and loses the rest
     3. illumination   row-major scan; each unlit cell gets lit by a bulb on
                       itself or an unlit cell of its row/column. Candidates
                       are unlit, so no conflict is created. Prefer
                       candidates that help a number that still needs bulbs,
                       then the one that lights the most dark cells; avoid
                       cells that would over-fill a number, unless no other
                       candidate exists (it may break a number then: step 4
                       fixes it)
     4. numbers        numbered cells from 0 up to 4:
                       too many: remove the adjacent bulb whose removal
                         leaves the fewest cells dark, then re-light that
                         bulb's row and column as in step 3
                       too few: add a bulb on the adjacent cell with the
                         fewest conflicts, then the fewest newly lit cells,
                         and remove the bulbs it conflicts with
   Steps can undo each other (step 4 removes a bulb another number needed,
   step 3 lights a cell next to a full number), so rounds repeat while the
   fitness keeps improving (at most `repair_rounds`). The best state seen,
   including the one before repair, is kept: repair never makes an
   individual worse.
"""

from __future__ import annotations

from src.encoding import BULB, EMPTY
from src.genetic_algorithm import evolve, fitness
from src.registry import AlgorithmOutput, register
from src.validator import adjacent_bulb_count, bulb_would_overfill


# ------------------------------------------------------- A. fixed cells
def deduce_fixed_cells(board) -> tuple[set, set]:
    """Return (forced, forbidden): cells that hold a bulb, resp. never hold
    one, in every solution. Sound deductions only (see module docstring)."""
    forced: set = set()
    forbidden: set = {n for cell, need in board.numbered_cells.items()
                      if need == 0 for n in board.adjacent_whites[cell]}
    changed = True
    while changed:
        changed = False

        def force(cell):
            nonlocal changed
            if cell not in forced and cell not in forbidden:
                forced.add(cell)
                changed = True

        def forbid(cell):
            nonlocal changed
            if cell not in forbidden and cell not in forced:
                forbidden.add(cell)
                changed = True

        for number, need in board.numbered_cells.items():
            whites = board.adjacent_whites[number]
            open_ = [n for n in whites if n not in forbidden]
            if need and len(open_) == need:
                for n in open_:
                    force(n)
            if sum(n in forced for n in whites) == need:
                for n in whites:
                    if n not in forced:
                        forbid(n)
        for bulb in list(forced):
            for seen in board.visible[bulb]:
                forbid(seen)
        for cell in board.white_cells:
            if cell in forced or cell in forbidden:
                continue
            if all(v in forbidden for v in board.visible[cell]):
                force(cell)
    return forced, forbidden


# ------------------------------------------------------------ B. repair
class Repairer:
    """Deterministic repair for one board. Call it on a state; it changes
    the state in place (only through board.place_bulb / remove_bulb)."""

    def __init__(self, board, forced: set, forbidden: set, max_rounds: int = 5):
        self.board = board
        self.forced = forced
        self.forbidden = forbidden
        self.max_rounds = max_rounds
        # numbered cells in the order of the number pass: 0 first, 4 last
        self.numbers_low_first = sorted(board.numbered_cells,
                                        key=lambda c: (board.numbered_cells[c], c))

    def __call__(self, state) -> None:
        best, best_fit = state.copy(), fitness(self.board, state)
        for _ in range(self.max_rounds):
            self.apply_fixed_cells(state)
            self.resolve_conflicts(state)
            self.light_cells(state, self.board.white_cells)
            self.fix_numbers(state)
            fit = fitness(self.board, state)
            if fit >= best_fit:
                break                   # this round did not help: stop
            best, best_fit = state.copy(), fit
            if fit == 0:
                break
        state[...] = best

    # -- helpers --------------------------------------------------------
    def _needs_bulbs(self, state, number) -> bool:
        return (adjacent_bulb_count(self.board, state, number)
                < self.board.numbered_cells[number])

    def _bulbs_seen(self, state, cell) -> list:
        return [s for s in self.board.visible[cell] if state[s] == BULB]

    def _dark_after_removal(self, state, bulb) -> int:
        """How many cells (bulb included) nobody lights once `bulb` is gone."""
        dark = 0
        for target in (bulb, *self.board.visible[bulb]):
            if target != bulb and state[target] == BULB:
                continue
            if not any(s != bulb and state[s] == BULB
                       for s in self.board.visible[target]):
                dark += 1
        return dark

    # -- step 1 ---------------------------------------------------------
    def apply_fixed_cells(self, state) -> None:
        for cell in self.forbidden:
            if state[cell] == BULB:
                self.board.remove_bulb(state, cell)
        for cell in self.forced:
            if state[cell] != BULB:
                self.board.place_bulb(state, cell)

    # -- step 2 ---------------------------------------------------------
    def resolve_conflicts(self, state) -> None:
        for segment in self.board.segments:
            bulbs = [c for c in segment if state[c] == BULB]
            if len(bulbs) < 2:
                continue
            # keep the bulb whose removal would leave the most numbers short
            # (numbers that are not over-full count on it)
            keep = max(bulbs, key=lambda c: (
                c in self.forced,
                sum(adjacent_bulb_count(self.board, state, n)
                    <= self.board.numbered_cells[n]
                    for n in self.board.adjacent_numbers[c]),
                -bulbs.index(c)))       # tie: the first one in the segment
            for c in bulbs:
                if c != keep and c not in self.forced:
                    self.board.remove_bulb(state, c)

    # -- step 3 ---------------------------------------------------------
    def light_cells(self, state, cells, allow_overfill: bool = True) -> None:
        """Give every unlit cell among `cells` a light (conflict-free).
        allow_overfill=False never breaks a number (no last resort)."""
        board = self.board
        for cell in cells:
            if state[cell] != EMPTY:
                continue                # already lit or a bulb
            candidates = [c for c in (cell, *board.visible[cell])
                          if state[c] == EMPTY and c not in self.forbidden]
            if not candidates:
                continue
            safe = [c for c in candidates
                    if not bulb_would_overfill(board, state, c)]
            pool = safe or (candidates if allow_overfill else [])
            if not pool:                # last resort above may break a number
                continue
            choice = max(pool, key=lambda c: (
                sum(self._needs_bulbs(state, n) for n in board.adjacent_numbers[c]),
                sum(state[v] == EMPTY for v in board.visible[c]),
                -pool.index(c)))
            board.place_bulb(state, choice)

    # -- step 4 ---------------------------------------------------------
    def fix_numbers(self, state) -> None:
        board = self.board
        for number in self.numbers_low_first:
            need = board.numbered_cells[number]
            whites = board.adjacent_whites[number]

            # Too many bulbs: remove the one whose loss leaves least dark.
            while adjacent_bulb_count(board, state, number) > need:
                removable = [c for c in whites
                             if state[c] == BULB and c not in self.forced]
                if not removable:
                    break
                bulb = min(removable, key=lambda c: (
                    self._dark_after_removal(state, c), removable.index(c)))
                board.remove_bulb(state, bulb)
                # re-light its row and column, never next to a full number
                # (a last-resort bulb could be the one just removed, and
                # this loop would remove it again forever)
                self.light_cells(state, (bulb, *board.visible[bulb]),
                                 allow_overfill=False)

            # Too few bulbs: add the least disruptive one.
            while adjacent_bulb_count(board, state, number) < need:
                candidates = [c for c in whites
                              if state[c] != BULB and c not in self.forbidden
                              and not bulb_would_overfill(board, state, c)]
                if not candidates:
                    break
                cell = min(candidates, key=lambda c: (
                    len(self._bulbs_seen(state, c)),
                    sum(state[v] == EMPTY for v in board.visible[c]),
                    candidates.index(c)))
                for other in self._bulbs_seen(state, cell):
                    if other not in self.forced:
                        board.remove_bulb(state, other)
                board.place_bulb(state, cell)


# -------------------------------------------------------------- solver
@register(
    key="memetic",
    name="Memetic Algorithm",
    category="Evolutionary + Local Search",
    description="The Genetic Algorithm plus fixed-cell deduction and a "
                "deterministic repair (conflicts, illumination, numbers) "
                "applied to every individual each generation.",
)
def solve(board, recorder, repair_rounds: int = 5, **params) -> AlgorithmOutput:
    """MA = GA loop (same params as `genetic`) with repair as `improve`.
    Defaults differ from the GA: a smaller population (repair makes up for
    it) and no generation limit (it runs until solved; the dashboard can
    pause or stop it, and max_generations=N still sets a limit)."""
    params.setdefault("population_size", 30)
    params.setdefault("max_generations", None)
    params.pop("improve", None)

    forced, forbidden = deduce_fixed_cells(board)
    fixed_state = board.state_from_bulbs(forced)
    recorder.snapshot(fixed_state, f"deduction: {len(forced)} forced bulbs, "
                      f"{len(forbidden)} forbidden cells",
                      forced=len(forced), forbidden=len(forbidden))

    start = board.chromosome_from_state(fixed_state)
    repair = Repairer(board, forced, forbidden, max_rounds=repair_rounds)
    output = evolve(board, recorder, improve=repair, start_genes=start, **params)
    output.stats.update(forced_bulbs=len(forced), forbidden_cells=len(forbidden),
                        repair_rounds=repair_rounds)
    return output
