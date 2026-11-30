/* Centralized API client with active Role header (X-Role) & export helpers */

window.WF_API = (function () {
  let currentRole = localStorage.getItem("wf_role") || "government";

  function setRole(role) {
    currentRole = role;
    localStorage.setItem("wf_role", role);
  }

  function getRole() {
    return currentRole;
  }

  async function request(url, options = {}) {
    const headers = Object.assign(
      { "X-Role": currentRole },
      options.headers || {}
    );
    const resp = await fetch(url, Object.assign({}, options, { headers }));
    if (!resp.ok) {
      let msg = `HTTP ${resp.status}`;
      try {
        const body = await resp.json();
        msg = body.detail || msg;
      } catch (_) {}
      const err = new Error(msg);
      err.status = resp.status;
      throw err;
    }
    return resp.json();
  }

  function qs(params) {
    const sp = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "" && v !== "All") {
        sp.set(k, String(v));
      }
    });
    const str = sp.toString();
    return str ? `?${str}` : "";
  }

  async function downloadFile(url, filename) {
    const resp = await fetch(url, { headers: { "X-Role": currentRole } });
    if (!resp.ok) {
      let msg = `Download failed (${resp.status})`;
      try {
        const body = await resp.json();
        msg = body.detail || msg;
      } catch (_) {}
      throw new Error(msg);
    }
    const blob = await resp.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
  }

  return {
    setRole,
    getRole,
    overview: (obsDate) => request(`/overview${qs({ obs_date: obsDate })}`),
    grid: (params) => request(`/grid${qs(params)}`),
    hotspots: (params) => request(`/hotspots${qs(params)}`),
    shap: (cellId) => request(`/shap${qs({ cell_id: cellId })}`),
    models: () => request("/models"),
    priority: (params) => request(`/priority${qs(params)}`),
    zones: (obsDate) => request(`/zones${qs({ obs_date: obsDate })}`),
    whatif: (payload) =>
      request("/whatif", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    whatifHistory: () => request("/whatif/history"),
    compliance: (params) => request(`/compliance${qs(params)}`),
    alerts: (ward) => request(`/alerts${qs({ ward })}`),
    validation: () => request("/validation"),
    downloadCsv: (params) =>
      downloadFile(`/export/csv${qs(params)}`, `whitefield_heat_${params.obs_date || "latest"}.csv`),
    downloadGeojson: (params) =>
      downloadFile(`/export/geojson${qs(params)}`, `whitefield_heat_${params.obs_date || "latest"}.geojson`),
    downloadPdf: (params) =>
      downloadFile(`/export/report.pdf${qs(params)}`, `whitefield_committee_brief_${params.obs_date || "latest"}.pdf`),
  };
})();
