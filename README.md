# Whitefield Urban Heat Project — Decision-Support & Regulation Platform

A full-stack geospatial analytics, machine learning, and municipal decision-support platform for **Whitefield, East Bengaluru** (`77.70°E–77.78°E, 12.95°N–13.02°N`) gridded at **500 m × 500 m** resolution.

---

## Important Methodological & Regulatory Limits

- **Proposed Thresholds Only:** Heat zone thresholds (Red / Orange / Yellow / Green) and building-rule triggers are **proposals** for policy screening until calibrated against validated multi-year local observations and ratified by BBMP/BDA authorities.
- **Zone-Level Screening (500 m):** A 500 m × 500 m grid supports neighborhood/zone-level screening and strategic mitigation planning, **not** plot-level legal enforcement.
- **Advisory Support Only:** This platform supports evidence-based rule-making; it does **not** replace statutory BBMP Building Bye-Laws, BDA Revised Master Plan (RMP) norms, or Karnataka Town and Country Planning regulations.
- **Data Provenance:** Where live GEE/Overpass exports are not supplied locally, the repository provides reproducible, spatially anchored benchmark datasets calibrated to Whitefield's geography (ITPL/EPIP, Varthur Lake, Kundalahalli Lake, Brookefield, Kadugodi, Hoodi, Hope Farm) clearly tagged in metadata and API responses, alongside ready-to-run Google Earth Engine and OSMnx ingestion scripts.

---

## Architecture & Pipeline

1. **Satellite & Open Data Ingestion** (`gee/` & `pipeline/01_build_grid_and_osm.py`): Landsat 8/9 thermal Band 10 (LST), Sentinel-2 (NDVI, NDBI, NDWI), OpenStreetMap (road density, buildings, waterbodies), ESA WorldCover, SRTM elevation, WorldPop, VIIRS night lights, plus ERA5-Land, MODIS, and IMD/KSNDMC validation feeds.
2. **Feature Engineering & Zonal Statistics** (`pipeline/02_extract_features.py`): Multi-season 500 m grid dataset across 2023–2025.
3. **Spatial Hotspot Detection** (`pipeline/03_spatial_hotspots.py`): PySAL/ESDA Getis-Ord $G_i^*$ z-scores, Global Moran's $I$, land-use vs. LST comparison, and water/green buffer decay analysis.
4. **Spatial Block CV & ML Explainability** (`pipeline/04_train_ml_and_shap.py`): 5-fold spatial block cross-validation comparing Linear Regression, Decision Tree, Random Forest, and XGBoost (MAE, RMSE, $R^2$), automatic best-model selection, and global + per-cell SHAP attributions.
5. **Validation, Priority, Regulation, Compliance & Alerts** (`pipeline/05_validation_priority_zones.py`).
6. **Spatial Database Storage** (`sql/schema.sql`, `pipeline/06_load_database.py`): Supports PostgreSQL + PostGIS (`DATABASE_URL=postgresql://...`) with automatic local SQLite fallback (`data/whitefield_heat.db`) for zero-config laptop execution.
7. **FastAPI + 12-Page Leaflet Web Platform** (`backend/main.py`, `frontend/`).

---

## Quick Start (Laptop)

```powershell
# 1. Activate environment
.\.venv\Scripts\Activate.ps1

# 2. Run the full reproducible spatial + ML pipeline
python run_pipeline.py

# 3. Launch the FastAPI + Leaflet decision-support website
python run_server.py
```

Open **http://127.0.0.1:8000** in your browser. Interactive API docs are available at **http://127.0.0.1:8000/docs**.

### Optional: PostgreSQL + PostGIS

```powershell
$env:DATABASE_URL="postgresql+psycopg2://postgres:password@localhost:5432/whitefield_heat"
psql -U postgres -d whitefield_heat -f sql/schema.sql
python run_pipeline.py
```

---

## API Endpoints

| Endpoint | Description |
|---|---|
| `GET /grid` | 500 m grid GeoJSON with LST, NDVI, NDBI, NDWI, Gi*, zone, priority, and SHAP summary |
| `GET /hotspots` | Global Moran's I, Getis-Ord Gi* clusters, land-use vs LST, buffer decay analysis |
| `GET /shap` | Global SHAP factor ranking and per-cell local SHAP attributions (`?cell_id=...`) |
| `GET /models` | Spatial block CV metrics (MAE, RMSE, R²) across all 4 ML models & scatter validation |
| `GET /priority` | Ranked mitigation priority cells filterable by zone, ward, and action |
| `GET /zones` | Red/Orange/Yellow/Green heat regulation zones and proposed BBMP/BDA rules |
| `POST /whatif` | ML-backed Project Heat Impact Check (`Approve`, `Approve with conditions`, `Refer for review`) |
| `GET /compliance` | Multi-date change detection flagging vegetation loss & built-up expansion |
| `GET /alerts` | Heat alerts from reference weather data (ERA5-Land / IMD / KSNDMC thresholds) |
| `GET /validation` | Satellite LST validation vs ERA5-Land, MODIS MOD11A2, and station temperatures |
| `GET /export/csv`, `/export/geojson`, `/export/report.pdf` | Data & planning committee PDF exports |

## Running Tests

```powershell
pytest -v
```
