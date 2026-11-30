"""
Master reproducible pipeline runner for the Whitefield Urban Heat Project.
Executes Steps 1–6 sequentially:
  1. 500m grid & OSM geospatial context
  2. Multi-season feature extraction
  3. Spatial autocorrelation & Getis-Ord Gi* hotspot analysis
  4. Spatial Block CV ML model comparison & SHAP explainability
  5. Satellite validation, priority scoring, regulation zones, compliance & alerts
  6. Database loading (SQLite + optional PostgreSQL/PostGIS)
"""

from __future__ import annotations

import argparse
import importlib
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

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def run_all(fetch_osm: bool = False) -> None:
    step1 = importlib.import_module("pipeline.01_build_grid_and_osm")
    step2 = importlib.import_module("pipeline.02_extract_features")
    step3 = importlib.import_module("pipeline.03_spatial_hotspots")
    step4 = importlib.import_module("pipeline.04_train_ml_and_shap")
    step5 = importlib.import_module("pipeline.05_validation_priority_zones")
    step6 = importlib.import_module("pipeline.06_load_database")

    print("=== [1/6] Building 500m x 500m Whitefield Grid & Spatial Context ===")
    step1.build_grid(fetch_osm=fetch_osm)

    print("\n=== [2/6] Extracting Multi-Season Satellite & Land Cover Features ===")
    step2.build_observations()

    print("\n=== [3/6] Computing PySAL Getis-Ord Gi* Hotspots & Buffer Analysis ===")
    step3.run_spatial_hotspots()

    print("\n=== [4/6] Training & Comparing ML Models (Spatial Block CV + SHAP) ===")
    step4.train_and_explain()

    print("\n=== [5/6] Running Validation, Priority Scoring, Zones, Compliance & Alerts ===")
    step5.run_validation_priority_zones()

    print("\n=== [6/6] Loading Spatial Database ===")
    step6.load_database()

    print("\nPipeline finished successfully.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run full Whitefield Urban Heat pipeline.")
    parser.add_argument("--fetch-osm", action="store_true", help="Fetch live OpenStreetMap features via OSMnx")
    args = parser.parse_args()
    run_all(fetch_osm=args.fetch_osm)
