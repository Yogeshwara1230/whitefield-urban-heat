/* Chart.js visualization builders with automatic instance cleanup */

window.WF_CHARTS = (function () {
  const registry = {};

  function mount(canvasId, config) {
    if (registry[canvasId]) {
      registry[canvasId].destroy();
    }
    const ctx = document.getElementById(canvasId);
    if (!ctx) return null;
    registry[canvasId] = new Chart(ctx, config);
    return registry[canvasId];
  }

  function renderLulcChart(canvasId, items) {
    return mount(canvasId, {
      type: "bar",
      data: {
        labels: items.map((d) => d.land_cover_class),
        datasets: [
          {
            label: "Mean LST (°C)",
            data: items.map((d) => d.mean_lst_c),
            backgroundColor: items.map((d) =>
              d.mean_lst_c >= 39 ? "#dc2626" : d.mean_lst_c >= 37 ? "#ea580c" : d.mean_lst_c >= 34.5 ? "#eab308" : "#16a34a"
            ),
            borderRadius: 6,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { x: { min: 25, title: { display: true, text: "Mean LST (°C)" } } },
      },
    });
  }

  function renderBufferChart(canvasId, items) {
    const valid = items.filter((d) => d.mean_lst_c !== null);
    return mount(canvasId, {
      type: "line",
      data: {
        labels: valid.map((d) => d.distance_band),
        datasets: [
          {
            label: "Mean LST (°C)",
            data: valid.map((d) => d.mean_lst_c),
            borderColor: "#0284c7",
            backgroundColor: "rgba(2, 132, 199, 0.14)",
            fill: true,
            tension: 0.3,
            pointRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { title: { display: true, text: "LST (°C)" } } },
      },
    });
  }

  function renderShapGlobal(canvasId, drivers) {
    return mount(canvasId, {
      type: "bar",
      data: {
        labels: drivers.map((d) => d.label),
        datasets: [
          {
            label: "Mean |SHAP| Impact (°C)",
            data: drivers.map((d) => d.mean_abs_shap_c),
            backgroundColor: drivers.map((d) =>
              d.direction.includes("Cooling") ? "#0ea5e9" : d.direction.includes("Baseline") ? "#64748b" : "#ef4444"
            ),
            borderRadius: 6,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { x: { title: { display: true, text: "Mean |SHAP| (°C)" } } },
      },
    });
  }

  function renderShapLocal(canvasId, attributions) {
    const filtered = attributions.filter((a) => a.feature_name !== "ambient_c");
    return mount(canvasId, {
      type: "bar",
      data: {
        labels: filtered.map((a) => a.feature_label),
        datasets: [
          {
            label: "Local SHAP (°C)",
            data: filtered.map((a) => a.shap_value),
            backgroundColor: filtered.map((a) => (a.shap_value >= 0 ? "#dc2626" : "#0284c7")),
            borderRadius: 5,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { x: { title: { display: true, text: "Contribution to LST vs Base (°C)" } } },
      },
    });
  }

  function renderModelComparison(canvasId, models) {
    return mount(canvasId, {
      type: "bar",
      data: {
        labels: models.map((m) => m.model_name),
        datasets: [
          { label: "MAE (°C)", data: models.map((m) => m.mae), backgroundColor: "#3b82f6", borderRadius: 5 },
          { label: "RMSE (°C)", data: models.map((m) => m.rmse), backgroundColor: "#f97316", borderRadius: 5 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, title: { display: true, text: "Error (°C)" } } },
      },
    });
  }

  function renderScatter(canvasId, points, xKey, yKey, xLabel, yLabel) {
    const vals = points.flatMap((p) => [p[xKey], p[yKey]]);
    const minV = Math.floor(Math.min(...vals) - 1);
    const maxV = Math.ceil(Math.max(...vals) + 1);
    return mount(canvasId, {
      type: "scatter",
      data: {
        datasets: [
          {
            label: "500m Cells",
            data: points.map((p) => ({ x: p[xKey], y: p[yKey], cell: p.cell_id })),
            backgroundColor: "rgba(37, 99, 235, 0.55)",
            pointRadius: 3.5,
          },
          {
            label: "1:1 Identity Line",
            type: "line",
            data: [{ x: minV, y: minV }, { x: maxV, y: maxV }],
            borderColor: "#dc2626",
            borderDash: [6, 4],
            pointRadius: 0,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { min: minV, max: maxV, title: { display: true, text: xLabel } },
          y: { min: minV, max: maxV, title: { display: true, text: yLabel } },
        },
      },
    });
  }

  function renderSeasonalSeries(canvasId, series) {
    return mount(canvasId, {
      type: "line",
      data: {
        labels: series.map((s) => s.season_label || s.obs_date),
        datasets: [
          { label: "Landsat Mean LST (°C)", data: series.map((s) => s.landsat_mean_c || s.max_lst_c), borderColor: "#dc2626", tension: 0.25 },
          { label: "MODIS Mean LST (°C)", data: series.map((s) => s.modis_mean_c), borderColor: "#f59e0b", tension: 0.25 },
          { label: "ERA5-Land Skin (°C)", data: series.map((s) => s.era5_mean_c || s.mean_era5_c), borderColor: "#2563eb", tension: 0.25 },
          { label: "IMD 2m Air (°C)", data: series.map((s) => s.imd_air_mean_c || s.mean_imd_air_c), borderColor: "#16a34a", tension: 0.25 },
        ].filter((ds) => ds.data.some((v) => v !== undefined)),
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { title: { display: true, text: "Temperature (°C)" } } },
      },
    });
  }

  return {
    renderLulcChart,
    renderBufferChart,
    renderShapGlobal,
    renderShapLocal,
    renderModelComparison,
    renderScatter,
    renderSeasonalSeries,
  };
})();
