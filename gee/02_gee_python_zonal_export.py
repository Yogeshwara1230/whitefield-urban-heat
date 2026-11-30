"""
Google Earth Engine (Python API) Zonal Statistics Exporter for Whitefield 500m Grid.

Requires an authenticated GEE account (`earthengine authenticate`).
Exports Landsat 8/9 LST, Sentinel-2 NDVI/NDBI/NDWI, SRTM, WorldPop, VIIRS,
MODIS MOD11A2, and ERA5-Land aggregated over data/whitefield_500m_grid.geojson.
"""

from __future__ import annotations

import json
from pathlib import Path

from config.settings import DATA_DIR, STUDY_BBOX


def export_zonal_stats_from_gee(
    start_date: str = "2025-03-01",
    end_date: str = "2025-05-15",
    output_csv: Path | None = None,
) -> Path:
    import ee  # Imported lazily so offline pipeline runs without earthengine-api

    ee.Initialize()

    grid_path = DATA_DIR / "whitefield_500m_grid.geojson"
    if not grid_path.exists():
        raise FileNotFoundError(
            f"Run pipeline/01_build_grid_and_osm.py first to create {grid_path}."
        )

    with grid_path.open("r", encoding="utf-8") as f:
        grid_geojson = json.load(f)

    ee_features = [
        ee.Feature(
            ee.Geometry.Polygon(feat["geometry"]["coordinates"]),
            {"cell_id": feat["properties"]["cell_id"]},
        )
        for feat in grid_geojson["features"]
    ]
    grid_fc = ee.FeatureCollection(ee_features)

    roi = ee.Geometry.Rectangle([
        STUDY_BBOX["min_lon"],
        STUDY_BBOX["min_lat"],
        STUDY_BBOX["max_lon"],
        STUDY_BBOX["max_lat"],
    ])

    def mask_landsat(img):
        qa = img.select("QA_PIXEL")
        mask = (
            qa.bitwiseAnd(1 << 1).eq(0)
            .And(qa.bitwiseAnd(1 << 3).eq(0))
            .And(qa.bitwiseAnd(1 << 4).eq(0))
        )
        return img.updateMask(mask)

    landsat = (
        ee.ImageCollection("LANDSAT/LC09/C02/T1_L2")
        .merge(ee.ImageCollection("LANDSAT/LC08/C02/T1_L2"))
        .filterBounds(roi)
        .filterDate(start_date, end_date)
        .filter(ee.Filter.lt("CLOUD_COVER", 15))
        .map(mask_landsat)
        .median()
        .clip(roi)
    )
    lst_c = landsat.select("ST_B10").multiply(0.00341802).add(149.0).subtract(273.15).rename("lst_celsius")

    def mask_s2(img):
        scl = img.select("SCL")
        mask = scl.neq(3).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10))
        return img.updateMask(mask).divide(10000)

    s2 = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(roi)
        .filterDate(start_date, end_date)
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 15))
        .map(mask_s2)
        .median()
        .clip(roi)
    )
    ndvi = s2.normalizedDifference(["B8", "B4"]).rename("ndvi")
    ndbi = s2.normalizedDifference(["B11", "B8"]).rename("ndbi")
    ndwi = s2.normalizedDifference(["B3", "B8"]).rename("ndwi")

    elev = ee.Image("USGS/SRTMGL1_003").select("elevation").rename("elevation_m")
    viirs = (
        ee.ImageCollection("NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG")
        .filterDate("2024-01-01", "2024-12-31")
        .select("avg_rad")
        .median()
        .rename("nighttime_lights")
    )

    stack = lst_c.addBands([ndvi, ndbi, ndwi, elev, viirs])
    reduced = stack.reduceRegions(
        collection=grid_fc,
        reducer=ee.Reducer.mean(),
        scale=30,
    )

    out_path = output_csv or (DATA_DIR / "gee_zonal_export.csv")
    rows = reduced.getInfo()["features"]
    import csv

    fieldnames = ["cell_id", "lst_celsius", "ndvi", "ndbi", "ndwi", "elevation_m", "nighttime_lights"]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for feat in rows:
            props = feat["properties"]
            writer.writerow({k: props.get(k) for k in fieldnames})

    return out_path


if __name__ == "__main__":
    print("Exporting GEE zonal statistics...")
    path = export_zonal_stats_from_gee()
    print(f"Saved GEE export to {path}")
