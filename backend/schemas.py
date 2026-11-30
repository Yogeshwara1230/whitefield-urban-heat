"""Pydantic schemas for FastAPI request validation and typed API responses."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class WhatIfRequest(BaseModel):
    cell_id: str = Field(..., description="Target 500m grid cell ID, e.g. WF-R07-C08")
    obs_date: str | None = Field(None, description="Baseline observation date (YYYY-MM-DD)")
    project_type: Literal[
        "Commercial IT Park",
        "High-Density Residential",
        "Mixed-Use Development",
        "Public Infrastructure",
    ] = "Commercial IT Park"
    proposed_green_cover_pct: float = Field(..., ge=0.0, le=90.0)
    proposed_built_up_pct: float = Field(..., ge=5.0, le=95.0)
    cool_roof: bool = Field(default=False)
    permeable_paving_pct: float = Field(default=15.0, ge=0.0, le=100.0)
    built_area_sqm: float = Field(default=12000.0, ge=100.0, le=500000.0)


class WhatIfCondition(BaseModel):
    rule: str
    status: Literal["met", "action_required"]
    detail: str


class WhatIfResponse(BaseModel):
    cell_id: str
    ward_name: str
    locality_name: str
    regulation_zone: str
    baseline_lst_c: float
    predicted_lst_c: float
    delta_lst_c: float
    decision: Literal["Approve", "Approve with conditions", "Refer for review"]
    summary: str
    conditions: list[str]
    rule_checks: list[WhatIfCondition]
    feature_changes: dict[str, Any]
    disclaimer: str
