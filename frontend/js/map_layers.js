/* Reusable Leaflet 500m choropleth map builder & legend renderer */

window.WF_MAPS = (function () {
  const instances = {};
  let knownPlaces = [];

  function escHtml(v) {
    return String(v ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function setPlaces(places) {
    if (Array.isArray(places)) knownPlaces = places;
  }

  function colorForLst(v) {
    if (v >= 40.5) return "#7f1d1d";
    if (v >= 39.0) return "#dc2626";
    if (v >= 37.5) return "#ea580c";
    if (v >= 36.0) return "#f59e0b";
    if (v >= 34.0) return "#84cc16";
    if (v >= 31.5) return "#22c55e";
    return "#0ea5e9";
  }

  function colorForNdvi(v) {
    if (v >= 0.48) return "#14532d";
    if (v >= 0.38) return "#16a34a";
    if (v >= 0.28) return "#84cc16";
    if (v >= 0.18) return "#facc15";
    return "#d97706";
  }

  function colorForNdbi(v) {
    if (v >= 0.12) return "#991b1b";
    if (v >= 0.02) return "#ef4444";
    if (v >= -0.08) return "#fb923c";
    if (v >= -0.20) return "#cbd5e1";
    return "#0284c7";
  }

  function colorForNdwi(v) {
    if (v >= 0.20) return "#0369a1";
    if (v >= -0.10) return "#38bdf8";
    if (v >= -0.25) return "#bae6fd";
    if (v >= -0.36) return "#fed7aa";
    return "#ea580c";
  }

  function colorForHotspot(cat) {
    if (cat === "Hot Spot (99%)") return "#991b1b";
    if (cat === "Hot Spot (95%)") return "#dc2626";
    if (cat === "Hot Spot (90%)") return "#f97316";
    if (cat === "Cool Spot (99%)") return "#1d4ed8";
    if (cat === "Cool Spot (95%)") return "#0ea5e9";
    if (cat === "Cool Spot (90%)") return "#67e8f9";
    return "#cbd5e1";
  }

  function colorForZone(zone) {
    if (zone === "Red") return "#dc2626";
    if (zone === "Orange") return "#ea580c";
    if (zone === "Yellow") return "#eab308";
    return "#16a34a";
  }

  function colorForCompliance(flag) {
    if (flag === "Vegetation Loss & Construction Expansion") return "#dc2626";
    if (flag === "Unapproved Construction Risk") return "#ea580c";
    if (flag === "Localized Heat Spike") return "#eab308";
    if (flag === "Canopy / Cooling Gain") return "#16a34a";
    return "#cbd5e1";
  }

  const LEGENDS = {
    lst: [
      ["#0ea5e9", "< 31.5°C"],
      ["#22c55e", "31.5–34°C"],
      ["#84cc16", "34–36°C"],
      ["#f59e0b", "36–37.5°C"],
      ["#ea580c", "37.5–39°C"],
      ["#dc2626", "39–40.5°C"],
      ["#7f1d1d", ">= 40.5°C"],
    ],
    ndvi: [
      ["#d97706", "< 0.18 (Sparse/Built)"],
      ["#facc15", "0.18–0.28"],
      ["#84cc16", "0.28–0.38"],
      ["#16a34a", "0.38–0.48"],
      ["#14532d", ">= 0.48 (Dense Canopy)"],
    ],
    ndbi: [
      ["#0284c7", "< -0.20 (Water/Green)"],
      ["#cbd5e1", "-0.20 to -0.08"],
      ["#fb923c", "-0.08 to 0.02"],
      ["#ef4444", "0.02 to 0.12"],
      ["#991b1b", ">= 0.12 (Dense Built-Up)"],
    ],
    ndwi: [
      ["#ea580c", "< -0.36 (Dry Impervious)"],
      ["#fed7aa", "-0.36 to -0.25"],
      ["#bae6fd", "-0.25 to -0.10"],
      ["#38bdf8", "-0.10 to 0.20"],
      ["#0369a1", ">= 0.20 (Open Water)"],
    ],
    hotspots: [
      ["#991b1b", "Hot Spot 99%"],
      ["#dc2626", "Hot Spot 95%"],
      ["#f97316", "Hot Spot 90%"],
      ["#cbd5e1", "Not Significant"],
      ["#67e8f9", "Cool Spot 90%"],
      ["#0ea5e9", "Cool Spot 95%"],
      ["#1d4ed8", "Cool Spot 99%"],
    ],
    zones: [
      ["#dc2626", "Red (Critical Action)"],
      ["#ea580c", "Orange (High Stress)"],
      ["#eab308", "Yellow (Moderate)"],
      ["#16a34a", "Green (Cool Sink / Buffer)"],
    ],
    compliance: [
      ["#dc2626", "Veg Loss + Construction"],
      ["#ea580c", "Construction Risk"],
      ["#eab308", "Heat Spike"],
      ["#cbd5e1", "Stable / Compliant"],
      ["#16a34a", "Canopy / Cooling Gain"],
    ],
  };

  function getColor(props, mode) {
    if (mode === "lst") return colorForLst(props.lst_celsius);
    if (mode === "ndvi") return colorForNdvi(props.ndvi);
    if (mode === "ndbi") return colorForNdbi(props.ndbi);
    if (mode === "ndwi") return colorForNdwi(props.ndwi);
    if (mode === "hotspots") return colorForHotspot(props.hotspot_category);
    if (mode === "zones") return colorForZone(props.regulation_zone);
    if (mode === "compliance") return colorForCompliance(props.flag_type);
    return "#64748b";
  }

  function ensureMap(containerId) {
    if (instances[containerId]) {
      setTimeout(() => instances[containerId].map.invalidateSize(), 60);
      return instances[containerId];
    }
    const map = L.map(containerId, { zoomControl: false }).setView([12.985, 77.740], 13);
    L.control.zoom({ position: "bottomright" }).addTo(map);

    const esriStreet = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
      { attribution: "Tiles &copy; Esri &mdash; Street Map", maxZoom: 19 }
    );
    const osm = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    });
    const esriSat = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      { attribution: "Tiles &copy; Esri", maxZoom: 19 }
    );
    const esriLabels = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
      { attribution: "Labels &copy; Esri", maxZoom: 19 }
    );
    const satHybrid = L.layerGroup([esriSat, esriLabels]);

    esriStreet.addTo(map);
    const placePane = map.createPane("placeLabelsPane");
    placePane.style.zIndex = 650;
    placePane.style.pointerEvents = "none";

    const placeLayer = L.layerGroup();
    placeLayer.addTo(map);

    L.control
      .layers(
        {
          "Street Map": esriStreet,
          OpenStreetMap: osm,
          "Satellite + Labels": satHybrid,
        },
        { "Place Names": placeLayer },
        { position: "topright" }
      )
      .addTo(map);

    // Google Maps-style bottom-left Street / Satellite switcher
    const QuickSwitch = L.Control.extend({
      options: { position: "bottomleft" },
      onAdd: function () {
        const container = L.DomUtil.create("div", "leaflet-bar");
        container.style.border = "none";
        const btn = L.DomUtil.create("button", "gmap-basemap-btn", container);
        btn.type = "button";
        let activeBase = "street";

        function refreshBtn() {
          if (activeBase === "street") {
            btn.innerHTML = `<span class="gmap-basemap-swatch" style="background:linear-gradient(135deg,#14532d,#0f172a)"></span>Satellite`;
          } else {
            btn.innerHTML = `<span class="gmap-basemap-swatch" style="background:linear-gradient(135deg,#fde047,#e2e8f0)"></span>Street Map`;
          }
        }
        refreshBtn();

        L.DomEvent.disableClickPropagation(container);
        btn.onclick = () => {
          if (activeBase === "street") {
            map.removeLayer(esriStreet);
            map.removeLayer(osm);
            satHybrid.addTo(map);
            activeBase = "sat";
          } else {
            map.removeLayer(satHybrid);
            map.removeLayer(osm);
            esriStreet.addTo(map);
            activeBase = "street";
          }
          refreshBtn();
        };
        return container;
      },
    });
    new QuickSwitch().addTo(map);

    instances[containerId] = { map, layer: null, placeLayer, layersById: {}, fillOpacity: 0.48 };
    return instances[containerId];
  }

  function syncPlaceLabels(inst, places, showLabels = true) {
    const list = (Array.isArray(places) && places.length > 0) ? places : knownPlaces;
    inst.placeLayer.clearLayers();
    if (!showLabels || !list || list.length === 0) return;

    list.forEach((pl) => {
      let cls = "";
      if (pl.category === "Lake") cls = "place-lake";
      else if (pl.category === "Green") cls = "place-green";
      else if (pl.category === "Tech Hub" || pl.category === "Industrial") cls = "place-tech";

      const icon = L.divIcon({
        className: "place-label-wrapper",
        html: `<span class="place-label-pill ${cls}">${escHtml(pl.name)}</span>`,
        iconSize: [0, 0],
        iconAnchor: [0, 0],
      });
      L.marker([pl.lat, pl.lon], {
        icon,
        interactive: false,
        pane: "placeLabelsPane",
      }).addTo(inst.placeLayer);
    });
  }

  function setPlaceLabelsVisible(containerId, visible) {
    const inst = instances[containerId];
    if (!inst) return;
    if (visible) {
      if (!inst.map.hasLayer(inst.placeLayer)) inst.placeLayer.addTo(inst.map);
      syncPlaceLabels(inst, null, true);
    } else {
      if (inst.map.hasLayer(inst.placeLayer)) inst.map.removeLayer(inst.placeLayer);
    }
  }

  function setGridOpacity(containerId, opacity) {
    const inst = instances[containerId];
    if (!inst) return;
    inst.fillOpacity = opacity;
    if (inst.layer) {
      inst.layer.setStyle({ fillOpacity: opacity });
    }
  }

  function renderLayer(containerId, geojson, mode, onCellClick, legendContainerId, options = {}) {
    const inst = ensureMap(containerId);
    if (inst.layer) {
      inst.map.removeLayer(inst.layer);
    }
    inst.layersById = {};
    const activeOpacity = options.fillOpacity !== undefined ? options.fillOpacity : inst.fillOpacity;
    inst.fillOpacity = activeOpacity;

    inst.layer = L.geoJSON(geojson, {
      style: (feat) => ({
        color: "#0f172a",
        weight: 0.6,
        opacity: activeOpacity === 0 ? 0.12 : 0.32,
        fillColor: getColor(feat.properties, mode),
        fillOpacity:
          mode === "compliance" && feat.properties.flag_type === "Stable / Compliant"
            ? Math.min(0.28, activeOpacity)
            : activeOpacity,
      }),
      onEachFeature: (feat, layer) => {
        const p = feat.properties;
        inst.layersById[p.cell_id] = layer;

        let metricLine = `LST: <b>${p.lst_celsius}°C</b> (${escHtml(p.regulation_zone)} Zone)`;
        if (mode === "ndvi") metricLine = `NDVI: <b>${p.ndvi}</b> | Veg: ${p.vegetation_pct}%`;
        else if (mode === "ndbi") metricLine = `NDBI: <b>${p.ndbi}</b> | Built: ${p.built_up_pct}%`;
        else if (mode === "ndwi") metricLine = `NDWI: <b>${p.ndwi}</b> | Water: ${p.dist_to_water_m} m`;
        else if (mode === "hotspots") metricLine = `${escHtml(p.hotspot_category)} (z=${p.gi_zscore})`;
        else if (mode === "compliance") metricLine = `${escHtml(p.flag_type)} (ΔLST ${p.delta_lst_c >= 0 ? "+" : ""}${p.delta_lst_c}°C)`;

        layer.bindTooltip(
          `<div style="font-weight:700;font-size:12px;margin-bottom:2px">${escHtml(p.locality_name || p.ward_name)}</div>
           <div style="opacity:0.8;font-size:10.5px">${escHtml(p.ward_name || "")} • ${escHtml(p.cell_id)}</div>
           <div style="margin-top:2px">${metricLine}</div>`,
          { sticky: true, direction: "top", offset: [0, -6], className: "cell-hover-tooltip" }
        );

        let popupHtml = `<div style="min-width:220px;font-family:Inter,sans-serif;font-size:12px">
          <div style="font-weight:800;font-size:13.5px;margin-bottom:2px;color:#0f172a">${escHtml(p.locality_name || "")}</div>
          <div style="color:#475569;margin-bottom:6px;font-size:11px">${escHtml(p.ward_name || "")} • <span style="font-family:monospace">${escHtml(p.cell_id)}</span></div>`;
        if (mode === "compliance") {
          popupHtml += `
            <div><b>Flag:</b> ${escHtml(p.flag_type)}</div>
            <div><b>ΔNDVI:</b> ${p.delta_ndvi} | <b>ΔBuilt:</b> ${p.delta_built_pct}%</div>
            <div><b>ΔLST:</b> ${p.delta_lst_c}°C</div>`;
        } else {
          popupHtml += `
            <div><b>LST:</b> ${p.lst_celsius}°C | <b>Zone:</b> ${escHtml(p.regulation_zone)}</div>
            <div><b>NDVI:</b> ${p.ndvi} | <b>NDBI:</b> ${p.ndbi} | <b>NDWI:</b> ${p.ndwi}</div>
            <div><b>Gi*:</b> ${escHtml(p.hotspot_category)} (z=${p.gi_zscore})</div>
            <div><b>Priority:</b> ${p.priority_score}/100</div>`;
        }
        popupHtml += `</div>`;
        layer.bindPopup(popupHtml);
        layer.on("click", () => {
          if (onCellClick) onCellClick(p);
        });
      },
    }).addTo(inst.map);

    if (geojson.features && geojson.features.length > 0) {
      inst.map.fitBounds(inst.layer.getBounds(), { padding: [14, 14] });
    }

    const showLabels = options.showPlaceLabels !== false;
    syncPlaceLabels(inst, options.places || geojson.places, showLabels);
    if (!showLabels && inst.map.hasLayer(inst.placeLayer)) {
      inst.map.removeLayer(inst.placeLayer);
    } else if (showLabels && !inst.map.hasLayer(inst.placeLayer)) {
      inst.placeLayer.addTo(inst.map);
    }

    if (legendContainerId) {
      const legEl = document.getElementById(legendContainerId);
      if (legEl && LEGENDS[mode]) {
        legEl.innerHTML = LEGENDS[mode]
          .map(
            ([col, label]) =>
              `<span class="legend-item"><span class="legend-swatch" style="background:${col}"></span>${label}</span>`
          )
          .join("");
      }
    }
    return inst;
  }

  function focusCell(containerId, cellId) {
    const inst = instances[containerId];
    if (!inst || !inst.layersById[cellId]) return false;
    const layer = inst.layersById[cellId];
    inst.map.fitBounds(layer.getBounds(), { maxZoom: 15 });
    layer.openPopup();
    return true;
  }

  return { ensureMap, renderLayer, focusCell, colorForZone, setPlaces, setPlaceLabelsVisible, setGridOpacity };
})();
