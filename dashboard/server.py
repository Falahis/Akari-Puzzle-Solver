"""
Dashboard web server (Python standard library only, no extra dependencies).

    python main.py dashboard            -> http://127.0.0.1:8000

The browser page (dashboard/static/) lets you pick a puzzle and an
algorithm, runs it here through src.runner.run_algorithm, then replays the
recorded frames step by step.

Session timings live in SESSION_HISTORY, a plain in-memory list: they last
until the server process stops and are never written to disk.

API:
    GET  /api/algorithms      registered algorithms (key, name, category, ...)
    GET  /api/puzzles         puzzle names found in puzzles/
    GET  /api/puzzle?name=X   the encoded grid of one puzzle
    POST /api/run             {"algorithm": key, "puzzle": name, "params": {}}
    GET  /api/history         this session's run summaries
    POST /api/history/clear   empty the session history
"""

from __future__ import annotations

import errno
import json
import threading
import traceback
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from src.board import Board
from src.encoding import CODE_NAMES
from src.registry import list_algorithms
from src.runner import run_algorithm

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
PUZZLE_DIR = ROOT / "puzzles"

# Temporary per-session storage: cleared when the server stops.
SESSION_HISTORY: list[dict] = []
# One run at a time so parallel runs never distort each other's timings.
_RUN_LOCK = threading.Lock()


def puzzle_names() -> list[str]:
    return sorted(p.stem for p in PUZZLE_DIR.glob("*.txt")
                  if not p.name.endswith(".solution.txt"))


def load_puzzle(name: str) -> Board:
    if name not in puzzle_names():
        raise KeyError(f"Unknown puzzle {name!r}")
    return Board.from_file(PUZZLE_DIR / f"{name}.txt")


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
        url = urlparse(self.path)
        if url.path == "/api/history/clear":
            SESSION_HISTORY.clear()
            self._json({"history": SESSION_HISTORY})
            return
        if url.path != "/api/run":
            self._error("Not found", HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            board = load_puzzle(body.get("puzzle", ""))
            with _RUN_LOCK:
                result = run_algorithm(body.get("algorithm", ""), board,
                                       **(body.get("params") or {}))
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
    print(f"Akari dashboard running at http://{host}:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard; session history discarded.")
    finally:
        server.server_close()
