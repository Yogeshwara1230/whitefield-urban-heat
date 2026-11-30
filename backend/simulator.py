"""ML-backed What-If Project Heat Impact Simulator & Proposed BBMP/BDA Screening Evaluator."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

import joblib
import numpy as np
import pandas as pd

from backend.db import execute_write, query_one
from backend.schemas import WhatIfCondition, WhatIfRequest, WhatIfResponse
from config.settings import DEFAULT_DATE, LIMITATIONS, MODELS_DIR


@lru_cache(maxsize=1)
def _load_model_artifact() -> dict[str, Any]:
    model_path = MODELS_DIR / "best_lst_model.joblib"
    if not model_path.exists():
        raise RuntimeError(f"Trained model not found at {model_path}. Run `python run_pipeline.py` first.")
    return joblib.load(model_path)


def evaluate_whatif(req: WhatIfRequest, role: str = "planner", persist: bool = True) -> WhatIfResponse:
    obs_date = req.obs_date or DEFAULT_DATE
    cell = query_one(
        """
        SELECT g.*, o.obs_date, o.ambient_c, o.lst_celsius, o.ndvi, o.ndbi, o.ndwi,
               o.vegetation_pct, o.built_up_pct, o.gi_zscore, o.regulation_zone
        FROM grid_cells g
        JOIN cell_observations o ON g.cell_id = o.cell_id
        WHERE g.cell_id = ? AND o.obs_date = ?
        """,
        (req.cell_id, obs_date),
    )
    if cell is None:
        raise KeyError(f"Cell '{req.cell_id}' not found for date '{obs_date}'.")

    artifact = _load_model_artifact()
    feature_cols: list[str] = artifact["feature_cols"]
    model = artifact["model"]

    base_veg = float(cell["vegetation_pct"])
    base_built = float(cell["built_up_pct"])
    d_veg = req.proposed_green_cover_pct - base_veg
    d_built = req.proposed_built_up_pct - base_built

    # Physically coherent spectral & morphological adjustments
    new_ndvi = float(np.clip(float(cell["ndvi"]) + 0.0068 * d_veg - 0.0008 * d_built, 0.04, 0.76))
    new_ndbi = float(np.clip(float(cell["ndbi"]) + 0.0056 * d_built - 0.0014 * d_veg, -0.42, 0.34))
    new_ndwi = float(
        np.clip(
            float(cell["ndwi"]) + 0.0018 * d_veg + 0.0006 * (req.permeable_paving_pct - 15.0),
            -0.48,
            0.58,
        )
    )
    new_road = float(np.clip(float(cell["road_density_km_km2"]) + max(0.0, d_built) * 0.04, 1.5, 25.0))
    pop_scale = 1.12 if req.project_type == "High-Density Residential" else 1.05
    new_pop = float(cell["population_density"]) * (1.0 + max(-0.2, d_built / 180.0)) * (pop_scale if d_built > 0 else 1.0)
    new_viirs = float(np.clip(float(cell["nighttime_lights"]) + max(0.0, d_built) * 0.16, 4.0, 75.0))

    base_row = {col: float(cell[col]) for col in feature_cols}
    mod_row = {
        **base_row,
        "ndvi": new_ndvi,
        "ndbi": new_ndbi,
        "ndwi": new_ndwi,
        "built_up_pct": float(req.proposed_built_up_pct),
        "vegetation_pct": float(req.proposed_green_cover_pct),
        "road_density_km_km2": new_road,
        "population_density": new_pop,
        "nighttime_lights": new_viirs,
    }

    X_base = pd.DataFrame([base_row])[feature_cols]
    X_mod = pd.DataFrame([mod_row])[feature_cols]

    ml_base_pred = float(model.predict(X_base)[0])
    ml_mod_pred = float(model.predict(X_mod)[0])
    ml_delta = ml_mod_pred - ml_base_pred

    # Passive cooling credits (albedo & permeable evaporation not captured in historical raw Landsat features)
    footprint_weight = min(1.0, max(0.35, req.built_area_sqm / 35000.0))
    cool_roof_credit = -0.95 * footprint_weight if req.cool_roof else 0.0
    paving_credit = -0.012 * max(0.0, req.permeable_paving_pct - 20.0) * footprint_weight

    baseline_lst = float(cell["lst_celsius"])
    total_delta = round(ml_delta + cool_roof_credit + paving_credit, 2)
    predicted_lst = round(float(np.clip(baseline_lst + total_delta, 22.0, 45.5)), 2)
    actual_delta = round(predicted_lst - baseline_lst, 2)

    zone = str(cell["regulation_zone"])

    # Zone-specific proposed BBMP/BDA screening checks
    min_green_req = {"Red": 25.0, "Orange": 20.0, "Yellow": 15.0, "Green": 35.0}[zone]
    min_perm_req = {"Red": 35.0, "Orange": 25.0, "Yellow": 15.0, "Green": 65.0}[zone]
    cool_roof_req = zone in ("Red", "Orange") or req.built_area_sqm >= 10000

    rule_checks: list[WhatIfCondition] = []
    conditions: list[str] = []

    if req.proposed_green_cover_pct >= min_green_req:
        rule_checks.append(
            WhatIfCondition(
                rule=f"Minimum Site Green Cover (>= {min_green_req:.0f}%)",
                status="met",
                detail=f"Proposed {req.proposed_green_cover_pct:.1f}% meets {zone} zone guideline.",
            )
        )
    else:
        gap = min_green_req - req.proposed_green_cover_pct
        rule_checks.append(
            WhatIfCondition(
                rule=f"Minimum Site Green Cover (>= {min_green_req:.0f}%)",
                status="action_required",
                detail=f"Deficit of {gap:.1f}% green canopy relative to {zone} zone guideline.",
            )
        )
        conditions.append(
            f"Increase native tree canopy / softscape cover by at least {gap:.1f}% (target >= {min_green_req:.0f}%)."
        )

    if cool_roof_req:
        if req.cool_roof:
            rule_checks.append(
                WhatIfCondition(
                    rule="High-Albedo Cool Roof Mandate (SRI >= 78 for Red / >= 65 for Orange)",
                    status="met",
                    detail="Cool roof specification included in project design.",
                )
            )
        else:
            rule_checks.append(
                WhatIfCondition(
                    rule="High-Albedo Cool Roof Mandate (SRI >= 78 for Red / >= 65 for Orange)",
                    status="action_required",
                    detail=f"Cool roof required in {zone} zone or for projects >= 10,000 sq.m.",
                )
            )
            conditions.append("Mandate high-albedo Cool Roof coating (SRI >= 78) on terrace surfaces.")

    if req.permeable_paving_pct >= min_perm_req:
        rule_checks.append(
            WhatIfCondition(
                rule=f"Permeable Paving (>= {min_perm_req:.0f}%)",
                status="met",
                detail=f"Proposed {req.permeable_paving_pct:.1f}% permeable open area meets guideline.",
            )
        )
    else:
        rule_checks.append(
            WhatIfCondition(
                rule=f"Permeable Paving (>= {min_perm_req:.0f}%)",
                status="action_required",
                detail=f"Proposed {req.permeable_paving_pct:.1f}% is below {zone} zone target of {min_perm_req:.0f}%.",
            )
        )
        conditions.append(
            f"Use permeable interlocking pavers across parking and setbacks (increase from {req.permeable_paving_pct:.0f}% to >= {min_perm_req:.0f}%)."
        )

    # Approval decision logic
    failed_count = sum(1 for rc in rule_checks if rc.status == "action_required")

    if zone == "Green" and (req.proposed_built_up_pct > base_built + 5.0 or actual_delta > 0.3):
        decision = "Refer for review"
        conditions.append("Project increases impervious footprint inside a Cool Island / Lake Buffer zone; refer to BBMP/KLCDA lake protection committee.")
        summary = "Referred for statutory ecological review due to proposed built-up expansion in a Green cooling zone."
    elif (zone == "Red" and actual_delta > 0.35) or predicted_lst >= 40.5 or failed_count >= 3:
        decision = "Refer for review"
        conditions.append("Submit a detailed Microclimate Mitigation Plan with shaded setbacks and off-site canopy offsets before sanction.")
        summary = f"Referred for committee review: predicted LST ({predicted_lst:.2f}°C) or warming delta (+{actual_delta:.2f}°C) exceeds Red/critical screening tolerance."
    elif failed_count > 0 or actual_delta > 0.15:
        decision = "Approve with conditions"
        if actual_delta > 0.15 and not any("cool roof" in c.lower() for c in conditions):
            conditions.append("Offset residual surface warming via shaded perimeter tree belt prior to Occupancy Certificate.")
        summary = f"Conditionally acceptable subject to {len(conditions)} thermal mitigation condition(s)."
    else:
        decision = "Approve"
        summary = (
            f"Project meets proposed {zone} zone thermal screening guidelines "
            f"(predicted net change: {actual_delta:+.2f}°C)."
        )

    if persist:
        execute_write(
            """
            INSERT INTO project_checks
            (role_used, cell_id, project_type, proposed_green_pct, proposed_built_pct,
             cool_roof, permeable_paving_pct, baseline_lst_c, predicted_lst_c,
             delta_lst_c, decision, conditions_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                role,
                req.cell_id,
                req.project_type,
                req.proposed_green_cover_pct,
                req.proposed_built_up_pct,
                1 if req.cool_roof else 0,
                req.permeable_paving_pct,
                baseline_lst,
                predicted_lst,
                actual_delta,
                decision,
                json.dumps(conditions),
            ),
        )

    return WhatIfResponse(
        cell_id=req.cell_id,
        ward_name=str(cell["ward_name"]),
        locality_name=str(cell["locality_name"]),
        regulation_zone=zone,
        baseline_lst_c=round(baseline_lst, 2),
        predicted_lst_c=predicted_lst,
        delta_lst_c=actual_delta,
        decision=decision,
        summary=summary,
        conditions=conditions,
        rule_checks=rule_checks,
        feature_changes={
            "model_used": artifact["model_name"],
            "baseline_vegetation_pct": base_veg,
            "proposed_vegetation_pct": req.proposed_green_cover_pct,
            "baseline_built_up_pct": base_built,
            "proposed_built_up_pct": req.proposed_built_up_pct,
            "ndvi_shift": round(new_ndvi - float(cell["ndvi"]), 3),
            "ndbi_shift": round(new_ndbi - float(cell["ndbi"]), 3),
            "ml_structural_delta_c": round(ml_delta, 2),
            "cool_roof_albedo_credit_c": round(cool_roof_credit, 2),
            "permeable_paving_credit_c": round(paving_credit, 2),
        },
        disclaimer=LIMITATIONS[0] + " " + LIMITATIONS[1],
    )
