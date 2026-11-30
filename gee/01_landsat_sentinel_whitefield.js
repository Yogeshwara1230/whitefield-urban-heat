// ============================================================================
// Whitefield Urban Heat Project — Google Earth Engine Code Editor Script
// Study Area: Whitefield, East Bengaluru (77.70°E–77.78°E, 12.95°N–13.02°N)
// Run at: https://code.earthengine.google.com/
// ============================================================================

var whitefield = ee.Geometry.Rectangle([77.70, 12.95, 77.78, 13.02]);
Map.centerObject(whitefield, 13);

var startDate = '2025-03-01';
var endDate   = '2025-05-15';

// 1. Cloud masking for Landsat 8/9 Collection 2 Level-2
function maskLandsatL2(image) {
  var qa = image.select('QA_PIXEL');
  var mask = qa.bitwiseAnd(1 << 1).eq(0)   // Dilated Cloud
    .and(qa.bitwiseAnd(1 << 3).eq(0))      // Cloud
    .and(qa.bitwiseAnd(1 << 4).eq(0));     // Cloud Shadow
  return image.updateMask(mask);
}

var landsat = ee.ImageCollection('LANDSAT/LC09/C02/T1_L2')
  .merge(ee.ImageCollection('LANDSAT/LC08/C02/T1_L2'))
  .filterBounds(whitefield)
  .filterDate(startDate, endDate)
  .filter(ee.Filter.lt('CLOUD_COVER', 15))
  .map(maskLandsatL2)
  .median()
  .clip(whitefield);

// USGS Collection 2 Surface Temperature conversion (Kelvin -> Celsius)
var lstC = landsat.select('ST_B10')
  .multiply(0.00341802)
  .add(149.0)
  .subtract(273.15)
  .rename('LST_Celsius');

// 2. Sentinel-2 Surface Reflectance for 10m NDVI, NDBI, NDWI
function maskS2(image) {
  var scl = image.select('SCL');
  // Keep vegetation(4), bare/built(5), water(6), unclassified(7)
  var mask = scl.neq(3).and(scl.neq(8)).and(scl.neq(9)).and(scl.neq(10));
  return image.updateMask(mask).divide(10000);
}

var s2 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(whitefield)
  .filterDate(startDate, endDate)
  .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 15))
  .map(maskS2)
  .median()
  .clip(whitefield);

var ndvi = s2.normalizedDifference(['B8', 'B4']).rename('NDVI');
var ndbi = s2.normalizedDifference(['B11', 'B8']).rename('NDBI');
var ndwi = s2.normalizedDifference(['B3', 'B8']).rename('NDWI');

// 3. Ancillary datasets: SRTM elevation, ESA WorldCover, WorldPop, VIIRS Night Lights
var elevation = ee.Image('USGS/SRTMGL1_003').select('elevation').clip(whitefield).rename('ELEV_M');
var worldcover = ee.ImageCollection('ESA/WorldCover/v200').first().clip(whitefield).rename('LANDCOVER');
var worldpop = ee.ImageCollection('WorldPop/GP/100m/pop')
  .filterBounds(whitefield)
  .sort('year', false)
  .first()
  .clip(whitefield)
  .rename('POP_100M');
var viirs = ee.ImageCollection('NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG')
  .filterDate('2024-01-01', '2024-12-31')
  .select('avg_rad')
  .median()
  .clip(whitefield)
  .rename('VIIRS_RAD');

// 4. Validation Layers: MODIS MOD11A2 (1 km) & ERA5-Land Skin Temp
var modisLst = ee.ImageCollection('MODIS/061/MOD11A2')
  .filterDate(startDate, endDate)
  .select('LST_Day_1km')
  .mean()
  .multiply(0.02)
  .subtract(273.15)
  .clip(whitefield)
  .rename('MODIS_LST_C');

var era5Skin = ee.ImageCollection('ECMWF/ERA5_LAND/DAILY_AGGR')
  .filterDate(startDate, endDate)
  .select('skin_temperature')
  .mean()
  .subtract(273.15)
  .clip(whitefield)
  .rename('ERA5_SKIN_C');

Map.addLayer(lstC, {min: 29, max: 43, palette: ['1d4ed8', '22c55e', 'eab308', 'ea580c', 'b91c1c']}, 'Landsat LST (°C)');
Map.addLayer(ndvi, {min: 0, max: 0.65, palette: ['d97706', 'fef08a', '15803d']}, 'Sentinel-2 NDVI');

// 5. Export combined multi-band stack to Google Drive
var stack = lstC.addBands([ndvi, ndbi, ndwi, elevation, worldpop, viirs, modisLst, era5Skin]).toFloat();
Export.image.toDrive({
  image: stack,
  description: 'Whitefield_500m_UHI_Stack_2025',
  scale: 30,
  region: whitefield,
  fileFormat: 'GeoTIFF',
  maxPixels: 1e9
});
