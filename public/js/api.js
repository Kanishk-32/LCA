function resolveApiBase() {
  const params = new URLSearchParams(window.location.search);
  const override = params.get("api") || window.localStorage.getItem("ecolens_api_base");
  if (override) return override.replace(/\/$/, "");
  if (window.location.port === "3000") {
    return `${window.location.protocol}//${window.location.hostname}:8000`;
  }
  return "";
}

const API_BASE = resolveApiBase();

async function requestJson(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });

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
};
