"""
Step 5:
1. Validate Landsat LST against ERA5-Land, MODIS MOD11A2, and IMD/KSNDMC station observations.
2. Compute cell-level Priority Scores and recommended mitigation actions.
3. Classify cells into proposed Red / Orange / Yellow / Green Heat Regulation Zones.
4. Compute multi-date Compliance Monitor change detection (NDVI loss, built-up expansion, heat spikes).
5. Generate reference Heat Alerts by ward and season.
"""

from __future__ import annotations

import json
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error

from config.settings import DATA_DIR, DEFAULT_DATE, REGULATION_ZONES, SEASONS


def _assign_zone(lst_c: float, gi_z: float) -> str:
    if lst_c >= 39.0 or (lst_c >= 38.0 and gi_z >= 1.96):
        return "Red"
    if lst_c >= 37.0 or (lst_c >= 36.5 and gi_z >= 1.645):
        return "Orange"
    if lst_c >= 34.5:
        return "Yellow"
    return "Green"


def _recommend_action(row: pd.Series) -> tuple[str, str]:
    zone = row["regulation_zone"]
    ndvi = float(row["ndvi"])
    built = float(row["built_up_pct"])
    dist_w = float(row["dist_to_water_m"])
    road = float(row["road_density_km_km2"])

    if zone == "Green" or dist_w < 350.0:
        return (
            "Lake & Green Buffer Protection",
            "Maintain 30m statutory lake buffer, restore wetland riparian strips, and link shaded trails.",
        )
    if built >= 70.0 and ndvi < 0.25:
        return (
            "Cool Roof Mandate + Street Tree Canopy",
            "Enforce SRI>=78 high-albedo cool roofs on IT/commercial blocks and add dense native avenue trees.",
        )
    if road >= 12.0 or built >= 60.0:
        return (
            "Permeable Paving & Shaded Setbacks",
            "Convert parking/setbacks to >=30% permeable pavers and plant heat-tolerant shade canopy.",
        )
    if ndvi < 0.32:
        return (
            "Urban Tree Canopy Expansion",
            "Expand neighborhood pocket parks and roadside native tree cover to lift NDVI above 0.35.",
        )
    return (
        "Preventive Canopy & Cool Surface Maintenance",
        "Preserve existing softscape (>=15%) and incentivize reflective terrace coatings on new builds.",
    )


def run_validation_priority_zones() -> dict[str, Any]:
    obs_path = DATA_DIR / "whitefield_observations.csv"
    grid_path = DATA_DIR / "whitefield_500m_grid.geojson"
    if not obs_path.exists() or not grid_path.exists():
        raise FileNotFoundError("Run pipeline steps 01–04 first.")

    df = pd.read_csv(obs_path)
    grid_gdf = gpd.read_file(grid_path)

    # 1. Regulation Zone & Priority Score per row (normalized within each date)
    updated_parts = []
    for obs_date, grp in df.groupby("obs_date"):
        grp = grp.copy()
        grp["regulation_zone"] = [
            _assign_zone(float(lst), float(z))
            for lst, z in zip(grp["lst_celsius"], grp["gi_zscore"])
        ]

        # Priority score components (0–100)
        lst_norm = (grp["lst_celsius"] - grp["lst_celsius"].min()) / max(
            0.5, grp["lst_celsius"].max() - grp["lst_celsius"].min()
        )
        gi_norm = np.clip((grp["gi_zscore"] + 3.0) / 6.0, 0.0, 1.0)
        ndvi_deficit = np.clip((0.55 - grp["ndvi"]) / 0.50, 0.0, 1.0)
        built_norm = np.clip(grp["built_up_pct"] / 100.0, 0.0, 1.0)
        pop_norm = np.clip(grp["population_density"] / 25000.0, 0.0, 1.0)

        priority = 100.0 * (
            0.34 * lst_norm
            + 0.22 * gi_norm
            + 0.18 * ndvi_deficit
            + 0.14 * built_norm
            + 0.12 * pop_norm
        )
        grp["priority_score"] = np.round(np.clip(priority, 0.0, 100.0), 1)

        actions = [_recommend_action(r) for _, r in grp.iterrows()]
        grp["recommended_action"] = [a[0] for a in actions]
        grp["mitigation_detail"] = [a[1] for a in actions]
        updated_parts.append(grp)

    df = pd.concat(updated_parts, ignore_index=True)
    df.to_csv(obs_path, index=False)

    # Save enriched GeoJSON for default latest date
    latest_df = df[df["obs_date"] == DEFAULT_DATE].copy()
    latest_geo = grid_gdf[["cell_id", "geometry"]].merge(latest_df, on="cell_id", how="left")
    latest_geo.to_file(DATA_DIR / "whitefield_cells_latest.geojson", driver="GeoJSON")

    # 2. Validation Summary (Landsat LST vs MODIS, ERA5-Land, IMD/KSNDMC)
    def _pair_metrics(ref_col: str, label: str, sensor_note: str) -> dict[str, Any]:
        y_true = df[ref_col].to_numpy(dtype=float)
        y_sat = df["lst_celsius"].to_numpy(dtype=float)
        bias = float(np.mean(y_sat - y_true))
        corr = float(np.corrcoef(y_sat, y_true)[0, 1])
        return {
            "reference": label,
            "column": ref_col,
            "mae_c": round(float(mean_absolute_error(y_true, y_sat)), 2),
            "rmse_c": round(float(root_mean_squared_error(y_true, y_sat)), 2),
            "r2": round(float(r2_score(y_true, y_sat)), 4),
            "pearson_r": round(corr, 4),
            "mean_bias_sat_minus_ref_c": round(bias, 2),
            "note": sensor_note,
        }

    validation_metrics = [
        _pair_metrics(
            "modis_lst_c",
            "MODIS MOD11A2 (1 km LST)",
            "1 km spatial smoothing dampens localized 30m urban rooftop peaks by ~0.6°C.",
        ),
        _pair_metrics(
            "era5_skin_temp_c",
            "Copernicus ERA5-Land (Skin Temp)",
            "9 km reanalysis grid smooths intra-urban impervious contrast across East Bengaluru.",
        ),
        _pair_metrics(
            "imd_station_air_c",
            "IMD / KSNDMC (2m Air Temp)",
            "Daytime surface skin LST is physically 2–6°C warmer than 2m sheltered air temperature.",
        ),
    ]

    seasonal_validation = []
    for sc in SEASONS:
        sub = df[df["obs_date"] == sc["date"]]
        seasonal_validation.append(
            {
                "obs_date": sc["date"],
                "season_label": sc["label"],
                "landsat_mean_c": round(float(sub["lst_celsius"].mean()), 2),
                "modis_mean_c": round(float(sub["modis_lst_c"].mean()), 2),
                "era5_mean_c": round(float(sub["era5_skin_temp_c"].mean()), 2),
                "imd_air_mean_c": round(float(sub["imd_station_air_c"].mean()), 2),
            }
        )

    # Sample scatter points from latest date + winter for dynamic spread
    sample_df = df[df["obs_date"].isin([SEASONS[1]["date"], DEFAULT_DATE])].sample(
        n=min(180, len(df)), random_state=42
    )
    validation_scatter = [
        {
            "cell_id": r["cell_id"],
            "obs_date": r["obs_date"],
            "landsat_lst_c": round(float(r["lst_celsius"]), 2),
            "modis_lst_c": round(float(r["modis_lst_c"]), 2),
            "era5_skin_temp_c": round(float(r["era5_skin_temp_c"]), 2),
            "imd_station_air_c": round(float(r["imd_station_air_c"]), 2),
        }
        for _, r in sample_df.iterrows()
    ]

    validation_summary = {
        "sample_size": int(len(df)),
        "comparisons": validation_metrics,
        "seasonal_series": seasonal_validation,
        "scatter": validation_scatter,
    }
    with (DATA_DIR / "validation_summary.json").open("w", encoding="utf-8") as f:
        json.dump(validation_summary, f, indent=2)

    # 3. Compliance Monitor Change Detection (across key date pairs)
    date_pairs = [
        ("2023-04-12", "2025-04-10"),
        ("2024-04-14", "2025-04-10"),
        ("2023-04-12", "2024-04-14"),
    ]
    compliance_rows = []
    for d_from, d_to in date_pairs:
        df_a = df[df["obs_date"] == d_from].set_index("cell_id")
        df_b = df[df["obs_date"] == d_to].set_index("cell_id")
        common_ids = df_a.index.intersection(df_b.index)

        for cid in common_ids:
            ra, rb = df_a.loc[cid], df_b.loc[cid]
            d_ndvi = round(float(rb["ndvi"] - ra["ndvi"]), 3)
            d_ndbi = round(float(rb["ndbi"] - ra["ndbi"]), 3)
            d_built = round(float(rb["built_up_pct"] - ra["built_up_pct"]), 1)
            d_lst = round(float(rb["lst_celsius"] - ra["lst_celsius"]), 2)

            if d_ndvi <= -0.045 and d_built >= 5.5:
                flag = "Vegetation Loss & Construction Expansion"
                severity = "High"
                check = "Inspect BBMP tree-clearance permissions & verify site softscape setback compliance."
            elif d_built >= 6.0 or d_ndbi >= 0.04:
                flag = "Unapproved Construction Risk"
                severity = "Medium"
                check = "Cross-check new impervious footprint against sanctioned BBMP/BDA building plan."
            elif d_lst >= 2.2:
                flag = "Localized Heat Spike"
                severity = "Medium"
                check = "Evaluate roof albedo / parking paving changes and trigger Orange/Red mitigation review."
            elif d_ndvi >= 0.035 and d_lst <= 0.5:
                flag = "Canopy / Cooling Gain"
                severity = "Positive"
                check = "Verified vegetative cooling improvement; document as compliant greening intervention."
            else:
                flag = "Stable / Compliant"
                severity = "Normal"
                check = "No anomalous surface degradation detected."

            compliance_rows.append(
                {
                    "cell_id": cid,
                    "ward_name": rb["ward_name"],
                    "locality_name": rb["locality_name"],
                    "regulation_zone": rb["regulation_zone"],
                    "from_date": d_from,
                    "to_date": d_to,
                    "delta_ndvi": d_ndvi,
                    "delta_ndbi": d_ndbi,
                    "delta_built_pct": d_built,
                    "delta_lst_c": d_lst,
                    "flag_type": flag,
                    "severity": severity,
                    "recommended_check": check,
                }
            )

    comp_df = pd.DataFrame(compliance_rows)
    comp_df.to_csv(DATA_DIR / "compliance_events.csv", index=False)

    # 4. Heat Alerts derived from reference weather & LST per ward
    ward_stats = (
        latest_df.groupby("ward_name")
        .agg(
            peak_lst_c=("lst_celsius", "max"),
            mean_lst_c=("lst_celsius", "mean"),
            peak_era5_c=("era5_skin_temp_c", "max"),
            peak_imd_air_c=("imd_station_air_c", "max"),
            red_cells=("regulation_zone", lambda s: int((s == "Red").sum())),
        )
        .reset_index()
    )

    alerts = []
    # IMD Bengaluru summer heat advisory benchmark (~36.5°C+ air / 39°C+ ERA5 skin)
    for _, w in ward_stats.sort_values("peak_lst_c", ascending=False).iterrows():
        era5_pk = round(float(w["peak_era5_c"]), 1)
        imd_pk = round(float(w["peak_imd_air_c"]), 1)
        lst_pk = round(float(w["peak_lst_c"]), 1)
        red_cnt = int(w["red_cells"])

        if red_cnt >= 6 or lst_pk >= 41.0:
            sev = "Severe Heat Warning"
            advisory = (
                "Issue afternoon outdoor work advisory (12:00–15:30), deploy mobile drinking-water kiosks, "
                "and prioritize cool-roof retrofits on high-exposure corridors."
            )
        elif red_cnt >= 2 or lst_pk >= 39.2:
            sev = "Heatwave Advisory"
            advisory = (
                "Monitor vulnerable transit junctions and schools; activate BBMP ward cooling shelters "
                "and misting along high-density corridors."
            )
        elif lst_pk >= 37.5:
            sev = "Heat Watch"
            advisory = "Elevated urban surface stress; inspect tree shade gaps and park water availability."
        else:
            sev = "Normal / Moderate"
            advisory = "Within seasonal baseline; maintain lake buffer and urban park irrigation."

        alerts.append(
            {
                "alert_date": DEFAULT_DATE,
                "ward_name": w["ward_name"],
                "severity": sev,
                "peak_lst_c": lst_pk,
                "mean_lst_c": round(float(w["mean_lst_c"]), 1),
                "peak_era5_c": era5_pk,
                "peak_imd_air_c": imd_pk,
                "imd_threshold_c": 37.0,
                "red_zone_cells": red_cnt,
                "advisory": advisory,
            }
        )

    alert_timeline = [
        {
            "date": sc["date"],
            "season_label": sc["label"],
            "max_lst_c": round(float(df[df["obs_date"] == sc["date"]]["lst_celsius"].max()), 1),
            "mean_era5_c": round(float(df[df["obs_date"] == sc["date"]]["era5_skin_temp_c"].mean()), 1),
            "mean_imd_air_c": round(float(df[df["obs_date"] == sc["date"]]["imd_station_air_c"].mean()), 1),
        }
        for sc in SEASONS
    ]

    heat_alerts_payload = {
        "latest_date": DEFAULT_DATE,
        "imd_reference_threshold_c": 37.0,
        "ward_alerts": alerts,
        "seasonal_timeline": alert_timeline,
    }
    with (DATA_DIR / "heat_alerts.json").open("w", encoding="utf-8") as f:
        json.dump(heat_alerts_payload, f, indent=2)

    zone_counts = latest_df["regulation_zone"].value_counts().to_dict()
    print(f"Validation, priority, zones & compliance complete. Latest zone counts: {zone_counts}")
    return {
        "zone_counts": zone_counts,
        "validation": validation_metrics,
        "alerts_count": len(alerts),
    }


if __name__ == "__main__":
    run_validation_priority_zones()
