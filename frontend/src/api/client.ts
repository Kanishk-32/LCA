import type { AppConfig } from "./types";

export function resolveApiBase(): string {
  const params = new URLSearchParams(window.location.search);
  const override = params.get("api") || window.localStorage.getItem("ecolens_api_base");
  if (override) return override.replace(/\/$/, "");
  if (["3000", "5173", "4173", "5500", "5501", "8080"].includes(window.location.port)) {
    return `${window.location.protocol}//${window.location.hostname}:8000`;
  }
  return "";
}

export async function requestJson<T>(path: string, init?: RequestInit & { timeoutMs?: number }): Promise<T> {
  const base = resolveApiBase();
  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timer = controller ? window.setTimeout(() => controller.abort(), init?.timeoutMs ?? 28000) : null;
  try {
    const res = await fetch(`${base}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
      ...(controller ? { signal: controller.signal } : {}),
    });
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      const detail = (data as { detail?: string | { message?: string } } | null)?.detail;
      const msg = typeof detail === "string" ? detail : detail?.message || `Request failed (${res.status})`;
      throw new Error(msg);
    }
    return data as T;
  } finally {
    if (timer !== null) window.clearTimeout(timer);
  }
}

export function fetchAppConfig(): Promise<AppConfig> {
  return requestJson<AppConfig>("/api/config");
}
