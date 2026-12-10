"""
Static (matplotlib) pictures of a board state, for reports and the final
presentation. The interactive step-by-step view lives in dashboard/.

Colours match the dashboard: black cells dark, lit cells yellow, bulbs as
orange discs, violations (from a ValidationReport) outlined in red.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")  # file output only; works without a display
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402

from src.board import Board  # noqa: E402
from src.encoding import BLACK, BULB, LIT  # noqa: E402
from src.validator import ValidationReport  # noqa: E402

_COLORS = {"black": "#1d232b", "white": "#ffffff", "lit": "#fff1b8",
           "bulb": "#f5b700", "bad": "#d64545", "grid": "#c3c8cf"}


def draw_state(board: Board, state, ax=None, title: str | None = None,
               report: ValidationReport | None = None):
    """Draw `state` on a matplotlib Axes (created if not given) and return it."""
    if ax is None:
        _, ax = plt.subplots(figsize=(board.cols * 0.5 + 1, board.rows * 0.5 + 1))
    bad = set()
    if report is not None:
        bad.update(report.unlit)
        bad.update(report.numbers)
        bad.update(report.on_black)
        for a, b in report.conflicts:
            bad.update((a, b))

    for r in range(board.rows):
        for c in range(board.cols):
            code = int(state[r, c])
            x, y = c, board.rows - 1 - r
            if code >= BLACK:
                face = _COLORS["black"]
            elif code in (LIT, BULB):
                face = _COLORS["lit"]
            else:
                face = _COLORS["white"]
            ax.add_patch(Rectangle((x, y), 1, 1, facecolor=face,
                                   edgecolor=_COLORS["grid"], linewidth=0.8))
            if code >= 0:
                ax.text(x + 0.5, y + 0.5, str(code), color="white",
                        ha="center", va="center", fontweight="bold")
            if code == BULB:
                ax.add_patch(Circle((x + 0.5, y + 0.5), 0.3,
                                    color=_COLORS["bad"] if (r, c) in bad
                                    else _COLORS["bulb"]))
            if (r, c) in bad:
                ax.add_patch(Rectangle((x + 0.06, y + 0.06), 0.88, 0.88,
                                       fill=False, edgecolor=_COLORS["bad"],
                                       linewidth=2))

    ax.set_xlim(0, board.cols)
    ax.set_ylim(0, board.rows)
    ax.set_aspect("equal")
    ax.axis("off")
    if title:
        ax.set_title(title)
    return ax


def save_state_png(board: Board, state, path: str, title: str | None = None,
                   report: ValidationReport | None = None) -> None:
    ax = draw_state(board, state, title=title, report=report)
    ax.figure.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(ax.figure)
