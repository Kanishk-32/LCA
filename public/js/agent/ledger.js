import { escapeHtml } from "../utils.js?v=20261206";

export function renderAssumptionLedger(session) {
  if (!session) return "";
  const assumptions = session.assumptions || [];
  const logs = session.log || [];
  const dbCands = session.data_mode === "hybrid" ? session.db_candidates || [] : [];

  if (!assumptions.length && !logs.length && !dbCands.length) return "";

  return `
    <details class="agent-card" id="agent-ledger-card">
      <summary class="agent-card-title" style="cursor:pointer;">
        <span>Assumptions & Trace (${assumptions.length} logged)</span>
        <span class="agent-stage-tag">${escapeHtml(session.data_mode === "no_database" ? "No DB" : "Hybrid")}</span>
      </summary>
      ${
        assumptions.length
          ? `<div style="display:flex;flex-direction:column;gap:5px;margin-top:6px;">
              ${assumptions
                .map(
                  (a) => `
                <div style="font-size:0.71rem;padding:5px 7px;border-radius:6px;background:var(--bg-subtle);border:1px solid var(--border);">
                  <div style="display:flex;justify-content:space-between;gap:6px;font-weight:600;">
                    <span>${escapeHtml(a.id)}: ${escapeHtml(String(a.value))}${a.unit ? ` ${escapeHtml(a.unit)}` : ""}</span>
                    <span class="agent-stage-tag">${escapeHtml(a.effect)}</span>
                  </div>
                  <div style="color:var(--text-secondary);margin-top:2px;">${escapeHtml(a.source)}</div>
                </div>`
                )
                .join("")}
            </div>`
          : `<div style="font-size:0.72rem;color:var(--text-secondary);">All active inputs supplied directly by user.</div>`
      }
      ${
        dbCands.length
          ? `<div style="margin-top:6px;border-top:1px dashed var(--border);padding-top:6px;">
              <div style="font-size:0.68rem;font-weight:700;color:var(--text-muted);text-transform:uppercase;margin-bottom:4px;">Database Candidates (${dbCands.length})</div>
              ${dbCands
                .slice(0, 4)
                .map(
                  (c) => `<div style="font-size:0.69rem;color:var(--text-secondary);margin-bottom:2px;">• <strong>${escapeHtml(c.name)}</strong> (${escapeHtml(c.db_id)}, ${escapeHtml(c.unit)}, score ${Math.round((c.score || 0) * 100)}%)</div>`
                )
                .join("")}
            </div>`
          : ""
      }
      ${
        logs.length
          ? `<div style="margin-top:6px;border-top:1px dashed var(--border);padding-top:6px;">
              <div style="font-size:0.68rem;font-weight:700;color:var(--text-muted);text-transform:uppercase;margin-bottom:4px;">How I built this</div>
              ${logs
                .slice(-5)
                .map(
                  (l) => `<div style="font-size:0.69rem;color:var(--text-secondary);margin-bottom:2px;">• <strong>${escapeHtml(l.step)}</strong>: ${escapeHtml(l.summary)}</div>`
                )
                .join("")}
            </div>`
          : ""
      }
    </details>`;
}
