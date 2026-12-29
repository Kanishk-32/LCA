function resolveApiBase() {
  const params = new URLSearchParams(window.location.search);
  const override = params.get("api") || window.localStorage.getItem("ecolens_api_base");
  if (override) return override.replace(/\/$/, "");
  if (["3000", "5173", "4173", "5500", "5501", "8080"].includes(window.location.port)) {
    return `${window.location.protocol}//${window.location.hostname}:8000`;
  }
  return "";
}

const API_BASE = resolveApiBase();

async function requestJson(path, options = {}) {
  const timeoutMs =
    options.timeoutMs ??
    (path.startsWith("/api/databases") || path.startsWith("/api/montecarlo") || path.startsWith("/api/sensitivity")
      ? 30000
      : 25000);
  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timer = controller ? window.setTimeout(() => controller.abort(), timeoutMs) : null;

  let response;
  try {
    const { headers: customHeaders, ...restOptions } = options;
    response = await fetch(`${API_BASE}${path}`, {
      ...restOptions,
      headers: { "Content-Type": "application/json", ...(customHeaders || {}) },
      ...(controller ? { signal: controller.signal } : {}),
    });
  } finally {
    if (timer !== null) window.clearTimeout(timer);
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : detail?.message || `Request failed (${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    error.payload = data;
    throw error;
  }
  return data;
}

export const api = {
  getLibrary(kind) {
    return requestJson(`/api/library/${encodeURIComponent(kind)}`);
  },
  getConfig() {
    return requestJson("/api/config");
  },
  getBlueprints() {
    return requestJson("/api/blueprints");
  },
  getBlueprint(id) {
    return requestJson(`/api/blueprints/${encodeURIComponent(id)}`);
  },
  getTemplates() {
    return requestJson("/api/templates");
  },
  getTemplate(id) {
    return requestJson(`/api/templates/${encodeURIComponent(id)}`);
  },
  checkDiagram(diagram) {
    return requestJson("/api/check", {
      method: "POST",
      body: JSON.stringify(diagram),
    });
  },
  calculate(diagram) {
    return requestJson("/api/calculate", {
      method: "POST",
      body: JSON.stringify(diagram),
    });
  },
  compare(baseline, alternative) {
    return requestJson("/api/compare", {
      method: "POST",
      body: JSON.stringify({ baseline, alternative }),
    });
  },
  getDatabases() {
    return requestJson("/api/databases");
  },
  searchDatabaseProcesses({ q = "", db_id = "", geography = "", category = "", limit = 40, offset = 0 } = {}) {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (db_id) params.set("db_id", db_id);
    if (geography) params.set("geography", geography);
    if (category) params.set("category", category);
    params.set("limit", String(limit));
    params.set("offset", String(offset));
    return requestJson(`/api/databases/processes?${params.toString()}`);
  },
  getDatabaseProcess(dbId, processId) {
    return requestJson(`/api/databases/processes/${encodeURIComponent(dbId)}/${encodeURIComponent(processId)}`);
  },
  calculateDatabaseProcess(payload) {
    return requestJson("/api/databases/calculate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  databaseProcessToDiagram(payload) {
    return requestJson("/api/databases/to-diagram", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  buildProviderSubdiagram(payload) {
    return requestJson("/api/databases/provider-subdiagram", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  getDatabaseCatalog() {
    return requestJson("/api/databases/catalog");
  },
  createCustomDatabaseProcess(payload) {
    return requestJson("/api/databases/processes", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  deleteCustomDatabaseProcess(dbId, processId) {
    return requestJson(`/api/databases/processes/${encodeURIComponent(dbId)}/${encodeURIComponent(processId)}`, {
      method: "DELETE",
    });
  },
  uploadDatabaseZip(payload) {
    return requestJson("/api/databases/upload", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  downloadDatabaseUrl(payload) {
    return requestJson("/api/databases/download-url", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  runSensitivity(diagram, paramNames = null, steps = null) {
    const body = { diagram, param_names: paramNames };
    if (steps != null) body.steps = steps;
    return requestJson("/api/sensitivity", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  runMonteCarlo(diagram, iterations = null, defaultSdPct = null) {
    const body = { diagram };
    if (iterations != null) body.iterations = iterations;
    if (defaultSdPct != null) body.default_sd_pct = defaultSdPct;
    return requestJson("/api/montecarlo", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  importActivityTable(payload) {
    return requestJson("/api/import", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  importParameters(payload) {
    return requestJson("/api/import/parameters", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  explainDiagram(diagram) {
    return requestJson("/api/explain", {
      method: "POST",
      body: JSON.stringify(diagram),
    });
  },
  missingFactors(diagram) {
    return requestJson("/api/missing-factors", {
      method: "POST",
      body: JSON.stringify(diagram),
    });
  },
  assessQuality(scores) {
    return requestJson("/api/quality", {
      method: "POST",
      body: JSON.stringify({ scores }),
    });
  },
  exportJsonLd(diagram) {
    return requestJson("/api/export/jsonld", {
      method: "POST",
      body: JSON.stringify(diagram),
    });
  },
  exportCsv(diagram, calculation) {
    return requestJson("/api/export/csv", {
      method: "POST",
      body: JSON.stringify({ diagram, calculation }),
    });
  },
  generateReport(diagram) {
    return requestJson("/api/report", {
      method: "POST",
      body: JSON.stringify(diagram),
    });
  },
  amortizeInfrastructure(payload) {
    return requestJson("/api/helpers/infrastructure-amortization", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  getGlossary() {
    return requestJson("/api/docs/glossary");
  },
};
