"""FastAPI backend serving spatial analytics, ML predictions, RBAC, exports, and the 12-page GIS portal."""

from __future__ import annotations

import csv
import io
import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.db import query_all, query_one
from backend.report_pdf import build_committee_pdf
from backend.schemas import WhatIfRequest, WhatIfResponse
from backend.simulator import evaluate_whatif
from config.settings import (
    DATA_DIR,
    DEFAULT_DATE,
    DEFAULT_SQLITE_PATH,
    FRONTEND_DIR,
    LIMITATIONS,
    MODELS_DIR,
    REGULATION_ZONES,
    ROLE_PERMISSIONS,
    SEASONS,
    STUDY_BBOX,
    WHITEFIELD_PLACES,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not DEFAULT_SQLITE_PATH.exists() or not (MODELS_DIR / "best_lst_model.joblib").exists():
        from run_pipeline import run_all

        run_all(fetch_osm=False)
    yield


app = FastAPI(
    title="Whitefield Urban Heat Decision-Support API",
    description="Satellite thermal analytics, PySAL Gi* hotspots, XGBoost+SHAP predictions, and BBMP/BDA heat-zone screening.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def resolve_role(
    x_role: str | None = Header(default=None, alias="X-Role"),
    role: str | None = Query(default=None),
) -> str:
    chosen = (x_role or role or "government").strip().lower()
    if chosen not in ROLE_PERMISSIONS:
        raise HTTPException(status_code=400, detail=f"Invalid role '{chosen}'. Expected public, planner, or government.")
    return chosen


def require_planner_or_gov(active_role: str = Depends(resolve_role)) -> str:
    if active_role == "public":
        raise HTTPException(
            status_code=403,
            detail="Access denied for Public role. Switch to Urban Planner or Government Official to access this resource.",
        )
    return active_role


def _load_json_file(path) -> dict[str, Any]:
    if not path.exists():
        raise HTTPException(status_code=503, detail=f"Artifact missing: {path.name}. Run `python run_pipeline.py` first.")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _fetch_filtered_cells(
    obs_date: str = DEFAULT_DATE,
    ward: str | None = None,
    zone: str | None = None,
    search: str | None = None,
) -> list[dict[str, Any]]:
    sql = """
        SELECT g.*, o.obs_date, o.season_label, o.season, o.satellite, o.scene_id,
               o.ambient_c, o.st_b10_raw, o.lst_kelvin, o.lst_celsius,
               o.ndvi, o.ndbi, o.ndwi, o.vegetation_pct, o.built_up_pct,
               o.land_cover_class, o.gi_zscore, o.gi_pvalue, o.hotspot_category,
               o.priority_score, o.recommended_action, o.mitigation_detail,
               o.regulation_zone, o.modis_lst_c, o.era5_skin_temp_c,
               o.imd_station_air_c, o.data_provenance
        FROM grid_cells g
        JOIN cell_observations o ON g.cell_id = o.cell_id
        WHERE o.obs_date = ?
    """
    params: list[Any] = [obs_date]
    if ward and ward != "All":
        sql += " AND g.ward_name = ?"
        params.append(ward)
    if zone and zone != "All":
        sql += " AND o.regulation_zone = ?"
        params.append(zone)
    if search:
        like = f"%{search.strip()}%"
        sql += " AND (g.cell_id LIKE ? OR g.ward_name LIKE ? OR g.locality_name LIKE ? OR o.land_cover_class LIKE ?)"
        params.extend([like, like, like, like])
    sql += " ORDER BY g.cell_id"
    return query_all(sql, tuple(params))


@app.get("/health")
def health() -> dict[str, Any]:
    count_row = query_one("SELECT COUNT(*) AS n FROM grid_cells")
    return {
        "status": "ok",
        "grid_cells": count_row["n"] if count_row else 0,
        "default_date": DEFAULT_DATE,
    }


@app.get("/overview")
def get_overview(
    obs_date: str = Query(default=DEFAULT_DATE),
    active_role: str = Depends(resolve_role),
) -> dict[str, Any]:
    rows = _fetch_filtered_cells(obs_date=obs_date)
    if not rows:
        raise HTTPException(status_code=404, detail=f"No observations for date {obs_date}")

    n_cells = len(rows)
    mean_lst = round(sum(r["lst_celsius"] for r in rows) / n_cells, 2)
    max_cell = max(rows, key=lambda r: r["lst_celsius"])
    min_cell = min(rows, key=lambda r: r["lst_celsius"])
    mean_ndvi = round(sum(r["ndvi"] for r in rows) / n_cells, 3)

    zone_counts = {z: 0 for z in ("Red", "Orange", "Yellow", "Green")}
    for r in rows:
        z = r["regulation_zone"]
        zone_counts[z] = zone_counts.get(z, 0) + 1

    wards = sorted({r["ward_name"] for r in rows})
    hotspots = _load_json_file(DATA_DIR / "hotspot_summary.json")["by_date"].get(obs_date, {})
    model_comp = _load_json_file(MODELS_DIR / "model_comparison.json")
    alerts_data = _load_json_file(DATA_DIR / "heat_alerts.json")
    best_model = next((m for m in model_comp["models"] if m["is_best"]), model_comp["models"][0])

    top_hot_cells = sorted(rows, key=lambda r: r["lst_celsius"], reverse=True)[:5]

    return {
        "study_area": {
            "name": "Whitefield, East Bengaluru",
            "bbox": STUDY_BBOX,
            "grid_resolution_m": 500,
            "total_cells": n_cells,
            "total_area_sq_km": round(n_cells * 0.25, 2),
        },
        "obs_date": obs_date,
        "season_label": rows[0]["season_label"],
        "data_provenance": rows[0]["data_provenance"],
        "seasons": [{"date": s["date"], "label": s["label"], "satellite": s["satellite"]} for s in SEASONS],
        "wards": wards,
        "places": WHITEFIELD_PLACES,
        "kpis": {
            "mean_lst_c": mean_lst,
            "max_lst_c": max_cell["lst_celsius"],
            "hottest_cell": f"{max_cell['cell_id']} ({max_cell['locality_name']})",
            "min_lst_c": min_cell["lst_celsius"],
            "coolest_cell": f"{min_cell['cell_id']} ({min_cell['locality_name']})",
            "uhi_amplitude_c": round(max_cell["lst_celsius"] - min_cell["lst_celsius"], 2),
            "mean_ndvi": mean_ndvi,
            "morans_i": hotspots.get("morans_i"),
            "best_model": best_model["model_name"],
            "best_model_r2": best_model["r2"],
            "best_model_rmse": best_model["rmse"],
        },
        "zone_counts": zone_counts,
        "top_hot_cells": [
            {
                "cell_id": r["cell_id"],
                "ward_name": r["ward_name"],
                "locality_name": r["locality_name"],
                "lst_celsius": r["lst_celsius"],
                "regulation_zone": r["regulation_zone"],
                "priority_score": r["priority_score"],
            }
            for r in top_hot_cells
        ],
        "active_alerts": [
            a for a in alerts_data["ward_alerts"] if a["severity"] in ("Severe Heat Warning", "Heatwave Advisory")
        ],
        "role": active_role,
        "role_permissions": ROLE_PERMISSIONS[active_role],
        "all_roles": ROLE_PERMISSIONS,
        "limitations": LIMITATIONS,
    }


def _build_grid_payload(
    obs_date: str = DEFAULT_DATE,
    ward: str | None = None,
    zone: str | None = None,
    search: str | None = None,
    fmt: str = "geojson",
) -> dict[str, Any]:
    rows = _fetch_filtered_cells(obs_date=obs_date, ward=ward, zone=zone, search=search)

    # Fetch top 3 local SHAP attributions per cell (computed for DEFAULT_DATE)
    shap_rows = query_all(
        "SELECT cell_id, feature_name, feature_label, shap_value FROM shap_cell_attributions ORDER BY ABS(shap_value) DESC"
    )
    shap_by_cell: dict[str, list[dict[str, Any]]] = {}
    for sr in shap_rows:
        if sr["feature_name"] == "ambient_c":
            continue
        lst = shap_by_cell.setdefault(sr["cell_id"], [])
        if len(lst) < 3:
            lst.append(
                {
                    "feature": sr["feature_name"],
                    "label": sr["feature_label"],
                    "shap_c": round(float(sr["shap_value"]), 2),
                }
            )

    if fmt == "json":
        cleaned = []
        for r in rows:
            item = {k: v for k, v in r.items() if k != "geometry_geojson"}
            item["top_shap_drivers"] = shap_by_cell.get(r["cell_id"], [])
            cleaned.append(item)
        return {"obs_date": obs_date, "count": len(cleaned), "cells": cleaned}

    features = []
    for r in rows:
        geom = json.loads(r["geometry_geojson"])
        props = {k: v for k, v in r.items() if k != "geometry_geojson"}
        props["top_shap_drivers"] = shap_by_cell.get(r["cell_id"], [])
        features.append({"type": "Feature", "geometry": geom, "properties": props})

    return {
        "type": "FeatureCollection",
        "obs_date": obs_date,
        "count": len(features),
        "places": WHITEFIELD_PLACES,
        "features": features,
    }


@app.get("/grid")
def get_grid(
    obs_date: str = Query(default=DEFAULT_DATE),
    ward: str | None = Query(default=None),
    zone: str | None = Query(default=None),
    search: str | None = Query(default=None),
    format: str = Query(default="geojson"),
) -> Any:
    return _build_grid_payload(obs_date=obs_date, ward=ward, zone=zone, search=search, fmt=format)


@app.get("/hotspots")
def get_hotspots(
    obs_date: str = Query(default=DEFAULT_DATE),
    ward: str | None = Query(default=None),
) -> dict[str, Any]:
    summary_all = _load_json_file(DATA_DIR / "hotspot_summary.json")
    date_summary = summary_all["by_date"].get(obs_date)
    if date_summary is None:
        raise HTTPException(status_code=404, detail=f"No hotspot summary for date {obs_date}")

    rows = _fetch_filtered_cells(obs_date=obs_date, ward=ward)
    hot_cells = sorted(
        [r for r in rows if (r["gi_zscore"] or 0) >= 1.645],
        key=lambda r: r["gi_zscore"],
        reverse=True,
    )
    cool_cells = sorted(
        [r for r in rows if (r["gi_zscore"] or 0) <= -1.645],
        key=lambda r: r["gi_zscore"],
    )

    def _compact(r: dict[str, Any]) -> dict[str, Any]:
        return {
            "cell_id": r["cell_id"],
            "ward_name": r["ward_name"],
            "locality_name": r["locality_name"],
            "lst_celsius": r["lst_celsius"],
            "gi_zscore": r["gi_zscore"],
            "gi_pvalue": r["gi_pvalue"],
            "hotspot_category": r["hotspot_category"],
            "land_cover_class": r["land_cover_class"],
        }

    return {
        **date_summary,
        "top_hot_spots": [_compact(c) for c in hot_cells[:15]],
        "top_cool_spots": [_compact(c) for c in cool_cells[:15]],
    }


@app.get("/shap")
def get_shap(cell_id: str | None = Query(default=None)) -> dict[str, Any]:
    summary = _load_json_file(DATA_DIR / "shap_summary.json")
    payload: dict[str, Any] = {**summary}

    if cell_id:
        cell_meta = query_one(
            """
            SELECT g.cell_id, g.ward_name, g.locality_name, o.lst_celsius, o.regulation_zone, o.land_cover_class
            FROM grid_cells g
            JOIN cell_observations o ON g.cell_id = o.cell_id
            WHERE g.cell_id = ? AND o.obs_date = ?
            """,
            (cell_id, summary["obs_date"]),
        )
        if cell_meta is None:
            raise HTTPException(status_code=404, detail=f"Cell '{cell_id}' not found.")

        attributions = query_all(
            """
            SELECT feature_name, feature_label, feature_value, shap_value
            FROM shap_cell_attributions
            WHERE cell_id = ?
            ORDER BY ABS(shap_value) DESC
            """,
            (cell_id,),
        )
        payload["selected_cell"] = {
            **cell_meta,
            "attributions": attributions,
        }
    return payload


@app.get("/models")
def get_models() -> dict[str, Any]:
    return _load_json_file(MODELS_DIR / "model_comparison.json")


@app.get("/priority")
def get_priority(
    obs_date: str = Query(default=DEFAULT_DATE),
    zone: str | None = Query(default=None),
    ward: str | None = Query(default=None),
    action: str | None = Query(default=None),
    min_score: float = Query(default=0.0, ge=0.0, le=100.0),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    sql = """
        SELECT g.cell_id, g.ward_name, g.locality_name, g.center_lat, g.center_lon,
               g.dist_to_water_m, g.population_density, o.obs_date, o.lst_celsius,
               o.ndvi, o.built_up_pct, o.gi_zscore, o.priority_score,
               o.recommended_action, o.mitigation_detail, o.regulation_zone
        FROM grid_cells g
        JOIN cell_observations o ON g.cell_id = o.cell_id
        WHERE o.obs_date = ? AND o.priority_score >= ?
    """
    params: list[Any] = [obs_date, min_score]
    if zone and zone != "All":
        sql += " AND o.regulation_zone = ?"
        params.append(zone)
    if ward and ward != "All":
        sql += " AND g.ward_name = ?"
        params.append(ward)
    if action and action != "All":
        sql += " AND o.recommended_action = ?"
        params.append(action)

    sql += " ORDER BY o.priority_score DESC LIMIT ?"
    params.append(limit)
    items = query_all(sql, tuple(params))

    all_actions = [
        r["recommended_action"]
        for r in query_all("SELECT DISTINCT recommended_action FROM cell_observations ORDER BY recommended_action")
    ]
    all_wards = [r["ward_name"] for r in query_all("SELECT DISTINCT ward_name FROM grid_cells ORDER BY ward_name")]

    return {
        "obs_date": obs_date,
        "count": len(items),
        "filters": {"wards": all_wards, "actions": all_actions, "zones": ["Red", "Orange", "Yellow", "Green"]},
        "items": items,
    }


@app.get("/zones")
def get_zones(obs_date: str = Query(default=DEFAULT_DATE)) -> dict[str, Any]:
    rows = _fetch_filtered_cells(obs_date=obs_date)
    counts = {z: 0 for z in ("Red", "Orange", "Yellow", "Green")}
    mean_lst_sum = {z: 0.0 for z in ("Red", "Orange", "Yellow", "Green")}

    for r in rows:
        z = r["regulation_zone"]
        counts[z] = counts.get(z, 0) + 1
        mean_lst_sum[z] = mean_lst_sum.get(z, 0.0) + float(r["lst_celsius"])

    zones_out = []
    for z_key in ("Red", "Orange", "Yellow", "Green"):
        cfg = REGULATION_ZONES[z_key]
        cnt = counts[z_key]
        zones_out.append(
            {
                **cfg,
                "cell_count": cnt,
                "area_sq_km": round(cnt * 0.25, 2),
                "share_pct": round((cnt / max(1, len(rows))) * 100.0, 1),
                "mean_lst_c": round(mean_lst_sum[z_key] / cnt, 2) if cnt > 0 else None,
            }
        )

    return {
        "obs_date": obs_date,
        "is_proposal": True,
        "disclaimer": LIMITATIONS[0] + " " + LIMITATIONS[1] + " " + LIMITATIONS[2],
        "zones": zones_out,
    }


@app.post("/whatif", response_model=WhatIfResponse)
def post_whatif(
    payload: WhatIfRequest,
    active_role: str = Depends(require_planner_or_gov),
) -> WhatIfResponse:
    try:
        return evaluate_whatif(payload, role=active_role, persist=True)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/whatif/history")
def get_whatif_history(
    limit: int = Query(default=15, ge=1, le=100),
    active_role: str = Depends(require_planner_or_gov),
) -> dict[str, Any]:
    rows = query_all(
        """
        SELECT p.*, g.ward_name, g.locality_name
        FROM project_checks p
        JOIN grid_cells g ON p.cell_id = g.cell_id
        ORDER BY p.id DESC
        LIMIT ?
        """,
        (limit,),
    )
    for r in rows:
        r["cool_roof"] = bool(r["cool_roof"])
        r["conditions"] = json.loads(r["conditions_json"])
        del r["conditions_json"]
    return {"role": active_role, "checks": rows}


@app.get("/compliance")
def get_compliance(
    from_date: str = Query(default="2023-04-12"),
    to_date: str = Query(default="2025-04-10"),
    flag_type: str | None = Query(default=None),
    ward: str | None = Query(default=None),
    active_role: str = Depends(require_planner_or_gov),
) -> dict[str, Any]:
    sql = """
        SELECT c.*, g.center_lat, g.center_lon, g.geometry_geojson
        FROM compliance_events c
        JOIN grid_cells g ON c.cell_id = g.cell_id
        WHERE c.from_date = ? AND c.to_date = ?
    """
    params: list[Any] = [from_date, to_date]
    if flag_type and flag_type != "All":
        sql += " AND c.flag_type = ?"
        params.append(flag_type)
    if ward and ward != "All":
        sql += " AND c.ward_name = ?"
        params.append(ward)
    sql += " ORDER BY ABS(c.delta_ndvi) + ABS(c.delta_lst_c) * 0.03 DESC"

    rows = query_all(sql, tuple(params))
    pairs = query_all("SELECT DISTINCT from_date, to_date FROM compliance_events ORDER BY from_date, to_date")
    flags = [r["flag_type"] for r in query_all("SELECT DISTINCT flag_type FROM compliance_events ORDER BY flag_type")]

    summary_counts: dict[str, int] = {}
    items = []
    features = []
    for r in rows:
        summary_counts[r["flag_type"]] = summary_counts.get(r["flag_type"], 0) + 1
        geom = json.loads(r["geometry_geojson"])
        clean_row = {k: v for k, v in r.items() if k != "geometry_geojson"}
        items.append(clean_row)
        features.append({"type": "Feature", "geometry": geom, "properties": clean_row})

    return {
        "role": active_role,
        "from_date": from_date,
        "to_date": to_date,
        "available_pairs": pairs,
        "available_flags": flags,
        "summary_counts": summary_counts,
        "items": items,
        "geojson": {"type": "FeatureCollection", "features": features},
    }


@app.get("/alerts")
def get_alerts(ward: str | None = Query(default=None)) -> dict[str, Any]:
    alerts_data = _load_json_file(DATA_DIR / "heat_alerts.json")
    ward_alerts = alerts_data["ward_alerts"]
    if ward and ward != "All":
        ward_alerts = [a for a in ward_alerts if a["ward_name"] == ward]
    return {
        **alerts_data,
        "ward_alerts": ward_alerts,
    }


@app.get("/validation")
def get_validation() -> dict[str, Any]:
    return _load_json_file(DATA_DIR / "validation_summary.json")


@app.get("/export/csv")
def export_csv(
    obs_date: str = Query(default=DEFAULT_DATE),
    ward: str | None = Query(default=None),
    zone: str | None = Query(default=None),
) -> StreamingResponse:
    rows = _fetch_filtered_cells(obs_date=obs_date, ward=ward, zone=zone)
    output = io.StringIO()
    if rows:
        fieldnames = [k for k in rows[0].keys() if k != "geometry_geojson"]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in fieldnames})
    output.seek(0)
    filename = f"whitefield_heat_{obs_date}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.get("/export/geojson")
def export_geojson(
    obs_date: str = Query(default=DEFAULT_DATE),
    ward: str | None = Query(default=None),
    zone: str | None = Query(default=None),
) -> Response:
    fc = _build_grid_payload(obs_date=obs_date, ward=ward, zone=zone, fmt="geojson")
    filename = f"whitefield_heat_{obs_date}.geojson"
    return Response(
        content=json.dumps(fc, indent=2),
        media_type="application/geo+json",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.get("/export/report.pdf")
def export_report_pdf(
    obs_date: str = Query(default=DEFAULT_DATE),
    ward: str | None = Query(default=None),
    zone: str | None = Query(default=None),
    active_role: str = Depends(require_planner_or_gov),
) -> Response:
    rows = _fetch_filtered_cells(obs_date=obs_date, ward=ward, zone=zone)
    if not rows:
        raise HTTPException(status_code=404, detail="No matching cells for report export.")
    pdf_bytes = build_committee_pdf(obs_date=obs_date, rows=rows, ward_filter=ward, zone_filter=zone)
    filename = f"whitefield_committee_brief_{obs_date}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        return JSONResponse({"message": "Frontend not built yet."})  # type: ignore[return-value]
    return FileResponse(index_path)
