"""Launch the FastAPI + Leaflet Whitefield Urban Heat Decision-Support server."""

from __future__ import annotations

import argparse
import os
import socket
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

import uvicorn  # noqa: E402

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def _detect_lan_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            ip = socket.gethostbyname(socket.gethostname())
            return None if ip.startswith("127.") else ip
        except OSError:
            return None


def start_server(host: str = "0.0.0.0", port: int | None = None) -> None:
    resolved_port = port or int(os.environ.get("PORT", "8000"))
    lan_ip = _detect_lan_ip()
    print(f"\n=== Whitefield UHI Portal Running ===")
    print(f"  This device:       http://127.0.0.1:{resolved_port}")
    if lan_ip:
        print(f"  Same Wi-Fi device: http://{lan_ip}:{resolved_port}")
    print(f"  API Docs:          http://127.0.0.1:{resolved_port}/docs\n")
    uvicorn.run("backend.main:app", host=host, port=resolved_port, reload=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start the Whitefield Urban Heat server.")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()
    start_server(host=args.host, port=args.port)
