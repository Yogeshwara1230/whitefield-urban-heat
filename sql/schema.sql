-- Whitefield Urban Heat Project - PostgreSQL + PostGIS Schema
-- Run against PostgreSQL 14+ with PostGIS extension enabled:
--   psql -U postgres -d whitefield_heat -f sql/schema.sql

CREATE EXTENSION IF NOT EXISTS postgis;

DROP TABLE IF EXISTS project_checks CASCADE;
DROP TABLE IF EXISTS compliance_events CASCADE;
DROP TABLE IF EXISTS heat_alerts CASCADE;
DROP TABLE IF EXISTS validation_records CASCADE;
DROP TABLE IF EXISTS shap_cell_attributions CASCADE;
DROP TABLE IF EXISTS cell_observations CASCADE;
DROP TABLE IF EXISTS model_metrics CASCADE;
DROP TABLE IF EXISTS regulation_zones CASCADE;
DROP TABLE IF EXISTS grid_cells CASCADE;

CREATE TABLE grid_cells (
    cell_id VARCHAR(24) PRIMARY KEY,
    row_idx INTEGER NOT NULL,
    col_idx INTEGER NOT NULL,
    ward_name VARCHAR(100) NOT NULL,
    locality_name VARCHAR(120) NOT NULL,
    center_lat DOUBLE PRECISION NOT NULL,
    center_lon DOUBLE PRECISION NOT NULL,
    elevation_m DOUBLE PRECISION NOT NULL,
    dist_to_water_m DOUBLE PRECISION NOT NULL,
    road_density_km_km2 DOUBLE PRECISION NOT NULL,
    population_density DOUBLE PRECISION NOT NULL,
    nighttime_lights DOUBLE PRECISION NOT NULL,
    geom GEOMETRY(Polygon, 4326) NOT NULL,
    geom_utm GEOMETRY(Polygon, 32643)
);

CREATE INDEX idx_grid_cells_geom ON grid_cells USING GIST (geom);
CREATE INDEX idx_grid_cells_ward ON grid_cells (ward_name);

CREATE TABLE regulation_zones (
    zone_name VARCHAR(20) PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    color_hex VARCHAR(12) NOT NULL,
    lst_threshold VARCHAR(100) NOT NULL,
    is_proposal BOOLEAN NOT NULL DEFAULT TRUE,
    rules_json JSONB NOT NULL,
    far_guidance TEXT NOT NULL
);

CREATE TABLE cell_observations (
    id SERIAL PRIMARY KEY,
    cell_id VARCHAR(24) NOT NULL REFERENCES grid_cells(cell_id) ON DELETE CASCADE,
    obs_date DATE NOT NULL,
    season_label VARCHAR(50) NOT NULL,
    satellite VARCHAR(32) NOT NULL,
    scene_id VARCHAR(64) NOT NULL,
    st_b10_raw INTEGER,
    lst_kelvin DOUBLE PRECISION NOT NULL,
    lst_celsius DOUBLE PRECISION NOT NULL,
    ndvi DOUBLE PRECISION NOT NULL,
    ndbi DOUBLE PRECISION NOT NULL,
    ndwi DOUBLE PRECISION NOT NULL,
    vegetation_pct DOUBLE PRECISION NOT NULL,
    built_up_pct DOUBLE PRECISION NOT NULL,
    land_cover_class VARCHAR(80) NOT NULL,
    gi_zscore DOUBLE PRECISION,
    gi_pvalue DOUBLE PRECISION,
    hotspot_category VARCHAR(40),
    priority_score DOUBLE PRECISION,
    recommended_action VARCHAR(120),
    regulation_zone VARCHAR(20) REFERENCES regulation_zones(zone_name),
    data_provenance VARCHAR(60) NOT NULL DEFAULT 'whitefield_calibrated_benchmark',
    UNIQUE (cell_id, obs_date)
);

CREATE INDEX idx_cell_obs_date ON cell_observations (obs_date);
CREATE INDEX idx_cell_obs_zone ON cell_observations (regulation_zone);
CREATE INDEX idx_cell_obs_priority ON cell_observations (priority_score DESC);

CREATE TABLE model_metrics (
    model_name VARCHAR(64) PRIMARY KEY,
    mae DOUBLE PRECISION NOT NULL,
    rmse DOUBLE PRECISION NOT NULL,
    r2 DOUBLE PRECISION NOT NULL,
    cv_folds INTEGER NOT NULL,
    is_best BOOLEAN NOT NULL DEFAULT FALSE,
    trained_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE shap_cell_attributions (
    cell_id VARCHAR(24) NOT NULL REFERENCES grid_cells(cell_id) ON DELETE CASCADE,
    obs_date DATE NOT NULL,
    feature_name VARCHAR(64) NOT NULL,
    feature_value DOUBLE PRECISION NOT NULL,
    shap_value DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (cell_id, obs_date, feature_name)
);

CREATE TABLE validation_records (
    id SERIAL PRIMARY KEY,
    obs_date DATE NOT NULL,
    cell_id VARCHAR(24) NOT NULL REFERENCES grid_cells(cell_id) ON DELETE CASCADE,
    landsat_lst_c DOUBLE PRECISION NOT NULL,
    modis_lst_c DOUBLE PRECISION NOT NULL,
    era5_skin_temp_c DOUBLE PRECISION NOT NULL,
    imd_station_air_c DOUBLE PRECISION NOT NULL
);

CREATE TABLE compliance_events (
    id SERIAL PRIMARY KEY,
    cell_id VARCHAR(24) NOT NULL REFERENCES grid_cells(cell_id) ON DELETE CASCADE,
    from_date DATE NOT NULL,
    to_date DATE NOT NULL,
    delta_ndvi DOUBLE PRECISION NOT NULL,
    delta_ndbi DOUBLE PRECISION NOT NULL,
    delta_lst_c DOUBLE PRECISION NOT NULL,
    flag_type VARCHAR(60) NOT NULL,
    severity VARCHAR(24) NOT NULL,
    recommended_check TEXT NOT NULL
);

CREATE TABLE heat_alerts (
    id SERIAL PRIMARY KEY,
    alert_date DATE NOT NULL,
    ward_name VARCHAR(100) NOT NULL,
    severity VARCHAR(32) NOT NULL,
    peak_era5_c DOUBLE PRECISION NOT NULL,
    peak_lst_c DOUBLE PRECISION NOT NULL,
    imd_threshold_c DOUBLE PRECISION NOT NULL,
    advisory TEXT NOT NULL
);

CREATE TABLE project_checks (
    id SERIAL PRIMARY KEY,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    role_used VARCHAR(32) NOT NULL,
    cell_id VARCHAR(24) NOT NULL REFERENCES grid_cells(cell_id),
    project_type VARCHAR(64) NOT NULL,
    proposed_green_pct DOUBLE PRECISION NOT NULL,
    proposed_built_pct DOUBLE PRECISION NOT NULL,
    cool_roof BOOLEAN NOT NULL,
    permeable_paving_pct DOUBLE PRECISION NOT NULL,
    baseline_lst_c DOUBLE PRECISION NOT NULL,
    predicted_lst_c DOUBLE PRECISION NOT NULL,
    delta_lst_c DOUBLE PRECISION NOT NULL,
    decision VARCHAR(40) NOT NULL,
    conditions_json JSONB NOT NULL
);
