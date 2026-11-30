/* Whitefield Urban Heat Decision-Support Portal — 12-Page SPA Controller */

(function () {
  const PAGE_TITLES = {
    overview: ["Home / Overview", "Whitefield 500 m × 500 m heat snapshot, key metrics & zone distribution"],
    heatmap: ["Interactive Heat Map", "Explore 500 m cells across LST, NDVI, NDBI, NDWI, Gi* hotspots & zones"],
    hotspots: ["Hotspot Analysis (Getis-Ord Gi*)", "Spatial clustering, land-use comparison & lake buffer decay"],
    shap: ["Heat Drivers (SHAP)", "Global & per-cell feature attributions explaining surface temperature"],
    models: ["ML Model Comparison", "5-Fold Spatial Block CV across Linear, Decision Tree, Random Forest & XGBoost"],
    validation: ["Satellite Validation", "Landsat 8/9 LST checked against MODIS, ERA5-Land & IMD/KSNDMC"],
    priority: ["Priority & Mitigation", "Ranked intervention cells filterable by zone, ward & action"],
    regulation: ["Heat Regulation Map", "Proposed Red / Orange / Yellow / Green screening zones & rules"],
    whatif: ["Project Heat Impact Check", "What-if pre-approval simulator returning Approve / Conditions / Refer"],
    compliance: ["Compliance Monitor", "Multi-date change detection flagging vegetation loss & construction risk"],
    alerts: ["Heat Alerts", "Ward-level heat advisories from reference weather thresholds"],
    about: ["About, Methodology & Limits", "Data sources, 10-step pipeline, software stack & project limits"],
  };

  const state = {
    activePage: "overview",
    obsDate: null,
    overview: null,
    gridGeojson: null,
    selectedCellId: null,
    mapLayer: "lst",
    mapSearch: "",
    mapWard: "All",
    mapZone: "All",
    showPlaceLabels: true,
    mapOpacity: 0.48,
    shapData: null,
    modelsData: null,
    validationData: null,
    valRefKey: "modis_lst_c",
    prioZone: "All",
    prioWard: "All",
    prioAction: "All",
    prioMinScore: 0,
    compFrom: "2023-04-12",
    compTo: "2025-04-10",
    compFlag: "All",
    compWard: "All",
    whatifCellId: null,
  };

  function esc(val) {
    return String(val ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function showToast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    setTimeout(() => el.classList.remove("show"), 3200);
  }

  function zoneBadge(zone) {
    const cls = { Red: "badge-red", Orange: "badge-orange", Yellow: "badge-yellow", Green: "badge-green" }[zone] || "badge-slate";
    return `<span class="badge ${cls}">${esc(zone)}</span>`;
  }

  function sevBadge(sev) {
    if (sev === "High" || sev === "Severe Heat Warning") return `<span class="badge badge-red">${esc(sev)}</span>`;
    if (sev === "Medium" || sev === "Heatwave Advisory") return `<span class="badge badge-orange">${esc(sev)}</span>`;
    if (sev === "Heat Watch") return `<span class="badge badge-yellow">${esc(sev)}</span>`;
    if (sev === "Positive") return `<span class="badge badge-green">${esc(sev)}</span>`;
    return `<span class="badge badge-slate">${esc(sev)}</span>`;
  }

  function canAccessPage(pageId) {
    if (!state.overview) return true;
    const allowed = state.overview.role_permissions.allowed_pages || [];
    return allowed.includes(pageId);
  }

  function syncRoleUI() {
    const role = WF_API.getRole();
    document.getElementById("roleSelect").value = role;
    const pdfBtn = document.getElementById("btnExportPdf");
    const canPdf = state.overview ? state.overview.role_permissions.can_export_committee_pdf : role !== "public";
    pdfBtn.disabled = !canPdf;
    pdfBtn.title = canPdf ? "Download Planning Committee PDF" : "Restricted to Planner & Government roles";

    document.querySelectorAll(".nav-item").forEach((btn) => {
      const p = btn.dataset.page;
      const ok = canAccessPage(p);
      btn.classList.toggle("locked", !ok);
    });
  }

  function renderLockedGate(pageId) {
    const el = document.getElementById(`page-${pageId}`);
    el.innerHTML = `
      <div class="card lock-card">
        <h2>Role-Restricted View</h2>
        <p style="margin:10px 0 18px;color:var(--text-muted)">
          Your active role (<strong>Public Citizen</strong>) only includes public maps, hotspot summaries, validation, heat alerts, and methodology.
          Switch to <strong>Urban Planner</strong> or <strong>Government Official</strong> to evaluate projects, inspect SHAP drivers, or audit compliance.
        </p>
        <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap">
          <button class="btn btn-primary" id="unlockPlannerBtn">Switch to Urban Planner</button>
          <button class="btn btn-outline" id="unlockGovBtn">Switch to Government Official</button>
        </div>
      </div>`;
    el.querySelector("#unlockPlannerBtn").onclick = () => changeRole("planner");
    el.querySelector("#unlockGovBtn").onclick = () => changeRole("government");
  }

  async function changeRole(newRole) {
    WF_API.setRole(newRole);
    state.overview = await WF_API.overview(state.obsDate);
    syncRoleUI();
    showToast(`Active role switched to ${state.overview.role_permissions.label}`);
    await navigate(state.activePage);
  }

  async function navigate(pageId) {
    state.activePage = pageId;
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.page === pageId));
    document.querySelectorAll(".page-view").forEach((s) => s.classList.toggle("active", s.id === `page-${pageId}`));

    const [title, sub] = PAGE_TITLES[pageId] || [pageId, ""];
    document.getElementById("pageHeading").textContent = title;
    document.getElementById("pageSubheading").textContent = sub;
    document.getElementById("sidebar").classList.remove("open");

    if (!canAccessPage(pageId)) {
      renderLockedGate(pageId);
      return;
    }

    try {
      await renderPage(pageId);
    } catch (err) {
      const el = document.getElementById(`page-${pageId}`);
      el.innerHTML = `<div class="card"><h3>Error loading view</h3><p style="color:var(--red)">${esc(err.message)}</p></div>`;
    }
  }

  async function ensureGrid(force = false) {
    if (!state.gridGeojson || force || state.gridGeojson.obs_date !== state.obsDate) {
      state.gridGeojson = await WF_API.grid({ obs_date: state.obsDate });
    }
    return state.gridGeojson;
  }

  async function renderPage(pageId) {
    if (pageId === "overview") return renderOverview();
    if (pageId === "heatmap") return renderHeatMap();
    if (pageId === "hotspots") return renderHotspots();
    if (pageId === "shap") return renderShap();
    if (pageId === "models") return renderModels();
    if (pageId === "validation") return renderValidation();
    if (pageId === "priority") return renderPriority();
    if (pageId === "regulation") return renderRegulation();
    if (pageId === "whatif") return renderWhatIf();
    if (pageId === "compliance") return renderCompliance();
    if (pageId === "alerts") return renderAlerts();
    if (pageId === "about") return renderAbout();
  }

  // 1. Home / Overview
  async function renderOverview() {
    const ov = await WF_API.overview(state.obsDate);
    state.overview = ov;
    const k = ov.kpis;
    const zc = ov.zone_counts;
    const total = ov.study_area.total_cells;
    const pct = (n) => ((n / Math.max(1, total)) * 100).toFixed(1);

    const el = document.getElementById("page-overview");
    el.innerHTML = `
      <div class="callout-info">
        <strong>Study Scope:</strong> ${esc(ov.study_area.name)} (${ov.study_area.total_cells} cells × 500 m = ${ov.study_area.total_area_sq_km} sq.km) |
        <strong>Active Snapshot:</strong> ${esc(ov.season_label)} (${esc(ov.obs_date)}) |
        <strong>Provenance:</strong> <span class="mono">${esc(ov.data_provenance)}</span>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Mean Surface Temp (LST)</div>
          <div class="kpi-value">${k.mean_lst_c}°C</div>
          <div class="kpi-sub">Peak ${k.max_lst_c}°C at ${esc(k.hottest_cell)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Coolest Sink &amp; UHI Spread</div>
          <div class="kpi-value">${k.uhi_amplitude_c}°C</div>
          <div class="kpi-sub">Min ${k.min_lst_c}°C at ${esc(k.coolest_cell)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Spatial Clustering (Moran's I)</div>
          <div class="kpi-value">${k.morans_i ?? "—"}</div>
          <div class="kpi-sub">Significant thermal hotspot clustering (Gi*)</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Best ML Model (${esc(k.best_model)})</div>
          <div class="kpi-value">R² ${k.best_model_r2}</div>
          <div class="kpi-sub">5-Fold Spatial Block CV RMSE: ${k.best_model_rmse}°C</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Proposed Heat Regulation Zone Breakdown (${total} cells)</div>
            <div class="card-subtitle">Share of Whitefield area by screening zone — click Regulation Map for proposed rules</div>
          </div>
          <button class="btn btn-outline btn-sm" id="ovGoHeatMap">Open 500 m Heat Map →</button>
        </div>
        <div class="zone-bar">
          <div style="width:${pct(zc.Red)}%;background:#dc2626" title="Red: ${zc.Red}"></div>
          <div style="width:${pct(zc.Orange)}%;background:#ea580c" title="Orange: ${zc.Orange}"></div>
          <div style="width:${pct(zc.Yellow)}%;background:#eab308" title="Yellow: ${zc.Yellow}"></div>
          <div style="width:${pct(zc.Green)}%;background:#16a34a" title="Green: ${zc.Green}"></div>
        </div>
        <div class="legend-bar">
          <span class="legend-item"><span class="legend-swatch" style="background:#dc2626"></span>Red: ${zc.Red} (${pct(zc.Red)}%)</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#ea580c"></span>Orange: ${zc.Orange} (${pct(zc.Orange)}%)</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#eab308"></span>Yellow: ${zc.Yellow} (${pct(zc.Yellow)}%)</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#16a34a"></span>Green: ${zc.Green} (${pct(zc.Green)}%)</span>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <div class="card-title">Top 5 Hottest 500 m Cells</div>
            <button class="btn btn-outline btn-sm" id="ovGoPriority">View Priority List</button>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Cell</th><th>Ward / Locality</th><th>LST</th><th>Zone</th><th>Score</th></tr></thead>
              <tbody>
                ${ov.top_hot_cells
                  .map(
                    (c) => `<tr>
                    <td class="mono">${esc(c.cell_id)}</td>
                    <td>${esc(c.locality_name)}<br><small style="color:var(--text-muted)">${esc(c.ward_name)}</small></td>
                    <td><strong>${c.lst_celsius}°C</strong></td>
                    <td>${zoneBadge(c.regulation_zone)}</td>
                    <td>${c.priority_score}</td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div class="card-title">Active Reference Heat Alerts</div>
            <button class="btn btn-outline btn-sm" id="ovGoAlerts">All Ward Alerts →</button>
          </div>
          ${
            ov.active_alerts.length === 0
              ? `<p style="color:var(--text-muted);font-size:13px">No severe heat advisories for this seasonal snapshot.</p>`
              : ov.active_alerts
                  .slice(0, 4)
                  .map(
                    (a) => `<div style="padding:10px 0;border-bottom:1px solid var(--border)">
                      <div style="display:flex;justify-content:space-between;align-items:center">
                        <strong>${esc(a.ward_name)}</strong> ${sevBadge(a.severity)}
                      </div>
                      <div style="font-size:12px;color:var(--text-muted);margin-top:4px">
                        Peak LST: <b>${a.peak_lst_c}°C</b> | ERA5 Skin: <b>${a.peak_era5_c}°C</b> | Red Cells: <b>${a.red_zone_cells}</b>
                      </div>
                    </div>`
                  )
                  .join("")
          }
        </div>
      </div>`;

    el.querySelector("#ovGoHeatMap").onclick = () => navigate("heatmap");
    el.querySelector("#ovGoPriority").onclick = () => {
      if (canAccessPage("priority")) navigate("priority");
      else showToast("Priority list requires Planner or Government access.");
    };
    el.querySelector("#ovGoAlerts").onclick = () => navigate("alerts");
  }

  // 2. Heat Map
  async function renderHeatMap() {
    const wards = state.overview.wards || [];
    const el = document.getElementById("page-heatmap");
    el.innerHTML = `
      <div class="toolbar">
        <div class="toolbar-item">
          <label>Map Layer</label>
          <select id="hmLayer" class="select-ctrl">
            <option value="lst">LST (°C)</option>
            <option value="ndvi">NDVI (Vegetation)</option>
            <option value="ndbi">NDBI (Built-Up)</option>
            <option value="ndwi">NDWI (Water/Moisture)</option>
            <option value="hotspots">Gi* Hotspots</option>
            <option value="zones">Regulation Zones</option>
          </select>
        </div>
        <div class="toolbar-item">
          <label>Ward</label>
          <select id="hmWard" class="select-ctrl">
            <option value="All">All Wards</option>
            ${wards.map((w) => `<option value="${esc(w)}">${esc(w)}</option>`).join("")}
          </select>
        </div>
        <div class="toolbar-item">
          <label>Zone</label>
          <select id="hmZone" class="select-ctrl">
            <option value="All">All Zones</option>
            <option value="Red">Red</option>
            <option value="Orange">Orange</option>
            <option value="Yellow">Yellow</option>
            <option value="Green">Green</option>
          </select>
        </div>
        <div class="toolbar-item" style="flex:1;min-width:190px">
          <label>Search Place, Ward or Cell ID</label>
          <div style="display:flex;gap:6px">
            <input id="hmSearch" list="wfPlacesDatalist" class="input-ctrl" style="flex:1" placeholder="e.g. ITPL, Varthur Lake, Brookefield, Hope Farm..." value="${esc(state.mapSearch)}" />
            <datalist id="wfPlacesDatalist">
              ${(state.overview.places || []).map((pl) => `<option value="${esc(pl.name)}"></option>`).join("")}
            </datalist>
            <button id="hmSearchBtn" class="btn btn-primary btn-sm">Find</button>
            <button id="hmResetBtn" class="btn btn-outline btn-sm" title="Reset filters to all Whitefield">All</button>
          </div>
        </div>
        <div class="toolbar-item">
          <label>Heat Opacity: <span id="hmOpacityVal">${Math.round(state.mapOpacity * 100)}%</span></label>
          <input id="hmOpacity" type="range" min="0" max="90" step="5" value="${Math.round(state.mapOpacity * 100)}" style="width:110px" />
        </div>
        <div class="toolbar-item" style="justify-content:flex-end">
          <label>Map Overlay</label>
          <label style="display:inline-flex;align-items:center;gap:6px;font-size:12.5px;text-transform:none;color:var(--text);cursor:pointer;padding:5px 8px;border:1px solid #cbd5e1;border-radius:7px;background:#fff">
            <input id="hmPlaceLabels" type="checkbox" ${state.showPlaceLabels ? "checked" : ""} />
            Place Names
          </label>
        </div>
      </div>

      <div class="map-layout">
        <div class="card" style="margin-bottom:0">
          <div id="heatMapCanvas" class="map-box"></div>
          <div id="heatMapLegend" class="legend-bar"></div>
        </div>

        <div class="card" id="cellInspector" style="margin-bottom:0">
          <div class="card-title">Cell Inspector</div>
          <p class="card-subtitle" style="margin-top:6px">Click any 500 m cell on the map or search by Cell ID to inspect spectral metrics, local SHAP heat drivers, and recommended actions.</p>
        </div>
      </div>`;

    el.querySelector("#hmLayer").value = state.mapLayer;
    el.querySelector("#hmWard").value = state.mapWard;
    el.querySelector("#hmZone").value = state.mapZone;

    async function draw() {
      const geo = await WF_API.grid({
        obs_date: state.obsDate,
        ward: state.mapWard,
        zone: state.mapZone,
        search: state.mapSearch,
      });
      WF_MAPS.renderLayer("heatMapCanvas", geo, state.mapLayer, showInspector, "heatMapLegend", {
        places: geo.places,
        showPlaceLabels: state.showPlaceLabels,
        fillOpacity: state.mapOpacity,
      });
      if (geo.features.length > 0) {
        const target = geo.features.find((f) => f.properties.cell_id === state.selectedCellId) || geo.features[0];
        showInspector(target.properties);
      } else {
        document.getElementById("cellInspector").innerHTML = `<p>No matching cells found.</p>`;
      }
    }

    function showInspector(p) {
      state.selectedCellId = p.cell_id;
      const insp = document.getElementById("cellInspector");
      const shaps = p.top_shap_drivers || [];
      insp.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
          <div>
            <div style="font-size:15.5px;font-weight:800;color:var(--text)">${esc(p.locality_name)}</div>
            <div style="font-size:12px;color:var(--text-muted)">${esc(p.ward_name)} • <span class="mono">${esc(p.cell_id)}</span></div>
          </div>
          ${zoneBadge(p.regulation_zone)}
        </div>

        <div class="kv-grid">
          <div class="kv-item"><div class="kv-k">LST</div><div class="kv-v">${p.lst_celsius}°C</div></div>
          <div class="kv-item"><div class="kv-k">Priority Score</div><div class="kv-v">${p.priority_score}/100</div></div>
          <div class="kv-item"><div class="kv-k">NDVI / NDBI</div><div class="kv-v">${p.ndvi} / ${p.ndbi}</div></div>
          <div class="kv-item"><div class="kv-k">Built / Veg %</div><div class="kv-v">${p.built_up_pct}% / ${p.vegetation_pct}%</div></div>
          <div class="kv-item"><div class="kv-k">Gi* Z-Score</div><div class="kv-v">${p.gi_zscore} (${esc(p.hotspot_category)})</div></div>
          <div class="kv-item"><div class="kv-k">Water Dist / Roads</div><div class="kv-v">${p.dist_to_water_m} m / ${p.road_density_km_km2}</div></div>
        </div>

        <div style="font-size:12px;margin-bottom:10px">
          <strong>Land Cover:</strong> ${esc(p.land_cover_class)}<br/>
          <strong>Recommended Action:</strong> ${esc(p.recommended_action)}
        </div>

        <div style="margin-bottom:12px">
          <div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--text-muted);margin-bottom:4px">Top Local SHAP Drivers</div>
          ${shaps
            .map(
              (s) => `<div class="shap-mini-row">
                <span>${esc(s.label)}</span>
                <strong style="color:${s.shap_c >= 0 ? "var(--red)" : "var(--cyan)"}">${s.shap_c >= 0 ? "+" : ""}${s.shap_c}°C</strong>
              </div>`
            )
            .join("")}
        </div>

        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button class="btn btn-primary btn-sm" id="inspCheckProject">Check Project in Cell</button>
          <button class="btn btn-outline btn-sm" id="inspViewShap">Full SHAP</button>
        </div>`;

      insp.querySelector("#inspCheckProject").onclick = () => {
        state.whatifCellId = p.cell_id;
        if (canAccessPage("whatif")) navigate("whatif");
        else showToast("Project Impact Check requires Planner or Government access.");
      };
      insp.querySelector("#inspViewShap").onclick = () => {
        state.selectedCellId = p.cell_id;
        if (canAccessPage("shap")) navigate("shap");
        else showToast("SHAP page requires Planner or Government access.");
      };
    }

    el.querySelector("#hmLayer").onchange = (e) => {
      state.mapLayer = e.target.value;
      draw();
    };
    el.querySelector("#hmWard").onchange = (e) => {
      state.mapWard = e.target.value;
      draw();
    };
    el.querySelector("#hmZone").onchange = (e) => {
      state.mapZone = e.target.value;
      draw();
    };
    el.querySelector("#hmPlaceLabels").onchange = (e) => {
      state.showPlaceLabels = e.target.checked;
      WF_MAPS.setPlaceLabelsVisible("heatMapCanvas", state.showPlaceLabels);
    };
    el.querySelector("#hmOpacity").oninput = (e) => {
      const pct = Number(e.target.value);
      el.querySelector("#hmOpacityVal").textContent = `${pct}%`;
      state.mapOpacity = pct / 100.0;
      WF_MAPS.setGridOpacity("heatMapCanvas", state.mapOpacity);
    };
    el.querySelector("#hmResetBtn").onclick = () => {
      state.mapWard = "All";
      state.mapZone = "All";
      state.mapSearch = "";
      el.querySelector("#hmWard").value = "All";
      el.querySelector("#hmZone").value = "All";
      el.querySelector("#hmSearch").value = "";
      draw();
    };
    el.querySelector("#hmSearchBtn").onclick = () => {
      state.mapSearch = el.querySelector("#hmSearch").value.trim();
      draw();
    };
    el.querySelector("#hmSearch").onkeydown = (e) => {
      if (e.key === "Enter") {
        state.mapSearch = e.target.value.trim();
        draw();
      }
    };

    await draw();
  }

  // 3. Hotspot Analysis
  async function renderHotspots() {
    const [hs, geo] = await Promise.all([
      WF_API.hotspots({ obs_date: state.obsDate }),
      ensureGrid(),
    ]);
    const cc = hs.cluster_counts || {};
    const hotTotal = (cc["Hot Spot (99%)"] || 0) + (cc["Hot Spot (95%)"] || 0) + (cc["Hot Spot (90%)"] || 0);
    const coolTotal = (cc["Cool Spot (99%)"] || 0) + (cc["Cool Spot (95%)"] || 0) + (cc["Cool Spot (90%)"] || 0);

    const el = document.getElementById("page-hotspots");
    el.innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card"><div class="kpi-label">Global Moran's I</div><div class="kpi-value">${hs.morans_i}</div><div class="kpi-sub">z = ${hs.morans_z_sim} (p = ${hs.morans_p_sim})</div></div>
        <div class="kpi-card"><div class="kpi-label">Statistically Hot Cells (Gi*)</div><div class="kpi-value" style="color:var(--red)">${hotTotal}</div><div class="kpi-sub">99%: ${cc["Hot Spot (99%)"] || 0} | 95%: ${cc["Hot Spot (95%)"] || 0} | 90%: ${cc["Hot Spot (90%)"] || 0}</div></div>
        <div class="kpi-card"><div class="kpi-label">Statistically Cool Cells (Gi*)</div><div class="kpi-value" style="color:var(--cyan)">${coolTotal}</div><div class="kpi-sub">99%: ${cc["Cool Spot (99%)"] || 0} | 95%: ${cc["Cool Spot (95%)"] || 0} | 90%: ${cc["Cool Spot (90%)"] || 0}</div></div>
        <div class="kpi-card"><div class="kpi-label">LST Range (${esc(hs.season_label)})</div><div class="kpi-value">${hs.min_lst_c}–${hs.max_lst_c}°C</div><div class="kpi-sub">Mean across Whitefield: ${hs.mean_lst_c}°C</div></div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-title" style="margin-bottom:8px">Getis-Ord Gi* Hot &amp; Cool Spot Map</div>
          <div id="hotspotMapCanvas" class="map-box map-box-md"></div>
          <div id="hotspotLegend" class="legend-bar"></div>
        </div>
        <div class="card">
          <div class="card-title" style="margin-bottom:8px">Land-Use Class vs Mean LST (°C)</div>
          <div class="chart-wrap"><canvas id="lulcChart"></canvas></div>
          <div class="card-title" style="margin:14px 0 6px">Lake Buffer Distance Cooling Decay</div>
          <div class="chart-wrap" style="height:200px"><canvas id="bufferChart"></canvas></div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-title" style="margin-bottom:8px">Top Significant Hot Spot Cells</div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Cell</th><th>Locality</th><th>LST</th><th>Gi* z</th><th>Cluster</th></tr></thead>
              <tbody>
                ${hs.top_hot_spots
                  .slice(0, 8)
                  .map(
                    (c) => `<tr><td class="mono">${esc(c.cell_id)}</td><td>${esc(c.locality_name)}</td><td>${c.lst_celsius}°C</td><td>+${c.gi_zscore}</td><td><span class="badge badge-red">${esc(c.hotspot_category)}</span></td></tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
        <div class="card">
          <div class="card-title" style="margin-bottom:8px">Top Significant Cool Spot Cells</div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Cell</th><th>Locality</th><th>LST</th><th>Gi* z</th><th>Cluster</th></tr></thead>
              <tbody>
                ${hs.top_cool_spots
                  .slice(0, 8)
                  .map(
                    (c) => `<tr><td class="mono">${esc(c.cell_id)}</td><td>${esc(c.locality_name)}</td><td>${c.lst_celsius}°C</td><td>${c.gi_zscore}</td><td><span class="badge badge-blue">${esc(c.hotspot_category)}</span></td></tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>`;

    WF_MAPS.renderLayer("hotspotMapCanvas", geo, "hotspots", null, "hotspotLegend");
    WF_CHARTS.renderLulcChart("lulcChart", hs.land_use_vs_lst);
    WF_CHARTS.renderBufferChart("bufferChart", hs.water_buffer_decay);
  }

  // 4. Heat Drivers (SHAP)
  async function renderShap() {
    const geo = await ensureGrid();
    const cellIds = geo.features.map((f) => ({
      id: f.properties.cell_id,
      label: `${f.properties.cell_id} — ${f.properties.locality_name} (${f.properties.lst_celsius}°C)`,
    }));
    const targetCell = state.selectedCellId || cellIds[0]?.id;
    const shapData = await WF_API.shap(targetCell);
    state.shapData = shapData;

    const el = document.getElementById("page-shap");
    el.innerHTML = `
      <div class="toolbar">
        <div class="toolbar-item">
          <label>Driver Scope</label>
          <select id="shapScope" class="select-ctrl">
            <option value="spatial">Spatial Urban Drivers Only</option>
            <option value="all">All Features (incl. Seasonal Air Baseline)</option>
          </select>
        </div>
        <div class="toolbar-item" style="flex:1;min-width:240px">
          <label>Inspect Local SHAP for 500 m Cell</label>
          <select id="shapCellSelect" class="select-ctrl">
            ${cellIds.map((c) => `<option value="${esc(c.id)}" ${c.id === targetCell ? "selected" : ""}>${esc(c.label)}</option>`).join("")}
          </select>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Global SHAP Driver Ranking (${esc(shapData.model_name)})</div>
              <div class="card-subtitle">Mean absolute °C impact across Whitefield (Base LST: ${shapData.expected_base_lst_c}°C)</div>
            </div>
          </div>
          <div class="chart-wrap chart-wrap-tall"><canvas id="shapGlobalChart"></canvas></div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Local Cell Explanation: <span class="mono">${esc(shapData.selected_cell?.cell_id || "")}</span></div>
              <div class="card-subtitle">
                ${esc(shapData.selected_cell?.locality_name || "")} • LST ${shapData.selected_cell?.lst_celsius}°C (${esc(shapData.selected_cell?.land_cover_class || "")})
              </div>
            </div>
          </div>
          <div class="chart-wrap chart-wrap-tall"><canvas id="shapLocalChart"></canvas></div>
        </div>
      </div>

      <div class="card">
        <div class="card-title" style="margin-bottom:8px">Ranked Heat Driver Summary</div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Rank</th><th>Driver</th><th>Mean |SHAP|</th><th>Max |SHAP|</th><th>Pearson r</th><th>Physical Effect</th></tr></thead>
            <tbody>
              ${shapData.global_ranking
                .map(
                  (d, idx) => `<tr>
                    <td>#${idx + 1}</td>
                    <td><strong>${esc(d.label)}</strong></td>
                    <td class="mono">±${d.mean_abs_shap_c}°C</td>
                    <td class="mono">${d.max_abs_shap_c}°C</td>
                    <td class="mono">${d.correlation_with_lst}</td>
                    <td>${d.direction.includes("Cooling") ? `<span class="badge badge-blue">${esc(d.direction)}</span>` : d.direction.includes("Baseline") ? `<span class="badge badge-slate">${esc(d.direction)}</span>` : `<span class="badge badge-red">${esc(d.direction)}</span>`}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>`;

    function drawGlobal(scope) {
      const list = scope === "spatial"
        ? shapData.global_ranking.filter((d) => d.is_spatial_driver)
        : shapData.global_ranking;
      WF_CHARTS.renderShapGlobal("shapGlobalChart", list);
    }

    drawGlobal("spatial");
    if (shapData.selected_cell) {
      WF_CHARTS.renderShapLocal("shapLocalChart", shapData.selected_cell.attributions);
    }

    el.querySelector("#shapScope").onchange = (e) => drawGlobal(e.target.value);
    el.querySelector("#shapCellSelect").onchange = async (e) => {
      state.selectedCellId = e.target.value;
      await renderShap();
    };
  }

  // 5. Model Comparison
  async function renderModels() {
    const mc = await WF_API.models();
    state.modelsData = mc;
    const best = mc.models.find((m) => m.is_best) || mc.models[0];

    const el = document.getElementById("page-models");
    el.innerHTML = `
      <div class="callout-info">
        <strong>Evaluation Protocol:</strong> ${esc(mc.cv_strategy)} across ${mc.sample_count} multi-season observations.
        Selected Best Model: <strong>${esc(mc.best_model)}</strong> (MAE = ${best.mae}°C, RMSE = ${best.rmse}°C, R² = ${best.r2}).
      </div>

      <div class="card">
        <div class="card-title" style="margin-bottom:8px">4-Model Spatial Block Cross-Validation Comparison</div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Model</th><th>MAE (°C)</th><th>RMSE (°C)</th><th>R²</th><th>CV Folds</th><th>Status</th></tr></thead>
            <tbody>
              ${mc.models
                .map(
                  (m) => `<tr>
                    <td><strong>${esc(m.model_name)}</strong></td>
                    <td class="mono">${m.mae.toFixed(3)}</td>
                    <td class="mono">${m.rmse.toFixed(3)}</td>
                    <td class="mono">${m.r2.toFixed(4)}</td>
                    <td>${m.cv_folds}</td>
                    <td>${m.is_best ? `<span class="badge badge-green">Selected Best</span>` : `<span class="badge badge-slate">Benchmark</span>`}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-title" style="margin-bottom:8px">MAE &amp; RMSE Across Models</div>
          <div class="chart-wrap"><canvas id="modelErrChart"></canvas></div>
        </div>
        <div class="card">
          <div class="card-title" style="margin-bottom:8px">Actual vs Predicted LST (${esc(mc.best_model)} Spatial CV)</div>
          <div class="chart-wrap"><canvas id="modelScatterChart"></canvas></div>
        </div>
      </div>`;

    WF_CHARTS.renderModelComparison("modelErrChart", mc.models);
    WF_CHARTS.renderScatter("modelScatterChart", mc.latest_scatter, "actual_lst_c", "predicted_lst_c", "Observed LST (°C)", "Predicted LST (°C)");
  }

  // 6. Validation
  async function renderValidation() {
    const val = await WF_API.validation();
    state.validationData = val;
    const refLabels = {
      modis_lst_c: "MODIS MOD11A2 (1 km LST, °C)",
      era5_skin_temp_c: "Copernicus ERA5-Land Skin Temp (°C)",
      imd_station_air_c: "IMD / KSNDMC 2m Air Temp (°C)",
    };

    const el = document.getElementById("page-validation");
    el.innerHTML = `
      <div class="card">
        <div class="card-title" style="margin-bottom:8px">Satellite LST vs Independent Reference Datasets (${val.sample_size} paired records)</div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Reference Dataset</th><th>MAE (°C)</th><th>RMSE (°C)</th><th>R²</th><th>Pearson r</th><th>Mean Bias (Sat − Ref)</th><th>Physical Interpretation</th></tr></thead>
            <tbody>
              ${val.comparisons
                .map(
                  (c) => `<tr>
                    <td><strong>${esc(c.reference)}</strong></td>
                    <td class="mono">${c.mae_c}</td>
                    <td class="mono">${c.rmse_c}</td>
                    <td class="mono">${c.r2}</td>
                    <td class="mono">${c.pearson_r}</td>
                    <td class="mono">${c.mean_bias_sat_minus_ref_c >= 0 ? "+" : ""}${c.mean_bias_sat_minus_ref_c}°C</td>
                    <td style="font-size:12px;color:var(--text-muted)">${esc(c.note)}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <div class="card-title">Landsat LST vs Reference Scatter</div>
            <select id="valRefSelect" class="select-ctrl">
              <option value="modis_lst_c">MODIS MOD11A2</option>
              <option value="era5_skin_temp_c">ERA5-Land Skin</option>
              <option value="imd_station_air_c">IMD/KSNDMC Air</option>
            </select>
          </div>
          <div class="chart-wrap"><canvas id="valScatterChart"></canvas></div>
        </div>
        <div class="card">
          <div class="card-title" style="margin-bottom:8px">Multi-Season Sensor Agreement (2023–2025)</div>
          <div class="chart-wrap"><canvas id="valSeriesChart"></canvas></div>
        </div>
      </div>`;

    el.querySelector("#valRefSelect").value = state.valRefKey;
    const drawScatter = () =>
      WF_CHARTS.renderScatter("valScatterChart", val.scatter, state.valRefKey, "landsat_lst_c", refLabels[state.valRefKey], "Landsat LST (°C)");
    drawScatter();
    WF_CHARTS.renderSeasonalSeries("valSeriesChart", val.seasonal_series);

    el.querySelector("#valRefSelect").onchange = (e) => {
      state.valRefKey = e.target.value;
      drawScatter();
    };
  }

  // 7. Priority & Mitigation
  async function renderPriority() {
    const data = await WF_API.priority({
      obs_date: state.obsDate,
      zone: state.prioZone,
      ward: state.prioWard,
      action: state.prioAction,
      min_score: state.prioMinScore,
      limit: 120,
    });

    const el = document.getElementById("page-priority");
    el.innerHTML = `
      <div class="toolbar">
        <div class="toolbar-item">
          <label>Zone</label>
          <select id="prZone" class="select-ctrl">
            <option value="All">All Zones</option>
            ${data.filters.zones.map((z) => `<option value="${esc(z)}">${esc(z)}</option>`).join("")}
          </select>
        </div>
        <div class="toolbar-item">
          <label>Ward</label>
          <select id="prWard" class="select-ctrl">
            <option value="All">All Wards</option>
            ${data.filters.wards.map((w) => `<option value="${esc(w)}">${esc(w)}</option>`).join("")}
          </select>
        </div>
        <div class="toolbar-item">
          <label>Mitigation Action</label>
          <select id="prAction" class="select-ctrl">
            <option value="All">All Actions</option>
            ${data.filters.actions.map((a) => `<option value="${esc(a)}">${esc(a)}</option>`).join("")}
          </select>
        </div>
        <div class="toolbar-item">
          <label>Min Score: <span id="prScoreVal">${state.prioMinScore}</span></label>
          <input id="prScore" type="range" min="0" max="90" step="5" value="${state.prioMinScore}" />
        </div>
        <div style="margin-left:auto;display:flex;gap:8px">
          <button class="btn btn-outline btn-sm" id="prCsvBtn">Export Filtered CSV</button>
          <button class="btn btn-primary btn-sm" id="prPdfBtn">Planning PDF</button>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">Ranked Intervention Priority Cells (${data.count} matching)</div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Rank</th><th>Cell ID</th><th>Ward / Locality</th><th>Zone</th><th>LST</th><th>Score</th><th>Recommended Intervention</th><th></th></tr></thead>
            <tbody>
              ${data.items
                .map(
                  (r, i) => `<tr>
                    <td>#${i + 1}</td>
                    <td class="mono">${esc(r.cell_id)}</td>
                    <td>${esc(r.locality_name)}<br><small style="color:var(--text-muted)">${esc(r.ward_name)}</small></td>
                    <td>${zoneBadge(r.regulation_zone)}</td>
                    <td><strong>${r.lst_celsius}°C</strong></td>
                    <td><strong>${r.priority_score}</strong></td>
                    <td><strong>${esc(r.recommended_action)}</strong><br><small style="color:var(--text-muted)">${esc(r.mitigation_detail)}</small></td>
                    <td><button class="btn btn-outline btn-sm prio-sim-btn" data-cell="${esc(r.cell_id)}">Simulate</button></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>`;

    el.querySelector("#prZone").value = state.prioZone;
    el.querySelector("#prWard").value = state.prioWard;
    el.querySelector("#prAction").value = state.prioAction;

    el.querySelector("#prZone").onchange = (e) => { state.prioZone = e.target.value; renderPriority(); };
    el.querySelector("#prWard").onchange = (e) => { state.prioWard = e.target.value; renderPriority(); };
    el.querySelector("#prAction").onchange = (e) => { state.prioAction = e.target.value; renderPriority(); };
    el.querySelector("#prScore").onchange = (e) => { state.prioMinScore = Number(e.target.value); renderPriority(); };
    el.querySelector("#prScore").oninput = (e) => { el.querySelector("#prScoreVal").textContent = e.target.value; };

    el.querySelector("#prCsvBtn").onclick = () =>
      WF_API.downloadCsv({ obs_date: state.obsDate, ward: state.prioWard, zone: state.prioZone }).catch((err) => showToast(err.message));
    el.querySelector("#prPdfBtn").onclick = () =>
      WF_API.downloadPdf({ obs_date: state.obsDate, ward: state.prioWard, zone: state.prioZone }).catch((err) => showToast(err.message));

    el.querySelectorAll(".prio-sim-btn").forEach((b) => {
      b.onclick = () => {
        state.whatifCellId = b.dataset.cell;
        navigate("whatif");
      };
    });
  }

  // 8. Regulation Map
  async function renderRegulation() {
    const [zData, geo] = await Promise.all([WF_API.zones(state.obsDate), ensureGrid()]);
    const el = document.getElementById("page-regulation");
    el.innerHTML = `
      <div class="callout-warn">
        <strong>Proposed Policy Framework Only:</strong> ${esc(zData.disclaimer)}
      </div>
      <div class="card">
        <div class="card-title" style="margin-bottom:8px">Whitefield Proposed Heat Regulation Zones (500 m Screening)</div>
        <div id="regMapCanvas" class="map-box map-box-md"></div>
        <div id="regLegend" class="legend-bar"></div>
      </div>

      <div class="grid-2">
        ${zData.zones
          .map(
            (z) => `<div class="card" style="border-top:4px solid ${esc(z.color)}">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
                <div>
                  <strong style="font-size:15px">${esc(z.zone)} Zone — ${esc(z.title)}</strong>
                  <div style="font-size:12px;color:var(--text-muted)">Threshold: ${esc(z.lst_threshold)}</div>
                </div>
                <span class="badge badge-slate">${z.cell_count} cells (${z.area_sq_km} km², ${z.share_pct}%)</span>
              </div>
              <p style="font-size:12.5px;margin-bottom:8px">${esc(z.summary)} Mean LST: <strong>${z.mean_lst_c ?? "—"}°C</strong>.</p>
              <ul style="padding-left:18px;font-size:12px;color:var(--text-muted);margin-bottom:8px">
                ${z.rules.map((r) => `<li style="margin-bottom:3px">${esc(r)}</li>`).join("")}
              </ul>
              <div style="font-size:11.5px;background:var(--surface-alt);padding:7px 9px;border-radius:6px">
                <strong>Proposed FAR / Bylaw Guidance:</strong> ${esc(z.far_guidance)}
              </div>
            </div>`
          )
          .join("")}
      </div>`;

    WF_MAPS.renderLayer("regMapCanvas", geo, "zones", null, "regLegend");
  }

  // 9. Project Heat Impact Check (What-If)
  async function renderWhatIf() {
    const [geo, hist] = await Promise.all([ensureGrid(), WF_API.whatifHistory().catch(() => ({ checks: [] }))]);
    const cells = geo.features.map((f) => f.properties);
    const defaultCell = cells.find((c) => c.cell_id === state.whatifCellId) || cells.find((c) => c.regulation_zone === "Red") || cells[0];
    state.whatifCellId = defaultCell.cell_id;

    const el = document.getElementById("page-whatif");
    el.innerHTML = `
      <div class="grid-2">
        <div class="card">
          <div class="card-title">Proposed Development Screening Form</div>
          <p class="card-subtitle" style="margin-bottom:12px">Simulates post-development LST via the trained ${esc(state.overview.kpis.best_model)} model &amp; proposed zone rules.</p>

          <div class="form-row">
            <label>Target 500 m Cell</label>
            <select id="wiCell" class="select-ctrl" style="width:100%">
              ${cells.map((c) => `<option value="${esc(c.cell_id)}" ${c.cell_id === defaultCell.cell_id ? "selected" : ""}>${esc(c.cell_id)} — ${esc(c.locality_name)} (${c.regulation_zone}, ${c.lst_celsius}°C)</option>`).join("")}
            </select>
          </div>

          <div class="form-row">
            <label>Project Category</label>
            <select id="wiType" class="select-ctrl" style="width:100%">
              <option value="Commercial IT Park">Commercial IT Park</option>
              <option value="High-Density Residential">High-Density Residential</option>
              <option value="Mixed-Use Development">Mixed-Use Development</option>
              <option value="Public Infrastructure">Public Infrastructure</option>
            </select>
          </div>

          <div class="form-row">
            <label><span>Proposed Green Cover (%)</span><strong id="wiGreenVal">22%</strong></label>
            <input id="wiGreen" type="range" class="range-input" min="2" max="75" value="22" />
          </div>

          <div class="form-row">
            <label><span>Proposed Built-Up Impervious (%)</span><strong id="wiBuiltVal">68%</strong></label>
            <input id="wiBuilt" type="range" class="range-input" min="10" max="92" value="68" />
          </div>

          <div class="form-row">
            <label><span>Permeable Paving of Open Area (%)</span><strong id="wiPermVal">30%</strong></label>
            <input id="wiPerm" type="range" class="range-input" min="0" max="90" value="30" />
          </div>

          <div class="form-row">
            <label><span>Built Footprint (sq.m)</span><strong id="wiAreaVal">18,000 m²</strong></label>
            <input id="wiArea" type="range" class="range-input" min="500" max="80000" step="500" value="18000" />
          </div>

          <div class="form-row" style="display:flex;align-items:center;gap:10px">
            <input id="wiCoolRoof" type="checkbox" checked style="width:17px;height:17px" />
            <label for="wiCoolRoof" style="margin:0;cursor:pointer">Include High-Albedo Cool Roof (SRI >= 78)</label>
          </div>

          <button class="btn btn-primary" id="wiSubmit" style="width:100%;justify-content:center;margin-top:8px">
            Evaluate Project Heat Impact
          </button>
        </div>

        <div class="card" id="wiResultPanel">
          <div class="card-title">Screening Verdict &amp; Conditions</div>
          <p class="card-subtitle" style="margin-top:6px">Adjust project parameters on the left and click <strong>Evaluate Project Heat Impact</strong>.</p>
        </div>
      </div>

      <div class="card">
        <div class="card-title" style="margin-bottom:8px">Recent Screening Checks Log</div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Cell</th><th>Project Type</th><th>Role</th><th>Baseline</th><th>Predicted</th><th>ΔT</th><th>Decision</th></tr></thead>
            <tbody id="wiHistoryBody">
              ${(hist.checks || [])
                .map(
                  (h) => `<tr>
                    <td class="mono">${esc(h.cell_id)}</td>
                    <td>${esc(h.project_type)}</td>
                    <td>${esc(h.role_used)}</td>
                    <td>${h.baseline_lst_c}°C</td>
                    <td>${h.predicted_lst_c}°C</td>
                    <td>${h.delta_lst_c >= 0 ? "+" : ""}${h.delta_lst_c}°C</td>
                    <td><strong>${esc(h.decision)}</strong></td>
                  </tr>`
                )
                .join("") || `<tr><td colspan="7" style="color:var(--text-muted)">No project checks saved in this session yet.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>`;

    const bindSlider = (id, labelId, suffix) => {
      const inp = el.querySelector(`#${id}`);
      inp.oninput = () => {
        el.querySelector(`#${labelId}`).textContent = `${Number(inp.value).toLocaleString()}${suffix}`;
      };
    };
    bindSlider("wiGreen", "wiGreenVal", "%");
    bindSlider("wiBuilt", "wiBuiltVal", "%");
    bindSlider("wiPerm", "wiPermVal", "%");
    bindSlider("wiArea", "wiAreaVal", " m²");

    function syncDefaultsFromCell(cid) {
      const cell = cells.find((c) => c.cell_id === cid);
      if (!cell) return;
      el.querySelector("#wiGreen").value = Math.round(cell.vegetation_pct);
      el.querySelector("#wiGreenVal").textContent = `${Math.round(cell.vegetation_pct)}%`;
      el.querySelector("#wiBuilt").value = Math.round(cell.built_up_pct);
      el.querySelector("#wiBuiltVal").textContent = `${Math.round(cell.built_up_pct)}%`;
    }
    syncDefaultsFromCell(defaultCell.cell_id);
    el.querySelector("#wiCell").onchange = (e) => syncDefaultsFromCell(e.target.value);

    async function runEval() {
      const payload = {
        cell_id: el.querySelector("#wiCell").value,
        obs_date: state.obsDate,
        project_type: el.querySelector("#wiType").value,
        proposed_green_cover_pct: Number(el.querySelector("#wiGreen").value),
        proposed_built_up_pct: Number(el.querySelector("#wiBuilt").value),
        cool_roof: el.querySelector("#wiCoolRoof").checked,
        permeable_paving_pct: Number(el.querySelector("#wiPerm").value),
        built_area_sqm: Number(el.querySelector("#wiArea").value),
      };
      const res = await WF_API.whatif(payload);
      const cls = res.decision === "Approve" ? "verdict-approve" : res.decision === "Approve with conditions" ? "verdict-cond" : "verdict-refer";

      document.getElementById("wiResultPanel").innerHTML = `
        <div class="verdict-box ${cls}">
          <div style="font-size:11px;text-transform:uppercase;font-weight:700;opacity:0.8">Screening Result (${esc(res.regulation_zone)} Zone)</div>
          <div style="font-size:22px;font-weight:800;margin:4px 0">${esc(res.decision)}</div>
          <div style="font-size:13px">${esc(res.summary)}</div>
        </div>

        <div class="kv-grid">
          <div class="kv-item"><div class="kv-k">Baseline LST</div><div class="kv-v">${res.baseline_lst_c}°C</div></div>
          <div class="kv-item"><div class="kv-k">Predicted LST</div><div class="kv-v">${res.predicted_lst_c}°C (${res.delta_lst_c >= 0 ? "+" : ""}${res.delta_lst_c}°C)</div></div>
          <div class="kv-item"><div class="kv-k">ML Structural Shift</div><div class="kv-v">${res.feature_changes.ml_structural_delta_c >= 0 ? "+" : ""}${res.feature_changes.ml_structural_delta_c}°C</div></div>
          <div class="kv-item"><div class="kv-k">Cool Roof + Paving Credit</div><div class="kv-v">${(res.feature_changes.cool_roof_albedo_credit_c + res.feature_changes.permeable_paving_credit_c).toFixed(2)}°C</div></div>
        </div>

        <div style="margin:10px 0">
          <div style="font-size:12px;font-weight:700;margin-bottom:5px">Zone Rule Checks</div>
          ${res.rule_checks
            .map(
              (rc) => `<div style="font-size:12px;padding:5px 0;border-bottom:1px dashed var(--border)">
                ${rc.status === "met" ? `<span class="badge badge-green">MET</span>` : `<span class="badge badge-red">ACTION</span>`}
                <strong>${esc(rc.rule)}</strong> — ${esc(rc.detail)}
              </div>`
            )
            .join("")}
        </div>

        ${
          res.conditions.length
            ? `<div style="margin-top:8px">
                <div style="font-size:12px;font-weight:700;margin-bottom:4px">Required Conditions</div>
                <ul style="padding-left:18px;font-size:12px">${res.conditions.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
              </div>`
            : ""
        }
        <p style="font-size:11px;color:var(--text-muted);margin-top:10px">${esc(res.disclaimer)}</p>`;

      const histUpdated = await WF_API.whatifHistory();
      document.getElementById("wiHistoryBody").innerHTML = histUpdated.checks
        .map(
          (h) => `<tr>
            <td class="mono">${esc(h.cell_id)}</td>
            <td>${esc(h.project_type)}</td>
            <td>${esc(h.role_used)}</td>
            <td>${h.baseline_lst_c}°C</td>
            <td>${h.predicted_lst_c}°C</td>
            <td>${h.delta_lst_c >= 0 ? "+" : ""}${h.delta_lst_c}°C</td>
            <td><strong>${esc(h.decision)}</strong></td>
          </tr>`
        )
        .join("");
    }

    el.querySelector("#wiSubmit").onclick = () => runEval().catch((err) => showToast(err.message));
  }

  // 10. Compliance Monitor
  async function renderCompliance() {
    const data = await WF_API.compliance({
      from_date: state.compFrom,
      to_date: state.compTo,
      flag_type: state.compFlag,
      ward: state.compWard,
    });
    const wards = state.overview.wards || [];
    const sc = data.summary_counts || {};

    const el = document.getElementById("page-compliance");
    el.innerHTML = `
      <div class="toolbar">
        <div class="toolbar-item">
          <label>Date Comparison</label>
          <select id="cmpPair" class="select-ctrl">
            ${data.available_pairs
              .map((p) => {
                const v = `${p.from_date}|${p.to_date}`;
                const sel = p.from_date === state.compFrom && p.to_date === state.compTo ? "selected" : "";
                return `<option value="${v}" ${sel}>${p.from_date} → ${p.to_date}</option>`;
              })
              .join("")}
          </select>
        </div>
        <div class="toolbar-item">
          <label>Flag Category</label>
          <select id="cmpFlag" class="select-ctrl">
            <option value="All">All Flags</option>
            ${data.available_flags.map((f) => `<option value="${esc(f)}" ${f === state.compFlag ? "selected" : ""}>${esc(f)}</option>`).join("")}
          </select>
        </div>
        <div class="toolbar-item">
          <label>Ward</label>
          <select id="cmpWard" class="select-ctrl">
            <option value="All">All Wards</option>
            ${wards.map((w) => `<option value="${esc(w)}" ${w === state.compWard ? "selected" : ""}>${esc(w)}</option>`).join("")}
          </select>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card"><div class="kpi-label">Veg Loss + Expansion</div><div class="kpi-value" style="color:var(--red)">${sc["Vegetation Loss & Construction Expansion"] || 0}</div><div class="kpi-sub">High-priority field inspections</div></div>
        <div class="kpi-card"><div class="kpi-label">Construction Risk</div><div class="kpi-value" style="color:var(--orange)">${sc["Unapproved Construction Risk"] || 0}</div><div class="kpi-sub">Built-up / NDBI jump</div></div>
        <div class="kpi-card"><div class="kpi-label">Localized Heat Spikes</div><div class="kpi-value" style="color:var(--yellow)">${sc["Localized Heat Spike"] || 0}</div><div class="kpi-sub">ΔLST >= +2.2°C</div></div>
        <div class="kpi-card"><div class="kpi-label">Canopy / Cooling Gains</div><div class="kpi-value" style="color:var(--green)">${sc["Canopy / Cooling Gain"] || 0}</div><div class="kpi-sub">Verified NDVI improvement</div></div>
      </div>

      <div class="card">
        <div class="card-title" style="margin-bottom:8px">Change Detection Map (${esc(data.from_date)} → ${esc(data.to_date)})</div>
        <div id="compMapCanvas" class="map-box map-box-md"></div>
        <div id="compLegend" class="legend-bar"></div>
      </div>

      <div class="card">
        <div class="card-title" style="margin-bottom:8px">Flagged Change Events</div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Cell</th><th>Ward / Locality</th><th>ΔNDVI</th><th>ΔBuilt %</th><th>ΔLST</th><th>Flag</th><th>Recommended Audit</th></tr></thead>
            <tbody>
              ${data.items
                .slice(0, 60)
                .map(
                  (r) => `<tr>
                    <td class="mono">${esc(r.cell_id)}</td>
                    <td>${esc(r.locality_name)}<br><small style="color:var(--text-muted)">${esc(r.ward_name)}</small></td>
                    <td class="mono">${r.delta_ndvi >= 0 ? "+" : ""}${r.delta_ndvi}</td>
                    <td class="mono">${r.delta_built_pct >= 0 ? "+" : ""}${r.delta_built_pct}%</td>
                    <td class="mono">${r.delta_lst_c >= 0 ? "+" : ""}${r.delta_lst_c}°C</td>
                    <td>${sevBadge(r.severity)}<br><small>${esc(r.flag_type)}</small></td>
                    <td style="font-size:12px">${esc(r.recommended_check)}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>`;

    WF_MAPS.renderLayer("compMapCanvas", data.geojson, "compliance", null, "compLegend");

    el.querySelector("#cmpPair").onchange = (e) => {
      const [f, t] = e.target.value.split("|");
      state.compFrom = f;
      state.compTo = t;
      renderCompliance();
    };
    el.querySelector("#cmpFlag").onchange = (e) => { state.compFlag = e.target.value; renderCompliance(); };
    el.querySelector("#cmpWard").onchange = (e) => { state.compWard = e.target.value; renderCompliance(); };
  }

  // 11. Heat Alerts
  async function renderAlerts() {
    const data = await WF_API.alerts();
    const el = document.getElementById("page-alerts");
    el.innerHTML = `
      <div class="callout-warn">
        <strong>IMD / ERA5 Reference Benchmark (${esc(data.latest_date)}):</strong> Heat advisory trigger threshold = <strong>${data.imd_reference_threshold_c}°C</strong> reference air / peak urban surface stress.
      </div>

      <div class="grid-2">
        ${data.ward_alerts
          .map(
            (a) => `<div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
                <strong style="font-size:15px">${esc(a.ward_name)}</strong>
                ${sevBadge(a.severity)}
              </div>
              <div class="kv-grid">
                <div class="kv-item"><div class="kv-k">Peak Surface LST</div><div class="kv-v">${a.peak_lst_c}°C (Mean ${a.mean_lst_c}°C)</div></div>
                <div class="kv-item"><div class="kv-k">ERA5 / IMD Air</div><div class="kv-v">${a.peak_era5_c}°C / ${a.peak_imd_air_c}°C</div></div>
              </div>
              <div style="font-size:12px;color:var(--text-muted)"><strong>Red-Zone Cells:</strong> ${a.red_zone_cells} | <strong>Action Advisory:</strong> ${esc(a.advisory)}</div>
            </div>`
          )
          .join("")}
      </div>

      <div class="card">
        <div class="card-title" style="margin-bottom:8px">Seasonal Thermal Alert Trend (2023–2025)</div>
        <div class="chart-wrap"><canvas id="alertTrendChart"></canvas></div>
      </div>`;

    WF_CHARTS.renderSeasonalSeries("alertTrendChart", data.seasonal_timeline);
  }

  // 12. About & Limits
  async function renderAbout() {
    const lims = state.overview.limitations || [];
    const el = document.getElementById("page-about");
    el.innerHTML = `
      <div class="card">
        <div class="card-title">Project Overview &amp; Objectives</div>
        <p style="font-size:13px;color:var(--text-muted);margin-top:6px">
          The <strong>Whitefield Urban Heat Project</strong> uses multi-sensor satellite remote sensing, spatial statistics (Getis-Ord Gi*),
          spatial block cross-validated machine learning (XGBoost + SHAP), and BBMP/BDA-aligned screening rules to locate surface urban heat islands,
          explain their drivers, evaluate proposed projects prior to sanction, and monitor seasonal land-cover compliance across a 500 m × 500 m grid
          spanning <strong>77.70°E–77.78°E, 12.95°N–13.02°N</strong>.
        </p>
      </div>

      <div class="callout-warn">
        <strong>Limits to State Clearly</strong>
        <ul style="padding-left:18px;margin-top:6px;font-size:12.5px">
          ${lims.map((l) => `<li style="margin-bottom:4px">${esc(l)}</li>`).join("")}
        </ul>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-title" style="margin-bottom:8px">10-Step Pipeline Architecture</div>
          <ol style="padding-left:18px;font-size:12.5px;color:var(--text-muted);line-height:1.7">
            <li>Collect Landsat 8/9 thermal, Sentinel-2, OSM, WorldCover, SRTM, WorldPop &amp; VIIRS data</li>
            <li>Preprocess cloud masks, Band 10 LST, NDVI, NDBI, and NDWI</li>
            <li>Build the 500 m × 500 m UTM grid with zonal statistics</li>
            <li>Detect spatial hotspots &amp; cool sinks using PySAL Getis-Ord Gi* &amp; Moran's I</li>
            <li>Train &amp; compare Linear Regression, Decision Tree, Random Forest &amp; XGBoost (Spatial Block CV)</li>
            <li>Explain physical heat drivers globally and per cell using SHAP</li>
            <li>Validate satellite LST against ERA5-Land, MODIS MOD11A2 &amp; IMD/KSNDMC observations</li>
            <li>Compute priority scores and classify Red/Orange/Yellow/Green screening zones</li>
            <li>Store geospatial tables in PostGIS (or zero-config local SQLite) &amp; serve via FastAPI</li>
            <li>Deliver interactive maps, project screening, compliance &amp; PDF exports on Leaflet</li>
          </ol>
        </div>

        <div class="card">
          <div class="card-title" style="margin-bottom:8px">Data Sources &amp; Open Tools</div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Layer</th><th>Source</th><th>Purpose</th></tr></thead>
              <tbody>
                <tr><td>Landsat 8/9 Thermal</td><td>USGS / GEE</td><td>Land Surface Temperature (30m / 100m TIRS)</td></tr>
                <tr><td>Sentinel-2 MSI</td><td>ESA / GEE</td><td>10m NDVI, NDBI, NDWI</td></tr>
                <tr><td>Roads &amp; Lakes</td><td>OpenStreetMap</td><td>Road density, built-up %, water proximity</td></tr>
                <tr><td>Land Cover &amp; Terrain</td><td>WorldCover / SRTM / VIIRS</td><td>Land use, elevation, night lights, WorldPop</td></tr>
                <tr><td>Validation &amp; Weather</td><td>ERA5-Land / MODIS / IMD</td><td>LST validation &amp; heatwave alerts</td></tr>
                <tr><td>Stack</td><td>Python 3.12, PySAL, XGBoost, SHAP, PostGIS, FastAPI, Leaflet</td><td>Free, open, laptop-reproducible pipeline</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>`;
  }

  async function init() {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.onclick = () => navigate(btn.dataset.page);
    });
    document.getElementById("mobileMenuBtn").onclick = () => {
      document.getElementById("sidebar").classList.toggle("open");
    };

    const ov = await WF_API.overview();
    state.overview = ov;
    state.obsDate = ov.obs_date;
    WF_MAPS.setPlaces(ov.places || []);

    document.getElementById("provenanceBadge").textContent = ov.data_provenance;

    const seasonSel = document.getElementById("seasonSelect");
    seasonSel.innerHTML = ov.seasons
      .map((s) => `<option value="${esc(s.date)}" ${s.date === ov.obs_date ? "selected" : ""}>${esc(s.label)} (${esc(s.date)})</option>`)
      .join("");
    seasonSel.onchange = async (e) => {
      state.obsDate = e.target.value;
      state.gridGeojson = null;
      state.overview = await WF_API.overview(state.obsDate);
      await navigate(state.activePage);
    };

    const roleSel = document.getElementById("roleSelect");
    roleSel.onchange = (e) => changeRole(e.target.value);

    document.getElementById("btnExportCsv").onclick = () =>
      WF_API.downloadCsv({ obs_date: state.obsDate }).catch((err) => showToast(err.message));
    document.getElementById("btnExportGeojson").onclick = () =>
      WF_API.downloadGeojson({ obs_date: state.obsDate }).catch((err) => showToast(err.message));
    document.getElementById("btnExportPdf").onclick = () =>
      WF_API.downloadPdf({ obs_date: state.obsDate }).catch((err) => showToast(err.message));

    syncRoleUI();
    await navigate("overview");
  }

  document.addEventListener("DOMContentLoaded", () => {
    init().catch((err) => {
      document.getElementById("contentArea").innerHTML = `<div class="card"><h2>Startup Error</h2><p style="color:var(--red)">${esc(err.message)}</p></div>`;
    });
  });
})();
