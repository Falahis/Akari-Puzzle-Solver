"""
First-run setup for a fresh clone, standard library only.

main.py calls ensure_environment() before importing anything from src/.
If numpy, matplotlib and pandas already import, it does nothing. Otherwise
it creates .venv next to this file (if missing), installs requirements.txt
into it, and re-runs the same command with the venv's Python, so that
`python main.py dashboard` works straight after `git clone`.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_DIR = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
REQUIRED_MODULES = ("numpy", "matplotlib", "pandas")
MIN_PYTHON = (3, 10)
_GUARD = "AKARI_BOOTSTRAPPED"


def _missing_modules() -> list[str]:
    return [m for m in REQUIRED_MODULES if importlib.util.find_spec(m) is None]


def _venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def _fail(message: str) -> None:
    print(f"\n[setup] {message}", file=sys.stderr)
    sys.exit(1)


def ensure_environment() -> None:
    if sys.version_info < MIN_PYTHON:
        _fail(f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+ is required "
              f"(this is {sys.version.split()[0]}).")

    if not _missing_modules():
        return

    if os.environ.get(_GUARD):
        _fail(f"Still missing {', '.join(_missing_modules())} after setup. "
              f"Try: {_venv_python()} -m pip install -r requirements.txt")

    py = _venv_python()
    if not py.exists():
        print(f"[setup] First run: creating virtual environment in {VENV_DIR}", flush=True)
        try:
            venv.create(VENV_DIR, with_pip=True)
        except Exception as err:  # e.g. Debian/Ubuntu without python3-venv
            _fail(f"Could not create the virtual environment ({err}).\n"
                  "On Debian/Ubuntu install it with: sudo apt install python3-venv")

    probe = subprocess.run([str(py), "-c", "import " + ", ".join(REQUIRED_MODULES)],
                           capture_output=True)
    if probe.returncode != 0:
        print("[setup] Installing dependencies from requirements.txt "
              "(one time, may take a minute)...", flush=True)
        result = subprocess.run(
            [str(py), "-m", "pip", "install", "--disable-pip-version-check",
             "-r", str(REQUIREMENTS)])
        if result.returncode != 0:
            _fail("pip install failed; see the output above.")
        print("[setup] Done. Starting...\n", flush=True)
    env = dict(os.environ, **{_GUARD: "1"})
    cmd = [str(py), str(ROOT / "main.py"), *sys.argv[1:]]
    sys.exit(subprocess.call(cmd, env=env, cwd=os.getcwd()))
