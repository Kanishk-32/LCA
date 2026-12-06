import { api } from "./api.js?v=20261206";
import { escapeHtml } from "./utils.js?v=20261206";

export function renderProvenanceStampBanner(stamp) {
  if (!stamp) return "";
  const shortHash = (stamp.project_hash || "").slice(0, 12);
  const dtSummary = Object.entries(stamp.data_type_breakdown || {})
    .map(([k, v]) => `${k.replace(/_/g, " ")}: ${v}`)
    .join(" · ");

  return `
    <div class="card" style="padding: 10px 14px; background: var(--bg-subtle); font-size: 0.78rem; color: var(--text-secondary); display: grid; gap: 4px;">
      <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;">
        <span><strong>Reproducibility Stamp:</strong> Engine <code class="mono">${escapeHtml(stamp.engine_version)}</code> · Method <code>${escapeHtml(stamp.method_id)}</code> · Data <code>${escapeHtml(stamp.data_version)}</code> · Hash <code class="mono">${escapeHtml(shortHash)}</code></span>
        <span class="mono">${escapeHtml(stamp.calculated_at_utc || "")}</span>
      </div>
      ${stamp.method_source ? `<div><strong>Method Source:</strong> ${escapeHtml(stamp.method_source)}</div>` : ""}
      ${dtSummary ? `<div><strong>Flow Data Types:</strong> ${escapeHtml(dtSummary)}</div>` : ""}
      <div style="color:var(--text-muted);font-style:italic;">${escapeHtml(stamp.disclaimer || "")}</div>
    </div>
  `;
}

export async function openGlossaryModal() {
  document.getElementById("glossary-modal-backdrop")?.remove();
  const backdrop = document.createElement("div");
  backdrop.id = "glossary-modal-backdrop";
  backdrop.className = "modal-backdrop";
  backdrop.innerHTML = `
    <div class="modal-card db-modal-card" style="height:min(78vh,680px);width:min(860px,94vw);" role="dialog" aria-modal="true" aria-label="EcoLens LCA Glossary">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">
        <div>
          <span class="badge">Reference Documentation</span>
          <h3 style="margin:6px 0 2px;">LCA Glossary &amp; Concepts</h3>
        </div>
        <button class="btn btn-sm btn-ghost" id="glossary-close" type="button">✕</button>
      </div>
      <div id="glossary-body" style="flex:1;overflow-y:auto;">
        <p style="font-size:0.84rem;color:var(--text-secondary);">Loading glossary...</p>
      </div>
    </div>
  `;
  document.body.appendChild(backdrop);

  const close = () => backdrop.remove();
  backdrop.querySelector("#glossary-close")?.addEventListener("click", close);
  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) close();
  });

  const bodyEl = backdrop.querySelector("#glossary-body");
  try {
    const terms = await api.getGlossary();
    bodyEl.innerHTML = `
      <div class="db-table-wrap">
        <table class="db-table">
          <thead>
            <tr>
              <th>Term</th>
              <th>Meaning</th>
              <th>EcoLens Mapping</th>
            </tr>
          </thead>
          <tbody>
            ${terms
              .map(
                (t) => `
              <tr>
                <td><strong>${escapeHtml(t.term)}</strong></td>
                <td>${escapeHtml(t.meaning)}</td>
                <td style="color:var(--text-secondary);">${escapeHtml(t.mapping)}</td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;
  } catch (err) {
    bodyEl.innerHTML = `<div style="color:var(--err);">${escapeHtml(err.message)}</div>`;
  }
}
