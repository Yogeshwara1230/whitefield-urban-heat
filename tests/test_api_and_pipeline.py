"""End-to-end verification tests for Whitefield Urban Heat pipeline artifacts, ML simulator, RBAC, and FastAPI endpoints."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.main import app  # noqa: E402
from config.settings import DATA_DIR, DEFAULT_DATE, MODELS_DIR  # noqa: E402

client = TestClient(app)


def test_pipeline_artifacts_exist() -> None:
    expected = [
        DATA_DIR / "whitefield_500m_grid.geojson",
        DATA_DIR / "whitefield_observations.csv",
        DATA_DIR / "hotspot_summary.json",
        DATA_DIR / "shap_summary.json",
        DATA_DIR / "shap_cell_attributions.csv",
        DATA_DIR / "validation_summary.json",
        DATA_DIR / "compliance_events.csv",
        DATA_DIR / "heat_alerts.json",
        DATA_DIR / "whitefield_heat.db",
        MODELS_DIR / "best_lst_model.joblib",
        MODELS_DIR / "model_comparison.json",
    ]
    for path in expected:
        assert path.exists(), f"Missing pipeline artifact: {path}"


def test_frontend_and_health() -> None:
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "Whitefield" in r_home.text

    r_health = client.get("/health")
    assert r_health.status_code == 200
    body = r_health.json()
    assert body["status"] == "ok"
    assert body["grid_cells"] >= 200


def test_overview_and_grid_endpoints() -> None:
    r_ov = client.get("/overview")
    assert r_ov.status_code == 200
    ov = r_ov.json()
    assert ov["study_area"]["grid_resolution_m"] == 500
    assert len(ov["limitations"]) == 4

    r_grid = client.get("/grid", params={"obs_date": DEFAULT_DATE})
    assert r_grid.status_code == 200
    fc = r_grid.json()
    assert fc["type"] == "FeatureCollection"
    assert fc["count"] >= 200
    first_props = fc["features"][0]["properties"]
    assert "lst_celsius" in first_props
    assert "top_shap_drivers" in first_props

    # Search filter by cell_id
    cid = first_props["cell_id"]
    r_search = client.get("/grid", params={"obs_date": DEFAULT_DATE, "search": cid})
    assert r_search.status_code == 200
    assert r_search.json()["count"] == 1


def test_hotspots_models_shap_validation_alerts() -> None:
    r_hs = client.get("/hotspots")
    assert r_hs.status_code == 200
    hs = r_hs.json()
    assert "morans_i" in hs
    assert len(hs["land_use_vs_lst"]) >= 4
    assert len(hs["water_buffer_decay"]) >= 4

    r_mod = client.get("/models")
    assert r_mod.status_code == 200
    mods = r_mod.json()
    names = {m["model_name"] for m in mods["models"]}
    assert names == {"Linear Regression", "Decision Tree", "Random Forest", "XGBoost"}
    assert sum(1 for m in mods["models"] if m["is_best"]) == 1

    # Grab a valid cell id for local SHAP check
    sample_cid = client.get("/grid").json()["features"][0]["properties"]["cell_id"]
    r_shap = client.get("/shap", params={"cell_id": sample_cid})
    assert r_shap.status_code == 200
    sh = r_shap.json()
    assert len(sh["global_ranking"]) >= 10
    assert sh["selected_cell"]["cell_id"] == sample_cid

    r_val = client.get("/validation")
    assert r_val.status_code == 200
    val = r_val.json()
    assert len(val["comparisons"]) == 3

    r_alerts = client.get("/alerts")
    assert r_alerts.status_code == 200
    assert len(r_alerts.json()["ward_alerts"]) >= 5


def test_priority_zones_compliance_and_whatif() -> None:
    r_prio = client.get("/priority", params={"zone": "Red", "limit": 10})
    assert r_prio.status_code == 200
    items = r_prio.json()["items"]
    assert len(items) > 0
    assert all(i["regulation_zone"] == "Red" for i in items)

    r_zones = client.get("/zones")
    assert r_zones.status_code == 200
    z_data = r_zones.json()
    assert z_data["is_proposal"] is True
    assert len(z_data["zones"]) == 4

    red_cell = items[0]["cell_id"]
    # Scenario 1: Aggressive cooling design -> Approve or Approve with conditions
    r_wi_good = client.post(
        "/whatif",
        headers={"X-Role": "planner"},
        json={
            "cell_id": red_cell,
            "project_type": "Commercial IT Park",
            "proposed_green_cover_pct": 42.0,
            "proposed_built_up_pct": 45.0,
            "cool_roof": True,
            "permeable_paving_pct": 45.0,
            "built_area_sqm": 25000.0,
        },
    )
    assert r_wi_good.status_code == 200
    wi_good = r_wi_good.json()
    assert wi_good["decision"] in ("Approve", "Approve with conditions")
    assert wi_good["delta_lst_c"] < 0.0

    # Scenario 2: High-impervious unmitigated project in Red zone -> Refer for review
    r_wi_bad = client.post(
        "/whatif",
        headers={"X-Role": "planner"},
        json={
            "cell_id": red_cell,
            "project_type": "Commercial IT Park",
            "proposed_green_cover_pct": 5.0,
            "proposed_built_up_pct": 90.0,
            "cool_roof": False,
            "permeable_paving_pct": 5.0,
            "built_area_sqm": 40000.0,
        },
    )
    assert r_wi_bad.status_code == 200
    assert r_wi_bad.json()["decision"] == "Refer for review"

    r_comp = client.get("/compliance", headers={"X-Role": "government"})
    assert r_comp.status_code == 200
    comp = r_comp.json()
    assert len(comp["items"]) >= 200


def test_rbac_and_exports() -> None:
    sample_cid = client.get("/grid").json()["features"][0]["properties"]["cell_id"]

    # Public role can access maps and alerts
    assert client.get("/grid", headers={"X-Role": "public"}).status_code == 200
    assert client.get("/alerts", headers={"X-Role": "public"}).status_code == 200

    # Public role blocked from whatif, compliance, and planning PDF
    assert (
        client.post(
            "/whatif",
            headers={"X-Role": "public"},
            json={
                "cell_id": sample_cid,
                "proposed_green_cover_pct": 25,
                "proposed_built_up_pct": 60,
            },
        ).status_code
        == 403
    )
    assert client.get("/compliance", headers={"X-Role": "public"}).status_code == 403
    assert client.get("/export/report.pdf", headers={"X-Role": "public"}).status_code == 403

    # Exports succeed for planner / government
    r_csv = client.get("/export/csv")
    assert r_csv.status_code == 200
    assert "cell_id" in r_csv.text

    r_geo = client.get("/export/geojson")
    assert r_geo.status_code == 200
    assert "FeatureCollection" in r_geo.text

    r_pdf = client.get("/export/report.pdf", headers={"X-Role": "government"})
    assert r_pdf.status_code == 200
    assert r_pdf.content.startswith(b"%PDF-")
