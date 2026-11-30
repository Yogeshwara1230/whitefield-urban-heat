"""
Step 3: Spatial Hotspot Analysis (Getis-Ord Gi* & Global Moran's I),
Land-Use vs LST comparison, and Water/Green Buffer Decay analysis using PySAL (libpysal + esda).
"""

from __future__ import annotations

import json
from typing import Any

import geopandas as gpd
import libpysal
import numpy as np
import pandas as pd
from esda import G_Local, Moran
from scipy import stats

from config.settings import DATA_DIR, DEFAULT_DATE


def _classify_hotspot(z: float, p_two_sided: float) -> str:
    if p_two_sided <= 0.01 and z >= 2.576:
        return "Hot Spot (99%)"
    if p_two_sided <= 0.05 and z >= 1.96:
        return "Hot Spot (95%)"
    if p_two_sided <= 0.10 and z >= 1.645:
        return "Hot Spot (90%)"
    if p_two_sided <= 0.01 and z <= -2.576:
        return "Cool Spot (99%)"
    if p_two_sided <= 0.05 and z <= -1.96:
        return "Cool Spot (95%)"
    if p_two_sided <= 0.10 and z <= -1.645:
        return "Cool Spot (90%)"
    return "Not Significant"


def run_spatial_hotspots() -> dict[str, Any]:
    grid_path = DATA_DIR / "whitefield_500m_grid.geojson"
    obs_path = DATA_DIR / "whitefield_observations.csv"
    if not grid_path.exists() or not obs_path.exists():
        raise FileNotFoundError("Run pipeline steps 01 and 02 before step 03.")

    grid_gdf = gpd.read_file(grid_path).sort_values("cell_id").reset_index(drop=True)
    obs_df = pd.read_csv(obs_path)

    # Build Queen contiguity spatial weights on the 500m grid
    w_queen = libpysal.weights.Queen.from_dataframe(grid_gdf, ids=grid_gdf["cell_id"].tolist(), silence_warnings=True)
    w_queen.transform = "B"

    # Also row-standardized weights for Global Moran's I
    w_moran = libpysal.weights.Queen.from_dataframe(grid_gdf, ids=grid_gdf["cell_id"].tolist(), silence_warnings=True)
    w_moran.transform = "R"

    season_stats: dict[str, Any] = {}
    enriched_parts = []

    for obs_date, grp in obs_df.groupby("obs_date"):
        merged = grid_gdf[["cell_id"]].merge(grp, on="cell_id", how="left").sort_values("cell_id")
        y = merged["lst_celsius"].to_numpy(dtype=float)

        # Getis-Ord Gi* (local spatial clustering)
        gi = G_Local(
            y,
            w_queen,
            transform="B",
            permutations=499,
            star=True,
            n_jobs=1,
            seed=42,
            alternative="two-sided",
        )
        z_scores = gi.Zs
        p_two_sided = 2.0 * stats.norm.sf(np.abs(z_scores))

        # Global Moran's I
        moran = Moran(y, w_moran, permutations=499)

        merged["gi_zscore"] = np.round(z_scores, 3)
        merged["gi_pvalue"] = np.round(p_two_sided, 4)
        merged["hotspot_category"] = [
            _classify_hotspot(float(z), float(p)) for z, p in zip(z_scores, p_two_sided)
        ]

        counts = merged["hotspot_category"].value_counts().to_dict()

        # Land-Use vs LST summary
        lulc_df = (
            merged.groupby("land_cover_class")["lst_celsius"]
            .agg(["count", "mean", "median", "min", "max", "std"])
            .reset_index()
            .sort_values("mean", ascending=False)
        )
        lulc_summary = [
            {
                "land_cover_class": r["land_cover_class"],
                "cell_count": int(r["count"]),
                "mean_lst_c": round(float(r["mean"]), 2),
                "median_lst_c": round(float(r["median"]), 2),
                "min_lst_c": round(float(r["min"]), 2),
                "max_lst_c": round(float(r["max"]), 2),
                "std_lst_c": round(float(0.0 if pd.isna(r["std"]) else r["std"]), 2),
            }
            for _, r in lulc_df.iterrows()
        ]

        # Buffer distance-to-water cooling decay curve
        bins = [-1, 250, 500, 1000, 1500, 10000]
        labels = ["0–250 m", "250–500 m", "500–1000 m", "1000–1500 m", "> 1500 m"]
        merged["water_buffer_bin"] = pd.cut(merged["dist_to_water_m"], bins=bins, labels=labels)
        buf_df = (
            merged.groupby("water_buffer_bin", observed=False)["lst_celsius"]
            .agg(["count", "mean"])
            .reset_index()
        )
        buffer_summary = [
            {
                "distance_band": str(r["water_buffer_bin"]),
                "cell_count": int(r["count"]),
                "mean_lst_c": round(float(r["mean"]), 2) if pd.notna(r["mean"]) else None,
            }
            for _, r in buf_df.iterrows()
        ]

        season_stats[str(obs_date)] = {
            "obs_date": str(obs_date),
            "season_label": str(merged["season_label"].iloc[0]),
            "morans_i": round(float(moran.I), 4),
            "morans_p_sim": round(float(moran.p_sim), 4),
            "morans_z_sim": round(float(moran.z_sim), 2),
            "cluster_counts": counts,
            "mean_lst_c": round(float(merged["lst_celsius"].mean()), 2),
            "max_lst_c": round(float(merged["lst_celsius"].max()), 2),
            "min_lst_c": round(float(merged["lst_celsius"].min()), 2),
            "land_use_vs_lst": lulc_summary,
            "water_buffer_decay": buffer_summary,
        }

        enriched_parts.append(merged.drop(columns=["water_buffer_bin"]))

    enriched_df = pd.concat(enriched_parts, ignore_index=True)
    enriched_df.to_csv(obs_path, index=False)

    out_summary = {
        "default_date": DEFAULT_DATE,
        "by_date": season_stats,
    }
    summary_path = DATA_DIR / "hotspot_summary.json"
    with summary_path.open("w", encoding="utf-8") as f:
        json.dump(out_summary, f, indent=2)

    default_stats = season_stats[DEFAULT_DATE]
    print(
        f"Hotspot analysis complete ({DEFAULT_DATE}): Moran's I = {default_stats['morans_i']} "
        f"(p={default_stats['morans_p_sim']}), clusters = {default_stats['cluster_counts']}"
    )
    return out_summary


if __name__ == "__main__":
    run_spatial_hotspots()
