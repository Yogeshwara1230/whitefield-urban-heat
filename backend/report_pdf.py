"""Generate planning-committee PDF reports using ReportLab."""

from __future__ import annotations

import io
import json
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config.settings import DATA_DIR, LIMITATIONS, MODELS_DIR, REGULATION_ZONES


def build_committee_pdf(
    obs_date: str,
    rows: list[dict[str, Any]],
    ward_filter: str | None = None,
    zone_filter: str | None = None,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Whitefield Urban Heat Committee Brief",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleCustom",
        parent=styles["Title"],
        fontSize=17,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "H2Custom",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#1e3a8a"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "BodyCustom",
        parent=styles["BodyText"],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#334155"),
    )

    story: list[Any] = []
    story.append(Paragraph("Whitefield Urban Heat Decision-Support Brief", title_style))
    story.append(
        Paragraph(
            f"Study Extent: 77.70°E–77.78°E, 12.95°N–13.02°N (500m × 500m Grid) | "
            f"Snapshot Date: <b>{obs_date}</b> | Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}<br/>"
            f"Filters: Ward = <b>{ward_filter or 'All Wards'}</b> | Zone = <b>{zone_filter or 'All Zones'}</b>",
            body_style,
        )
    )
    story.append(Spacer(1, 6))

    # Screening Disclaimer Box
    disclaimer_text = "<b>METHODOLOGICAL & REGULATORY LIMITS:</b> " + " ".join(LIMITATIONS[:3])
    disc_tbl = Table([[Paragraph(disclaimer_text, body_style)]], colWidths=[176 * mm])
    disc_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fef3c7")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#d97706")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(disc_tbl)
    story.append(Spacer(1, 8))

    # Summary KPIs
    n_cells = len(rows)
    mean_lst = sum(r["lst_celsius"] for r in rows) / max(1, n_cells)
    max_lst = max((r["lst_celsius"] for r in rows), default=0.0)
    red_cnt = sum(1 for r in rows if r["regulation_zone"] == "Red")
    orange_cnt = sum(1 for r in rows if r["regulation_zone"] == "Orange")
    yellow_cnt = sum(1 for r in rows if r["regulation_zone"] == "Yellow")
    green_cnt = sum(1 for r in rows if r["regulation_zone"] == "Green")

    story.append(Paragraph("1. Executive Screening Summary", h2_style))
    kpi_data = [
        ["Grid Cells Analyzed", "Mean LST (°C)", "Peak LST (°C)", "Red Zone", "Orange Zone", "Yellow / Green"],
        [
            str(n_cells),
            f"{mean_lst:.2f}°C",
            f"{max_lst:.2f}°C",
            f"{red_cnt} cells",
            f"{orange_cnt} cells",
            f"{yellow_cnt} / {green_cnt}",
        ],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[29 * mm, 28 * mm, 28 * mm, 28 * mm, 28 * mm, 35 * mm])
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f8fafc")]),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(kpi_tbl)

    # Top Priority Cells
    story.append(Paragraph("2. Top Priority Mitigation Cells (500 m Screening)", h2_style))
    top_rows = sorted(rows, key=lambda r: r.get("priority_score", 0.0), reverse=True)[:12]
    prio_data = [["Cell ID", "Ward", "Zone", "LST (°C)", "NDVI", "Score", "Recommended Action"]]
    for r in top_rows:
        prio_data.append(
            [
                r["cell_id"],
                r["ward_name"].split(" (")[0],
                r["regulation_zone"],
                f"{r['lst_celsius']:.1f}",
                f"{r['ndvi']:.2f}",
                f"{r['priority_score']:.1f}",
                r["recommended_action"][:42],
            ]
        )
    prio_tbl = Table(prio_data, colWidths=[23 * mm, 30 * mm, 16 * mm, 17 * mm, 14 * mm, 15 * mm, 61 * mm])
    prio_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(prio_tbl)

    # ML Model & SHAP summary
    model_path = MODELS_DIR / "model_comparison.json"
    shap_path = DATA_DIR / "shap_summary.json"
    if model_path.exists() and shap_path.exists():
        with model_path.open("r", encoding="utf-8") as f:
            mc = json.load(f)
        with shap_path.open("r", encoding="utf-8") as f:
            sh = json.load(f)

        story.append(Paragraph("3. Spatial Block CV Models & Top SHAP Drivers", h2_style))
        m_data = [["Model", "MAE (°C)", "RMSE (°C)", "R²", "Selected"]]
        for m in mc["models"]:
            m_data.append(
                [
                    m["model_name"],
                    f"{m['mae']:.3f}",
                    f"{m['rmse']:.3f}",
                    f"{m['r2']:.4f}",
                    "BEST" if m["is_best"] else "",
                ]
            )
        m_tbl = Table(m_data, colWidths=[58 * mm, 28 * mm, 28 * mm, 28 * mm, 34 * mm])
        m_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(m_tbl)
        story.append(Spacer(1, 4))

        drivers = [d for d in sh["global_ranking"] if d.get("is_spatial_driver", True)][:5]
        driver_lines = ", ".join(
            f"{d['label']} (±{d['mean_abs_shap_c']:.2f}°C)" for d in drivers
        )
        story.append(Paragraph(f"<b>Top Spatial Heat Drivers (SHAP):</b> {driver_lines}", body_style))

    # Proposed Regulation Matrix
    story.append(Paragraph("4. Proposed Heat Regulation Zones (Screening Framework)", h2_style))
    z_data = [["Zone", "Threshold (Proposed)", "Key Proposed Rules"]]
    for z in REGULATION_ZONES.values():
        z_data.append([z["zone"], z["lst_threshold"], "; ".join(z["rules"][:2])])
    z_tbl = Table(z_data, colWidths=[22 * mm, 52 * mm, 102 * mm])
    z_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(z_tbl)

    doc.build(story)
    return buf.getvalue()
