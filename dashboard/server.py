"""
Dashboard web server (Python standard library only, no extra dependencies).

    python main.py dashboard            -> http://127.0.0.1:8000

The browser page (dashboard/static/) lets you pick a puzzle and an
algorithm, runs it here through src.runner.run_algorithm, then replays the
recorded frames step by step.

Session timings live in SESSION_HISTORY, a plain in-memory list: they last
until the server process stops and are never written to disk. Puzzles made
with the Generate controls live the same way in GENERATED_PUZZLES (named
gen_<rows>x<cols>_<n>).

API:
    GET  /api/algorithms      registered algorithms (key, name, category, ...)
    GET  /api/puzzles         puzzle names found in puzzles/
    GET  /api/puzzle?name=X   the encoded grid of one puzzle
    POST /api/run             {"algorithm": key, "puzzle": name, "params": {}}
    POST /api/generate        {"rows", "cols", "seed", "black_rate",
                               "number_rate"} (all optional; missing size =
                               random) -> the new puzzle + its summary
    POST /api/control         {"action": "pause" | "resume" | "stop"} for the
                              run in progress (409 when nothing is running)
    GET  /api/history         this session's run summaries
    POST /api/history/clear   empty the session history
"""

from __future__ import annotations

import errno
import itertools
import json
import threading
import traceback
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from src.board import Board
from src.encoding import CODE_NAMES
from src.generator import generate_puzzle
from src.registry import list_algorithms
from src.recorder import RunControl
from src.runner import run_algorithm

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
PUZZLE_DIR = ROOT / "puzzles"

# Temporary per-session storage: cleared when the server stops.
SESSION_HISTORY: list[dict] = []
# One run at a time so parallel runs never distort each other's timings.
_RUN_LOCK = threading.Lock()
# Control of the run in progress (None when idle), for /api/control.
ACTIVE_CONTROL: RunControl | None = None
# Puzzles generated in this session, {name: Board}, in creation order.
GENERATED_PUZZLES: dict[str, Board] = {}
_GENERATED_COUNT = itertools.count(1)


def puzzle_names() -> list[str]:
    """Puzzle files first (sorted), then this session's generated ones."""
    files = sorted(p.stem for p in PUZZLE_DIR.glob("*.txt")
                   if not p.name.endswith(".solution.txt"))
    return files + [n for n in GENERATED_PUZZLES if n not in files]


def load_puzzle(name: str) -> Board:
    if name in GENERATED_PUZZLES:
        return GENERATED_PUZZLES[name]
    if name not in puzzle_names():
        raise KeyError(f"Unknown puzzle {name!r}")
    return Board.from_file(PUZZLE_DIR / f"{name}.txt")


def _optional(body: dict, key: str, kind, default=None):
    """body[key] converted with `kind`; missing / blank -> default."""
    value = body.get(key)
    if value is None or value == "":
        return default
    try:
        return kind(value)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a number, not {value!r}") from None


def generate_session_puzzle(body: dict) -> dict:
    """Generate a puzzle from request fields, keep it for this session and
    return its summary + grid."""
    gen = generate_puzzle(
        rows=_optional(body, "rows", int), cols=_optional(body, "cols", int),
        seed=_optional(body, "seed", int),
        black_rate=_optional(body, "black_rate", float, 0.20),
        number_rate=_optional(body, "number_rate", float, 0.60))
    gen.board.name = f"gen_{gen.board.rows}x{gen.board.cols}_{next(_GENERATED_COUNT)}"
    GENERATED_PUZZLES[gen.board.name] = gen.board
    return {**gen.summary(), **gen.board.to_dict()}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def log_message(self, fmt, *args):  # quieter console
        if not self.path.startswith("/api/"):
            return
        super().log_message(fmt, *args)

    # ------------------------------------------------------------ helpers
    def _json(self, payload, status=HTTPStatus.OK):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, message, status=HTTPStatus.BAD_REQUEST):
        self._json({"error": message}, status)

    # ------------------------------------------------------------ routes
    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/algorithms":
            self._json({"algorithms": [a.to_dict() for a in list_algorithms()],
                        "codes": {str(k): v for k, v in CODE_NAMES.items()}})
        elif url.path == "/api/puzzles":
            self._json({"puzzles": puzzle_names()})
        elif url.path == "/api/puzzle":
            name = parse_qs(url.query).get("name", [""])[0]
            try:
                self._json(load_puzzle(name).to_dict())
            except (KeyError, ValueError) as err:
                self._error(str(err), HTTPStatus.NOT_FOUND)
        elif url.path == "/api/history":
            self._json({"history": SESSION_HISTORY})
        else:
            super().do_GET()  # static files

    def do_POST(self):
        global ACTIVE_CONTROL
        url = urlparse(self.path)
        if url.path == "/api/history/clear":
            SESSION_HISTORY.clear()
            self._json({"history": SESSION_HISTORY})
            return
        if url.path == "/api/control":
            length = int(self.headers.get("Content-Length", 0))
            try:
                action = json.loads(self.rfile.read(length) or b"{}").get("action")
            except (ValueError, AttributeError):
                action = None
            control = ACTIVE_CONTROL
            if action not in ("pause", "resume", "stop"):
                self._error(f"Unknown action {action!r}")
            elif control is None:
                self._error("Nothing is running", HTTPStatus.CONFLICT)
            else:
                getattr(control, action)()
                self._json({"paused": control.paused, "stopped": control.stopped})
            return
        if url.path == "/api/generate":
            try:
                length = int(self.headers.get("Content-Length", 0))
                self._json(generate_session_puzzle(
                    json.loads(self.rfile.read(length) or b"{}")))
            except (ValueError, TypeError, AttributeError) as err:
                self._error(str(err))
            return
        if url.path != "/api/run":
            self._error("Not found", HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            board = load_puzzle(body.get("puzzle", ""))
            with _RUN_LOCK:
                ACTIVE_CONTROL = RunControl()
                try:
                    result = run_algorithm(body.get("algorithm", ""), board,
                                           control=ACTIVE_CONTROL,
                                           **(body.get("params") or {}))
                finally:
                    ACTIVE_CONTROL = None
        except NotImplementedError as err:
            self._error(str(err), HTTPStatus.NOT_IMPLEMENTED)
            return
        except (KeyError, ValueError, TypeError) as err:
            self._error(str(err))
            return
        except Exception as err:  # algorithm crashed: show it in the UI
            traceback.print_exc()
            self._error(f"{type(err).__name__}: {err}",
                        HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        SESSION_HISTORY.append(result.summary())
        payload = result.to_dict()
        payload["board"] = board.to_dict()
        self._json(payload)


def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    try:
        server = ThreadingHTTPServer((host, port), Handler)
    except OSError as err:
        if err.errno == errno.EADDRINUSE:
            raise SystemExit(
                f"Port {port} is already in use by another program. "
                f"Try another one, e.g.: python main.py dashboard --port {port + 10}"
            ) from None
        raise
    print(f"Akari dashboard running at http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard; session history discarded.")
    finally:
        server.server_close()
