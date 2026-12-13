function resolveApiBase() {
  const params = new URLSearchParams(window.location.search);
  const override = params.get("api") || window.localStorage.getItem("ecolens_api_base");
  if (override) return override.replace(/\/$/, "");
  if (["3000", "5173", "5500", "5501", "8080"].includes(window.location.port)) {
    return `${window.location.protocol}//${window.location.hostname}:8000`;
  }
  return "";
}

const API_BASE = resolveApiBase();

async function requestAgentJson(path, options = {}) {
  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timer = controller ? window.setTimeout(() => controller.abort(), options.timeoutMs ?? 28000) : null;
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...(controller ? { signal: controller.signal } : {}),
    });
  } finally {
    if (timer !== null) window.clearTimeout(timer);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    const msg = typeof detail === "string" ? detail : detail?.message || `Agent request failed (${response.status})`;
    const err = new Error(msg);
    err.status = response.status;
    err.payload = data;
    throw err;
  }
  return data;
}

export const agentApi = {
  status() {
    return requestAgentJson("/api/agent/status");
  },
  suggest(prompt, dataMode = "hybrid") {
    return requestAgentJson("/api/agent/suggest", {
      method: "POST",
      body: JSON.stringify({ prompt, data_mode: dataMode }),
    });
  },
  turn(payload) {
    return requestAgentJson("/api/agent/turn", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  explain(diagram, session = null) {
    return requestAgentJson("/api/agent/explain", {
      method: "POST",
      body: JSON.stringify({ diagram, session }),
    });
  },
};
