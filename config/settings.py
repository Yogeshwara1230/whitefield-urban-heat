"""Project-wide configuration, spatial bounds, and proposed policy thresholds."""

from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MODELS_DIR = BASE_DIR / "models"
SQL_DIR = BASE_DIR / "sql"
FRONTEND_DIR = BASE_DIR / "frontend"

DATA_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)

# Study extent: Whitefield, East Bengaluru
STUDY_BBOX = {
    "min_lon": 77.70,
    "max_lon": 77.78,
    "min_lat": 12.95,
    "max_lat": 13.02,
}

WGS84_CRS = "EPSG:4326"
UTM_CRS = "EPSG:32643"  # WGS 84 / UTM zone 43N (Bengaluru)
GRID_SIZE_METERS = 500

# Database configuration: PostgreSQL+PostGIS when DATABASE_URL is set, else local SQLite
DEFAULT_SQLITE_PATH = DATA_DIR / "whitefield_heat.db"
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DEFAULT_SQLITE_PATH}")

# Observation snapshots across seasons (Landsat 8/9 WRS-2 Path 144, Row 51)
SEASONS = [
    {
        "date": "2023-04-12",
        "label": "Summer 2023",
        "season": "Summer",
        "satellite": "Landsat 9",
        "scene_id": "LC09_L2SP_144051_20230412_02_T1",
        "ambient_c": 34.2,
        "lst_offset": 0.0,
        "veg_factor": 1.03,
        "built_delta": -2.8,
    },
    {
        "date": "2023-12-18",
        "label": "Winter 2023",
        "season": "Winter",
        "satellite": "Landsat 8",
        "scene_id": "LC08_L2SP_144051_20231218_02_T1",
        "ambient_c": 26.8,
        "lst_offset": -7.4,
        "veg_factor": 1.09,
        "built_delta": -1.6,
    },
    {
        "date": "2024-04-14",
        "label": "Summer 2024 (Heatwave)",
        "season": "Summer",
        "satellite": "Landsat 8",
        "scene_id": "LC08_L2SP_144051_20240414_02_T1",
        "ambient_c": 37.6,
        "lst_offset": 2.1,
        "veg_factor": 0.94,
        "built_delta": 0.0,
    },
    {
        "date": "2024-11-22",
        "label": "Post-Monsoon 2024",
        "season": "Post-Monsoon",
        "satellite": "Landsat 9",
        "scene_id": "LC09_L2SP_144051_20241122_02_T1",
        "ambient_c": 28.9,
        "lst_offset": -5.3,
        "veg_factor": 1.14,
        "built_delta": 0.9,
    },
    {
        "date": "2025-04-10",
        "label": "Summer 2025 (Latest)",
        "season": "Summer",
        "satellite": "Landsat 9",
        "scene_id": "LC09_L2SP_144051_20250410_02_T1",
        "ambient_c": 36.8,
        "lst_offset": 1.5,
        "veg_factor": 0.92,
        "built_delta": 1.8,
    },
]

DEFAULT_DATE = "2025-04-10"

# Real Whitefield geospatial landmarks for spatial feature calibration
LAKES = [
    {"name": "Varthur Lake", "lat": 12.9535, "lon": 77.7360, "radius_m": 620},
    {"name": "Kundalahalli Lake", "lat": 12.9688, "lon": 77.7163, "radius_m": 260},
    {"name": "Pattandur Agrahara Lake", "lat": 12.9818, "lon": 77.7435, "radius_m": 210},
    {"name": "Nallurhalli Lake", "lat": 12.9708, "lon": 77.7368, "radius_m": 180},
    {"name": "Chinnappanahalli Lake", "lat": 12.9635, "lon": 77.7085, "radius_m": 220},
    {"name": "Sheelavanthakere Lake", "lat": 12.9765, "lon": 77.7525, "radius_m": 230},
    {"name": "Sadaramangala Lake", "lat": 12.9985, "lon": 77.7448, "radius_m": 210},
]

HEAT_CORES = [
    {"name": "ITPL / EPIP Zone", "lat": 12.9852, "lon": 77.7365, "intensity": 1.0, "sigma_m": 1250},
    {"name": "Graphite India / Hoodi Industrial", "lat": 12.9850, "lon": 77.7145, "intensity": 0.92, "sigma_m": 1150},
    {"name": "Hope Farm Commercial Hub", "lat": 12.9842, "lon": 77.7535, "intensity": 0.80, "sigma_m": 950},
    {"name": "Brookefield / Marathahalli Edge", "lat": 12.9635, "lon": 77.7120, "intensity": 0.85, "sigma_m": 1000},
    {"name": "Whitefield Main Rd / Varthur Kodi", "lat": 12.9620, "lon": 77.7485, "intensity": 0.72, "sigma_m": 900},
]

GREEN_POCKETS = [
    {"name": "Kadugodi Tree Plantation", "lat": 13.0065, "lon": 77.7625, "strength": 0.95, "sigma_m": 1200},
    {"name": "Sathya Sai / Inner Circle Greens", "lat": 12.9915, "lon": 77.7585, "strength": 0.72, "sigma_m": 850},
    {"name": "Varthur Eastern Wetland Fringe", "lat": 12.9565, "lon": 77.7650, "strength": 0.80, "sigma_m": 1100},
    {"name": "Channasandra Orchard Belt", "lat": 12.9950, "lon": 77.7710, "strength": 0.78, "sigma_m": 950},
]

# Granular Whitefield places & landmarks for cell naming and on-map place labels
WHITEFIELD_PLACES = [
    {"name": "ITPL / ITPB Tech Park", "category": "Tech Hub", "lat": 12.9852, "lon": 77.7365},
    {"name": "EPIP Zone / Vydehi", "category": "Tech Hub", "lat": 12.9785, "lon": 77.7265},
    {"name": "Hope Farm Junction", "category": "Commercial", "lat": 12.9840, "lon": 77.7532},
    {"name": "Graphite India Junction", "category": "Industrial", "lat": 12.9812, "lon": 77.7130},
    {"name": "Hoodi Circle / Metro", "category": "Transit", "lat": 12.9918, "lon": 77.7160},
    {"name": "Garudachar Palya", "category": "Residential", "lat": 12.9970, "lon": 77.7055},
    {"name": "Doddanekundi", "category": "Residential", "lat": 12.9740, "lon": 77.7055},
    {"name": "Brookefield / AECS Layout", "category": "Commercial", "lat": 12.9635, "lon": 77.7130},
    {"name": "Kundalahalli Lake", "category": "Lake", "lat": 12.9688, "lon": 77.7163},
    {"name": "Chinnappanahalli Lake", "category": "Lake", "lat": 12.9635, "lon": 77.7085},
    {"name": "Varthur Lake", "category": "Lake", "lat": 12.9535, "lon": 77.7355},
    {"name": "Varthur Kodi", "category": "Commercial", "lat": 12.9540, "lon": 77.7495},
    {"name": "Ramagondanahalli", "category": "Residential", "lat": 12.9608, "lon": 77.7455},
    {"name": "Siddapura", "category": "Residential", "lat": 12.9590, "lon": 77.7285},
    {"name": "Nallurhalli", "category": "Residential", "lat": 12.9708, "lon": 77.7368},
    {"name": "Pattandur Agrahara Lake", "category": "Lake", "lat": 12.9818, "lon": 77.7435},
    {"name": "Sheelavanthakere Lake", "category": "Lake", "lat": 12.9765, "lon": 77.7525},
    {"name": "Hagadur", "category": "Residential", "lat": 12.9715, "lon": 77.7555},
    {"name": "Immadahalli", "category": "Residential", "lat": 12.9745, "lon": 77.7675},
    {"name": "Whitefield Main Rd / Nexus", "category": "Commercial", "lat": 12.9648, "lon": 77.7485},
    {"name": "Sathya Sai Ashram", "category": "Green", "lat": 12.9915, "lon": 77.7555},
    {"name": "Channasandra", "category": "Residential", "lat": 12.9915, "lon": 77.7655},
    {"name": "Kadugodi Railway Stn", "category": "Transit", "lat": 13.0002, "lon": 77.7580},
    {"name": "Kadugodi Tree Park", "category": "Green", "lat": 13.0075, "lon": 77.7640},
    {"name": "Sadaramangala Lake", "category": "Lake", "lat": 12.9985, "lon": 77.7448},
    {"name": "Seegehalli / Belathur", "category": "Residential", "lat": 13.0090, "lon": 77.7420},
    {"name": "Kumbena Agrahara", "category": "Residential", "lat": 13.0070, "lon": 77.7240},
    {"name": "Varthur Eastern Wetlands", "category": "Green", "lat": 12.9555, "lon": 77.7660},
]

# Proposed Heat Regulation Zones (Explicitly marked as policy proposals)
REGULATION_ZONES = {
    "Red": {
        "zone": "Red",
        "title": "Critical Heat Action Zone",
        "color": "#dc2626",
        "lst_threshold": ">= 39.0°C (or >= 38.0°C with 95% Gi* Hotspot)",
        "is_proposal": True,
        "summary": "Severe surface thermal stress with high impervious surface concentration.",
        "rules": [
            "Mandatory High-Albedo Cool Roof (SRI >= 78) for all roofs > 200 sq.m",
            "Minimum 25% native green / tree-canopy cover within site layout",
            "Minimum 35% permeable paving across driveways, setbacks, and surface parking",
            "No net loss of mature trees; 1:5 compensatory native plantation for unavoidable clearance",
            "Pre-sanction Microclimate Heat Impact Check mandatory under proposed BBMP screening",
        ],
        "far_guidance": "Conditional FAR bonus (+0.15) proposed only when cool roof + 30% shaded green cover verified",
    },
    "Orange": {
        "zone": "Orange",
        "title": "High Heat Stress Zone",
        "color": "#ea580c",
        "lst_threshold": "37.0°C – 38.9°C (or >= 36.5°C with 90% Gi* Hotspot)",
        "is_proposal": True,
        "summary": "Elevated urban heat corridor requiring passive cooling and canopy expansion.",
        "rules": [
            "Cool Roof (SRI >= 65) required for commercial / IT campuses and plots > 500 sq.m",
            "Minimum 20% softscape and canopy cover along site perimeter setbacks",
            "Minimum 25% permeable paving for open parking and pedestrian pathways",
            "Shaded street-front avenue planting (minimum 1 native tree per 80 sq.m open plot area)",
        ],
        "far_guidance": "Standard BBMP/BDA FAR; additional ground coverage discouraged without shaded setback plan",
    },
    "Yellow": {
        "zone": "Yellow",
        "title": "Moderate / Transition Zone",
        "color": "#ca8a04",
        "lst_threshold": "34.5°C – 36.9°C",
        "is_proposal": True,
        "summary": "Balanced mixed-use area susceptible to warming if vegetation declines.",
        "rules": [
            "Maintain >= 15% softscape / vegetative cover per plot",
            "Reflective terrace coating recommended for new residential & institutional buildings",
            "Strict adherence to Karnataka Preservation of Trees Act during redevelopment",
            "Monitor seasonal NDVI to prevent incremental canopy erosion",
        ],
        "far_guidance": "Standard BDA Revised Master Plan / BBMP bye-laws apply",
    },
    "Green": {
        "zone": "Green",
        "title": "Cool Island & Ecological Buffer Zone",
        "color": "#16a34a",
        "lst_threshold": "< 34.5°C",
        "is_proposal": True,
        "summary": "Cool microclimate sink anchored by lakes, wetlands, and tree plantations.",
        "rules": [
            "Zero encroachment within 30 m statutory lake/rajakaluve buffer (NGT/KLCDA norms)",
            "Preserve existing tree cover and wetland permeability as neighborhood cooling sinks",
            "Limit impervious paving on public parks and lake margins to <= 15%",
            "Priority area for linking greenways to adjacent Orange/Red corridors",
        ],
        "far_guidance": "Protective zoning; non-essential high-impervious construction discouraged",
    },
}

# Role-based access permissions
ROLE_PERMISSIONS = {
    "public": {
        "label": "Public Citizen",
        "allowed_pages": ["overview", "heatmap", "hotspots", "alerts", "validation", "about"],
        "can_run_whatif": False,
        "can_view_compliance": False,
        "can_export_committee_pdf": False,
        "can_export_open_data": True,
    },
    "planner": {
        "label": "Urban Planner (BBMP/BDA)",
        "allowed_pages": [
            "overview", "heatmap", "hotspots", "shap", "models",
            "priority", "regulation", "whatif", "alerts", "validation", "about",
        ],
        "can_run_whatif": True,
        "can_view_compliance": True,
        "can_export_committee_pdf": True,
        "can_export_open_data": True,
    },
    "government": {
        "label": "Government Official (Full Access)",
        "allowed_pages": [
            "overview", "heatmap", "hotspots", "shap", "models",
            "priority", "regulation", "whatif", "compliance", "alerts", "validation", "about",
        ],
        "can_run_whatif": True,
        "can_view_compliance": True,
        "can_export_committee_pdf": True,
        "can_export_open_data": True,
    },
}

LIMITATIONS = [
    "Regulation thresholds (Red/Orange/Yellow/Green) are policy proposals until calibrated model outputs are reviewed and ratified by BBMP/BDA authorities.",
    "A 500 m × 500 m grid supports neighborhood/zone-level screening and strategic planning, not plot-level legal enforcement.",
    "This platform supports rule-making with geospatial evidence; it does not replace statutory BBMP Building Bye-Laws, BDA RMP norms, or Karnataka planning legislation.",
    "Default bundled datasets represent spatially calibrated Whitefield benchmark scenes (clearly tagged in provenance metadata) until live Google Earth Engine and station exports are connected.",
]
