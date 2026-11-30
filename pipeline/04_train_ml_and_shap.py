"""
Step 4: Train and compare four ML regression models using 5-fold Spatial Block Cross-Validation,
select the best model, and compute global + per-cell SHAP explainability attributions.

Models compared:
1. Linear Regression
2. Decision Tree Regressor
3. Random Forest Regressor
4. XGBoost Regressor
"""

from __future__ import annotations

import json
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import GroupKFold
from sklearn.tree import DecisionTreeRegressor
from xgboost import XGBRegressor

from config.settings import DATA_DIR, DEFAULT_DATE, MODELS_DIR

FEATURE_COLS = [
    "ndvi",
    "ndbi",
    "ndwi",
    "built_up_pct",
    "vegetation_pct",
    "road_density_km_km2",
    "dist_to_water_m",
    "elevation_m",
    "population_density",
    "nighttime_lights",
    "ambient_c",
]

FEATURE_META = {
    "ndvi": {"label": "Vegetation Index (NDVI)", "unit": "index (-1 to +1)"},
    "ndbi": {"label": "Built-Up Index (NDBI)", "unit": "index (-1 to +1)"},
    "ndwi": {"label": "Water / Moisture Index (NDWI)", "unit": "index (-1 to +1)"},
    "built_up_pct": {"label": "Built-Up Impervious Surface (%)", "unit": "%"},
    "vegetation_pct": {"label": "Vegetation Canopy Cover (%)", "unit": "%"},
    "road_density_km_km2": {"label": "Road Density", "unit": "km / km²"},
    "dist_to_water_m": {"label": "Distance to Nearest Lake", "unit": "meters"},
    "elevation_m": {"label": "Elevation (SRTM)", "unit": "meters"},
    "population_density": {"label": "Population Density (WorldPop)", "unit": "people / km²"},
    "nighttime_lights": {"label": "Nighttime Lights (VIIRS)", "unit": "nW/cm²/sr"},
    "ambient_c": {"label": "Seasonal Background Air Temp", "unit": "°C"},
}


def _assign_spatial_blocks(df: pd.DataFrame, n_blocks: int = 5) -> np.ndarray:
    """Partition Whitefield into 5 contiguous spatial blocks (east-west & north-south strips)
    so adjacent 500m cells stay together within a block during cross-validation."""
    lat_q = pd.qcut(df["center_lat"], q=2, labels=False)
    lon_q = pd.qcut(df["center_lon"], q=3, labels=False)
    raw_block = lat_q * 3 + lon_q  # 6 geographic tiles -> merge 2 smallest to get 5 blocks
    return np.where(raw_block >= 4, 4, raw_block)


def train_and_explain() -> dict[str, Any]:
    obs_path = DATA_DIR / "whitefield_observations.csv"
    if not obs_path.exists():
        raise FileNotFoundError("Missing observations CSV; run pipeline steps 01–03 first.")

    df = pd.read_csv(obs_path)

    # Spatial blocks assigned by cell coordinate (constant across seasons for strict spatial separation)
    blocks = _assign_spatial_blocks(df)
    X = df[FEATURE_COLS].copy()
    y = df["lst_celsius"].to_numpy(dtype=float)

    candidates = {
        "Linear Regression": lambda: LinearRegression(),
        "Decision Tree": lambda: DecisionTreeRegressor(max_depth=6, min_samples_leaf=5, random_state=42),
        "Random Forest": lambda: RandomForestRegressor(
            n_estimators=180, max_depth=10, min_samples_leaf=3, random_state=42, n_jobs=-1
        ),
        "XGBoost": lambda: XGBRegressor(
            n_estimators=220,
            max_depth=5,
            learning_rate=0.06,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=42,
            n_jobs=1,
        ),
    }

    gkf = GroupKFold(n_splits=5)
    model_results: list[dict[str, Any]] = []
    oof_predictions: dict[str, np.ndarray] = {}

    for name, builder in candidates.items():
        oof_pred = np.zeros(len(df), dtype=float)
        fold_metrics = []

        for fold_idx, (train_idx, test_idx) in enumerate(gkf.split(X, y, groups=blocks), start=1):
            est = builder()
            est.fit(X.iloc[train_idx], y[train_idx])
            preds = est.predict(X.iloc[test_idx])
            oof_pred[test_idx] = preds

            fold_metrics.append(
                {
                    "fold": fold_idx,
                    "mae": round(float(mean_absolute_error(y[test_idx], preds)), 3),
                    "rmse": round(float(root_mean_squared_error(y[test_idx], preds)), 3),
                    "r2": round(float(r2_score(y[test_idx], preds)), 4),
                }
            )

        mae = float(mean_absolute_error(y, oof_pred))
        rmse = float(root_mean_squared_error(y, oof_pred))
        r2 = float(r2_score(y, oof_pred))

        oof_predictions[name] = oof_pred
        model_results.append(
            {
                "model_name": name,
                "mae": round(mae, 3),
                "rmse": round(rmse, 3),
                "r2": round(r2, 4),
                "cv_folds": 5,
                "cv_method": "5-Fold Spatial Block CV",
                "fold_metrics": fold_metrics,
                "is_best": False,
            }
        )

    # Select best model by lowest Spatial CV RMSE
    best_entry = min(model_results, key=lambda m: m["rmse"])
    best_entry["is_best"] = True
    best_name = best_entry["model_name"]

    best_model = candidates[best_name]()
    best_model.fit(X, y)

    artifact = {
        "model_name": best_name,
        "feature_cols": FEATURE_COLS,
        "model": best_model,
        "metrics": best_entry,
    }
    joblib.dump(artifact, MODELS_DIR / "best_lst_model.joblib")

    # Actual vs Predicted scatter samples on latest summer date
    latest_mask = (df["obs_date"] == DEFAULT_DATE).to_numpy()
    best_oof = oof_predictions[best_name][latest_mask]
    actual_latest = y[latest_mask]
    cell_ids_latest = df.loc[latest_mask, "cell_id"].tolist()

    scatter_points = [
        {
            "cell_id": cid,
            "actual_lst_c": round(float(act), 2),
            "predicted_lst_c": round(float(pred), 2),
            "residual_c": round(float(act - pred), 2),
        }
        for cid, act, pred in zip(cell_ids_latest, actual_latest, best_oof)
    ]

    model_comparison = {
        "best_model": best_name,
        "cv_strategy": "5-Fold Spatial Block Cross-Validation (grouped by contiguous geographic blocks)",
        "target": "lst_celsius",
        "sample_count": int(len(df)),
        "models": sorted(model_results, key=lambda m: m["rmse"]),
        "latest_scatter": scatter_points,
    }
    with (MODELS_DIR / "model_comparison.json").open("w", encoding="utf-8") as f:
        json.dump(model_comparison, f, indent=2)

    # SHAP Explainability on latest summer cells (excluding ambient_c from spatial driver ranking,
    # while still reporting full local attribution across all model features)
    latest_df = df[df["obs_date"] == DEFAULT_DATE].reset_index(drop=True)
    X_latest = latest_df[FEATURE_COLS]

    if best_name in ("XGBoost", "Random Forest", "Decision Tree"):
        explainer = shap.TreeExplainer(best_model)
        shap_vals = explainer.shap_values(X_latest)
        base_value = float(np.ravel(explainer.expected_value)[0])
    else:
        explainer = shap.LinearExplainer(best_model, X)
        shap_vals = explainer.shap_values(X_latest)
        base_value = float(np.ravel(explainer.expected_value)[0])

    # Global driver ranking (spatial drivers + ambient baseline clearly separated or ranked)
    global_drivers = []
    for col_idx, feat in enumerate(FEATURE_COLS):
        vals = shap_vals[:, col_idx]
        feat_vals = X_latest[feat].to_numpy(dtype=float)
        mean_abs = float(np.mean(np.abs(vals)))
        corr = float(np.corrcoef(feat_vals, latest_df["lst_celsius"])[0, 1]) if np.std(feat_vals) > 1e-9 else 0.0
        shap_cov = float(np.cov(feat_vals, vals)[0, 1]) if np.std(feat_vals) > 1e-9 else 0.0
        if feat == "ambient_c":
            direction = "Seasonal Baseline"
        elif feat == "dist_to_water_m":
            direction = "Warming (+LST away from water)" if shap_cov >= 0 else "Cooling (-LST)"
        else:
            direction = "Warming (+LST)" if shap_cov >= 0 else "Cooling (-LST)"

        global_drivers.append(
            {
                "feature": feat,
                "label": FEATURE_META[feat]["label"],
                "unit": FEATURE_META[feat]["unit"],
                "mean_abs_shap_c": round(mean_abs, 4),
                "max_abs_shap_c": round(float(np.max(np.abs(vals))), 4),
                "correlation_with_lst": round(corr, 3),
                "direction": direction,
                "is_spatial_driver": feat != "ambient_c",
            }
        )

    global_drivers.sort(key=lambda d: d["mean_abs_shap_c"], reverse=True)

    shap_summary = {
        "model_name": best_name,
        "obs_date": DEFAULT_DATE,
        "expected_base_lst_c": round(base_value, 2),
        "global_ranking": global_drivers,
    }
    with (DATA_DIR / "shap_summary.json").open("w", encoding="utf-8") as f:
        json.dump(shap_summary, f, indent=2)

    # Save per-cell SHAP attributions
    cell_shap_rows = []
    for row_idx, row in latest_df.iterrows():
        for col_idx, feat in enumerate(FEATURE_COLS):
            cell_shap_rows.append(
                {
                    "cell_id": row["cell_id"],
                    "obs_date": DEFAULT_DATE,
                    "feature_name": feat,
                    "feature_label": FEATURE_META[feat]["label"],
                    "feature_value": round(float(row[feat]), 4),
                    "shap_value": round(float(shap_vals[row_idx, col_idx]), 4),
                }
            )
    pd.DataFrame(cell_shap_rows).to_csv(DATA_DIR / "shap_cell_attributions.csv", index=False)

    print(
        f"ML Training complete. Best model: {best_name} "
        f"(MAE={best_entry['mae']}°C, RMSE={best_entry['rmse']}°C, R²={best_entry['r2']})"
    )
    return model_comparison


if __name__ == "__main__":
    train_and_explain()
