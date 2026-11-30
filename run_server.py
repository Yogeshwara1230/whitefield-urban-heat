"""Launch the FastAPI + Leaflet Whitefield Urban Heat Decision-Support server."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
VENV_PYTHON = ROOT_DIR / ".venv" / "Scripts" / "python.exe"
if (
    sys.prefix == sys.base_prefix
    and VENV_PYTHON.exists()
    and os.environ.get("_WF_VENV_DELEGATED") != "1"
):
    env = {**os.environ, "_WF_VENV_DELEGATED": "1"}
    raise SystemExit(subprocess.call([str(VENV_PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]], env=env))

import uvicorn

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


if __name__ == "__main__":
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=False)
