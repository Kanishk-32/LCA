export function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function slugifyId(text, prefix = "node") {
  const base = String(text || prefix)
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return base || prefix;
}

export function uniqueId(base, existingIds) {
  const clean = slugifyId(base);
  if (!existingIds.has(clean)) return clean;
  let counter = 2;
  while (existingIds.has(`${clean}_${counter}`)) counter += 1;
  return `${clean}_${counter}`;
}

export function formatNumber(value, decimals = 2) {
  const num = Number(value);
  if (!Number.isFinite(num)) return "0";
  if (Math.abs(num) >= 1000 || (Math.abs(num) > 0 && Math.abs(num) < 0.01)) {
    return num.toLocaleString(undefined, { maximumSignificantDigits: 4 });
  }
  return num.toLocaleString(undefined, { maximumFractionDigits: decimals });
}

export function showToast(message, durationMs = 2600) {
  let container = document.getElementById("toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "toast-container";
    container.className = "toast-container";
    document.body.appendChild(container);
  }
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  container.appendChild(el);
  window.setTimeout(() => el.remove(), durationMs);
}

export function isValidDiagramShape(parsed) {
  return Boolean(
    parsed &&
      typeof parsed === "object" &&
      parsed.project &&
      typeof parsed.project === "object" &&
      parsed.project.functional_unit &&
      typeof parsed.project.functional_unit.node === "string" &&
      Array.isArray(parsed.nodes) &&
      Array.isArray(parsed.edges)
  );
}

export function arrayBufferToBase64(buf) {
  const bytes = new Uint8Array(buf);
  const chunks = [];
  for (let i = 0; i < bytes.length; i += 0x8000) {
    chunks.push(String.fromCharCode(...bytes.subarray(i, i + 0x8000)));
  }
  return btoa(chunks.join(""));
}

export function downloadTextFile(filename, content, mimeType = "application/json") {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function debounce(fn, delayMs = 350) {
  let timer = null;
  return (...args) => {
    window.clearTimeout(timer);
    timer = window.setTimeout(() => fn(...args), delayMs);
  };
}
