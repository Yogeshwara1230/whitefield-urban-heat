"""
One-command / one-click launcher for the entire Whitefield Urban Heat Project:
1. Runs the full 6-step spatial + ML + SHAP + database pipeline
2. Starts the FastAPI + 12-page Leaflet web server at http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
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
    raise SystemExit(
        subprocess.call([str(VENV_PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]], env=env)
    )

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from run_pipeline import run_all as run_pipeline_all  # noqa: E402
from run_server import start_server  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full pipeline and launch Whitefield Urban Heat server.")
    parser.add_argument("--fetch-osm", action="store_true", help="Fetch live OpenStreetMap features via OSMnx")
    parser.add_argument("--with-tests", action="store_true", help="Run pytest suite before starting server")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()

    run_pipeline_all(fetch_osm=args.fetch_osm)

    if args.with_tests:
        import pytest

        print("\n=== Running Verification Tests ===")
        rc = pytest.main(["-v", str(ROOT_DIR / "tests")])
        if rc != 0:
            raise SystemExit(rc)

    start_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
