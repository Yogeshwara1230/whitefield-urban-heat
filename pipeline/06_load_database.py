"""
Step 6: Load all Whitefield geospatial and analytical artifacts into the database.
Supports PostgreSQL + PostGIS (when DATABASE_URL starts with postgresql) AND
creates a zero-configuration local SQLite database at `data/whitefield_heat.db`
so the FastAPI service runs out-of-the-box on any laptop.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import geopandas as gpd
import pandas as pd
from sqlalchemy import create_engine, text

from config.settings import (
    DATABASE_URL,
    DATA_DIR,
    DEFAULT_SQLITE_PATH,
    MODELS_DIR,
    REGULATION_ZONES,
)


def _load_sqlite(
    grid_gdf: gpd.GeoDataFrame,
    obs_df: pd.DataFrame,
    model_comp: dict,
    shap_df: pd.DataFrame,
    comp_df: pd.DataFrame,
    alerts_data: dict,
) -> Path:
    db_path = DEFAULT_SQLITE_PATH
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE grid_cells (
            cell_id TEXT PRIMARY KEY,
            row_idx INTEGER NOT NULL,
            col_idx INTEGER NOT NULL,
            ward_name TEXT NOT NULL,
            locality_name TEXT NOT NULL,
            center_lat REAL NOT NULL,
            center_lon REAL NOT NULL,
            elevation_m REAL NOT NULL,
            dist_to_water_m REAL NOT NULL,
            road_density_km_km2 REAL NOT NULL,
            population_density REAL NOT NULL,
            nighttime_lights REAL NOT NULL,
            osm_source TEXT NOT NULL,
            geometry_geojson TEXT NOT NULL
        );

        CREATE TABLE regulation_zones (
            zone_name TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            color_hex TEXT NOT NULL,
            lst_threshold TEXT NOT NULL,
            is_proposal INTEGER NOT NULL,
            summary TEXT NOT NULL,
            rules_json TEXT NOT NULL,
            far_guidance TEXT NOT NULL
        );

        CREATE TABLE cell_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cell_id TEXT NOT NULL,
            obs_date TEXT NOT NULL,
            season_label TEXT NOT NULL,
            season TEXT NOT NULL,
            satellite TEXT NOT NULL,
            scene_id TEXT NOT NULL,
            ambient_c REAL NOT NULL,
            st_b10_raw INTEGER,
            lst_kelvin REAL NOT NULL,
            lst_celsius REAL NOT NULL,
            ndvi REAL NOT NULL,
            ndbi REAL NOT NULL,
            ndwi REAL NOT NULL,
            vegetation_pct REAL NOT NULL,
            built_up_pct REAL NOT NULL,
            land_cover_class TEXT NOT NULL,
            gi_zscore REAL,
            gi_pvalue REAL,
            hotspot_category TEXT,
            priority_score REAL,
            recommended_action TEXT,
            mitigation_detail TEXT,
            regulation_zone TEXT,
            modis_lst_c REAL,
            era5_skin_temp_c REAL,
            imd_station_air_c REAL,
            data_provenance TEXT NOT NULL,
            UNIQUE (cell_id, obs_date)
        );

        CREATE INDEX idx_obs_date ON cell_observations (obs_date);
        CREATE INDEX idx_obs_zone ON cell_observations (regulation_zone);
        CREATE INDEX idx_obs_priority ON cell_observations (priority_score DESC);

        CREATE TABLE model_metrics (
            model_name TEXT PRIMARY KEY,
            mae REAL NOT NULL,
            rmse REAL NOT NULL,
            r2 REAL NOT NULL,
            cv_folds INTEGER NOT NULL,
            is_best INTEGER NOT NULL
        );

        CREATE TABLE shap_cell_attributions (
            cell_id TEXT NOT NULL,
            obs_date TEXT NOT NULL,
            feature_name TEXT NOT NULL,
            feature_label TEXT NOT NULL,
            feature_value REAL NOT NULL,
            shap_value REAL NOT NULL,
            PRIMARY KEY (cell_id, obs_date, feature_name)
        );

        CREATE TABLE compliance_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cell_id TEXT NOT NULL,
            ward_name TEXT NOT NULL,
            locality_name TEXT NOT NULL,
            regulation_zone TEXT NOT NULL,
            from_date TEXT NOT NULL,
            to_date TEXT NOT NULL,
            delta_ndvi REAL NOT NULL,
            delta_ndbi REAL NOT NULL,
            delta_built_pct REAL NOT NULL,
            delta_lst_c REAL NOT NULL,
            flag_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            recommended_check TEXT NOT NULL
        );

        CREATE TABLE heat_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_date TEXT NOT NULL,
            ward_name TEXT NOT NULL,
            severity TEXT NOT NULL,
            peak_lst_c REAL NOT NULL,
            mean_lst_c REAL NOT NULL,
            peak_era5_c REAL NOT NULL,
            peak_imd_air_c REAL NOT NULL,
            imd_threshold_c REAL NOT NULL,
            red_zone_cells INTEGER NOT NULL,
            advisory TEXT NOT NULL
        );

        CREATE TABLE project_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            role_used TEXT NOT NULL,
            cell_id TEXT NOT NULL,
            project_type TEXT NOT NULL,
            proposed_green_pct REAL NOT NULL,
            proposed_built_pct REAL NOT NULL,
            cool_roof INTEGER NOT NULL,
            permeable_paving_pct REAL NOT NULL,
            baseline_lst_c REAL NOT NULL,
            predicted_lst_c REAL NOT NULL,
            delta_lst_c REAL NOT NULL,
            decision TEXT NOT NULL,
            conditions_json TEXT NOT NULL
        );
        """
    )

    grid_rows = []
    for _, row in grid_gdf.iterrows():
        geom_json = json.dumps(row.geometry.__geo_interface__)
        grid_rows.append(
            (
                row["cell_id"],
                int(row["row_idx"]),
                int(row["col_idx"]),
                row["ward_name"],
                row["locality_name"],
                float(row["center_lat"]),
                float(row["center_lon"]),
                float(row["elevation_m"]),
                float(row["dist_to_water_m"]),
                float(row["road_density_km_km2"]),
                float(row["population_density"]),
                float(row["nighttime_lights"]),
                str(row.get("osm_source", "whitefield_landmark_calibrated")),
                geom_json,
            )
        )
    cur.executemany(
        "INSERT INTO grid_cells VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        grid_rows,
    )

    zone_rows = [
        (
            z["zone"],
            z["title"],
            z["color"],
            z["lst_threshold"],
            1 if z["is_proposal"] else 0,
            z["summary"],
            json.dumps(z["rules"]),
            z["far_guidance"],
        )
        for z in REGULATION_ZONES.values()
    ]
    cur.executemany(
        "INSERT INTO regulation_zones VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        zone_rows,
    )

    obs_cols = [
        "cell_id", "obs_date", "season_label", "season", "satellite", "scene_id",
        "ambient_c", "st_b10_raw", "lst_kelvin", "lst_celsius", "ndvi", "ndbi", "ndwi",
        "vegetation_pct", "built_up_pct", "land_cover_class", "gi_zscore", "gi_pvalue",
        "hotspot_category", "priority_score", "recommended_action", "mitigation_detail",
        "regulation_zone", "modis_lst_c", "era5_skin_temp_c", "imd_station_air_c",
        "data_provenance",
    ]
    obs_df[obs_cols].to_sql("cell_observations", conn, if_exists="append", index=False)

    model_rows = [
        (m["model_name"], m["mae"], m["rmse"], m["r2"], m["cv_folds"], 1 if m["is_best"] else 0)
        for m in model_comp["models"]
    ]
    cur.executemany("INSERT INTO model_metrics VALUES (?, ?, ?, ?, ?, ?)", model_rows)

    shap_df.to_sql("shap_cell_attributions", conn, if_exists="append", index=False)
    comp_df.to_sql("compliance_events", conn, if_exists="append", index=False)

    alert_rows = [
        (
            a["alert_date"], a["ward_name"], a["severity"], a["peak_lst_c"],
            a["mean_lst_c"], a["peak_era5_c"], a["peak_imd_air_c"],
            a["imd_threshold_c"], a["red_zone_cells"], a["advisory"],
        )
        for a in alerts_data["ward_alerts"]
    ]
    cur.executemany(
        """INSERT INTO heat_alerts
        (alert_date, ward_name, severity, peak_lst_c, mean_lst_c, peak_era5_c,
         peak_imd_air_c, imd_threshold_c, red_zone_cells, advisory)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        alert_rows,
    )

    conn.commit()
    conn.close()
    print(f"Loaded spatial & ML tables into SQLite database -> {db_path}")
    return db_path


def _load_postgis(
    grid_gdf: gpd.GeoDataFrame,
    obs_df: pd.DataFrame,
    model_comp: dict,
    shap_df: pd.DataFrame,
    comp_df: pd.DataFrame,
    alerts_data: dict,
) -> None:
    engine = create_engine(DATABASE_URL)
    with engine.begin() as conn:
        for tbl in [
            "project_checks", "compliance_events", "heat_alerts",
            "validation_records", "shap_cell_attributions",
            "cell_observations", "model_metrics", "regulation_zones", "grid_cells",
        ]:
            conn.execute(text(f"DELETE FROM {tbl}"))

        for _, row in grid_gdf.iterrows():
            wkt = row.geometry.wkt
            conn.execute(
                text(
                    """INSERT INTO grid_cells
                    (cell_id, row_idx, col_idx, ward_name, locality_name, center_lat, center_lon,
                     elevation_m, dist_to_water_m, road_density_km_km2, population_density,
                     nighttime_lights, geom, geom_utm)
                    VALUES
                    (:cell_id, :row_idx, :col_idx, :ward_name, :locality_name, :center_lat, :center_lon,
                     :elevation_m, :dist_to_water_m, :road_density, :pop, :viirs,
                     ST_GeomFromText(:wkt, 4326), ST_Transform(ST_GeomFromText(:wkt, 4326), 32643))"""
                ),
                {
                    "cell_id": row["cell_id"],
                    "row_idx": int(row["row_idx"]),
                    "col_idx": int(row["col_idx"]),
                    "ward_name": row["ward_name"],
                    "locality_name": row["locality_name"],
                    "center_lat": float(row["center_lat"]),
                    "center_lon": float(row["center_lon"]),
                    "elevation_m": float(row["elevation_m"]),
                    "dist_to_water_m": float(row["dist_to_water_m"]),
                    "road_density": float(row["road_density_km_km2"]),
                    "pop": float(row["population_density"]),
                    "viirs": float(row["nighttime_lights"]),
                    "wkt": wkt,
                },
            )

        for z in REGULATION_ZONES.values():
            conn.execute(
                text(
                    """INSERT INTO regulation_zones
                    (zone_name, title, color_hex, lst_threshold, is_proposal, rules_json, far_guidance)
                    VALUES (:zone, :title, :color, :thresh, :prop, CAST(:rules AS jsonb), :far)"""
                ),
                {
                    "zone": z["zone"],
                    "title": z["title"],
                    "color": z["color"],
                    "thresh": z["lst_threshold"],
                    "prop": z["is_proposal"],
                    "rules": json.dumps(z["rules"]),
                    "far": z["far_guidance"],
                },
            )

    obs_cols = [
        "cell_id", "obs_date", "season_label", "satellite", "scene_id",
        "st_b10_raw", "lst_kelvin", "lst_celsius", "ndvi", "ndbi", "ndwi",
        "vegetation_pct", "built_up_pct", "land_cover_class", "gi_zscore", "gi_pvalue",
        "hotspot_category", "priority_score", "recommended_action",
        "regulation_zone", "data_provenance",
    ]
    obs_df[obs_cols].to_sql("cell_observations", engine, if_exists="append", index=False)

    val_df = obs_df[["obs_date", "cell_id", "lst_celsius", "modis_lst_c", "era5_skin_temp_c", "imd_station_air_c"]].rename(
        columns={"lst_celsius": "landsat_lst_c"}
    )
    val_df.to_sql("validation_records", engine, if_exists="append", index=False)
    shap_df[["cell_id", "obs_date", "feature_name", "feature_value", "shap_value"]].to_sql(
        "shap_cell_attributions", engine, if_exists="append", index=False
    )
    comp_df[
        ["cell_id", "from_date", "to_date", "delta_ndvi", "delta_ndbi", "delta_lst_c", "flag_type", "severity", "recommended_check"]
    ].to_sql("compliance_events", engine, if_exists="append", index=False)
    print(f"Loaded records into PostGIS database ({DATABASE_URL.split('@')[-1]}).")


def load_database() -> None:
    grid_gdf = gpd.read_file(DATA_DIR / "whitefield_500m_grid.geojson")
    obs_df = pd.read_csv(DATA_DIR / "whitefield_observations.csv")
    shap_df = pd.read_csv(DATA_DIR / "shap_cell_attributions.csv")
    comp_df = pd.read_csv(DATA_DIR / "compliance_events.csv")

    with (MODELS_DIR / "model_comparison.json").open("r", encoding="utf-8") as f:
        model_comp = json.load(f)
    with (DATA_DIR / "heat_alerts.json").open("r", encoding="utf-8") as f:
        alerts_data = json.load(f)

    # Always maintain local SQLite store for seamless laptop fallback
    _load_sqlite(grid_gdf, obs_df, model_comp, shap_df, comp_df, alerts_data)

    if DATABASE_URL.startswith("postgresql"):
        _load_postgis(grid_gdf, obs_df, model_comp, shap_df, comp_df, alerts_data)


if __name__ == "__main__":
    load_database()
