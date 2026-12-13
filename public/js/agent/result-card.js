import { escapeHtml, formatNumber } from "../utils.js?v=20261206";

export function renderResultCard(session, qa, explanation, { onModifyStructure, onRecheckCanvas, onCloneScenario } = {}) {
  if (!qa && !explanation) return "";

  const grade = qa?.grade || explanation?.grade || "C";
  const gates = qa?.gates || [];
  const hotspots = explanation?.hotspots || [];
  const whatIfs = explanation?.what_ifs || [];

  return `
    <div class="agent-card" id="agent-result-card">
      <div class="agent-card-title">
        <span>Verification & Summary</span>
        <span id="agent-result-grade" class="agent-grade-badge agent-grade-${escapeHtml(grade)}">Grade ${escapeHtml(grade)}</span>
      </div>
      ${
        explanation
          ? `
          <div style="font-size:0.78rem;line-height:1.45;color:var(--text-primary);">${escapeHtml(explanation.headline)}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
            <div style="padding:7px 8px;border-radius:7px;background:var(--bg-subtle);border:1px solid var(--border);">
              <div style="font-size:0.66rem;color:var(--text-muted);text-transform:uppercase;">Total Impact</div>
              <div class="mono" style="font-size:0.84rem;font-weight:700;">${formatNumber(explanation.total_impact)} ${escapeHtml(explanation.impact_unit)}</div>
            </div>
            <div style="padding:7px 8px;border-radius:7px;background:var(--bg-subtle);border:1px solid var(--border);">
              <div style="font-size:0.66rem;color:var(--text-muted);text-transform:uppercase;">Per Unit FU</div>
              <div class="mono" style="font-size:0.84rem;font-weight:700;">${formatNumber(explanation.impact_per_unit)} ${escapeHtml(explanation.impact_unit)}</div>
            </div>
          </div>`
          : ""
      }
      ${
        hotspots.length
          ? `<div style="display:flex;flex-direction:column;gap:4px;">
              <div style="font-size:0.68rem;font-weight:700;color:var(--text-muted);text-transform:uppercase;">Top Hotspots</div>
              ${hotspots
                .slice(0, 3)
                .map(
                  (h) => `
                  <div style="display:flex;justify-content:space-between;font-size:0.72rem;padding:4px 6px;border-radius:5px;background:var(--bg-subtle);">
                    <span>${escapeHtml(h.node_name)}</span>
                    <span class="mono">${escapeHtml(String(h.share_pct))}%</span>
                  </div>`
                )
                .join("")}
            </div>`
          : ""
      }
      ${
        gates.length
          ? `<details style="margin-top:2px;">
              <summary style="font-size:0.72rem;color:var(--text-secondary);cursor:pointer;">QA Gates (${gates.filter((g) => g.status === "pass").length}/${gates.length} pass)</summary>
              <div class="agent-gate-grid" style="margin-top:6px;">
                ${gates
                  .map(
                    (g) => `
                    <div class="agent-gate-pill status-${escapeHtml(g.status)}" title="${escapeHtml(g.message)}">
                      <span>${escapeHtml(g.id)}</span>
                      <strong>${escapeHtml(g.status.toUpperCase())}</strong>
                    </div>`
                  )
                  .join("")}
              </div>
            </details>`
          : ""
      }
      ${
        whatIfs.length
          ? `<div style="font-size:0.71rem;color:var(--text-secondary);border-top:1px dashed var(--border);padding-top:6px;">
              <strong>Next actions:</strong> ${escapeHtml(whatIfs[0])}
            </div>`
          : ""
      }
      <div class="agent-chip-row" style="padding-top:4px;border-top:1px solid var(--border);">
        <button class="agent-chip" type="button" data-agent-mod="add_credit">+ Recycling Credit</button>
        <button class="agent-chip" type="button" data-agent-mod="strip_db_links">No Database Links</button>
        <button class="agent-chip" type="button" id="agent-recheck-canvas">Re-verify Canvas</button>
        <button class="agent-chip" type="button" id="agent-clone-scenario">Save Baseline (${session?.scenarios?.length || 0})</button>
      </div>
    </div>`;
}
