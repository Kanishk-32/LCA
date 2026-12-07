import { api } from "./api.js?v=20261206";
import { store } from "./state.js?v=20261206";
import { escapeHtml, formatNumber } from "./utils.js?v=20261206";

function renderMatrixTable(title, rowLabels, colLabels, rows, digits = 4) {
  if (!rowLabels.length || !colLabels.length) {
    return `<div class="card"><div class="panel-title">${escapeHtml(title)}</div><p style="font-size:0.82rem;color:var(--text-secondary);">Empty matrix.</p></div>`;
  }
  return `
    <div class="card">
      <div class="panel-title" style="margin-bottom:8px;">${escapeHtml(title)}</div>
      <div style="overflow-x:auto;">
        <table class="db-table">
          <thead>
            <tr>
              <th>Row \\ Process</th>
              ${colLabels.map((c) => `<th style="text-align:right;">${escapeHtml(c)}</th>`).join("")}
            </tr>
          </thead>
          <tbody>
            ${rowLabels
              .map(
                (rl, rIdx) => `
              <tr>
                <td style="font-weight:600;white-space:nowrap;">${escapeHtml(rl)}</td>
                ${(rows[rIdx] || [])
                  .map(
                    (val) =>
                      `<td class="mono" style="text-align:right;${Math.abs(val) < 1e-12 ? "color:var(--text-muted);" : "font-weight:600;"}">${formatNumber(val, digits)}</td>`
                  )
                  .join("")}
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

export async function renderExplainView(container) {
  const activeDiag = store.getActiveDiagramForApi();
  if (!activeDiag) return;
  container.innerHTML = `<div class="card" style="font-size:0.84rem;color:var(--text-secondary);">Computing exact matrix trace &amp; characterization completeness...</div>`;

  try {
    const [ex, mf] = await Promise.all([
      api.explainDiagram(activeDiag),
      api.missingFactors(activeDiag),
    ]);

    const completenessColor = mf.missing_count === 0 ? "var(--ok)" : "var(--warn)";
    container.innerHTML = `
      <div class="card">
        <div class="panel-title" style="margin-bottom:8px;">Calculation Equations (${escapeHtml(ex.method_name)})</div>
        <div style="display:grid;gap:6px;">
          ${(ex.equations || [])
            .map(
              (eq) =>
                `<div class="mono" style="padding:7px 10px;border-radius:var(--radius-sm);background:var(--bg-subtle);border:1px solid var(--border);font-size:0.8rem;">${escapeHtml(eq)}</div>`
            )
            .join("")}
        </div>
      </div>

      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
          <div class="panel-title">Characterization Completeness (Missing Factors Report)</div>
          <span class="badge" style="color:${completenessColor};">
            ${mf.characterized_count}/${mf.total_biosphere_flows} characterized (${mf.completeness_pct}%)
          </span>
        </div>
        ${
          mf.missing_flows?.length
            ? `
          <div style="overflow-x:auto;">
            <table class="db-table">
              <thead>
                <tr>
                  <th>Flow</th>
                  <th style="text-align:right;">Total LCI Amount</th>
                  <th>Affected Steps</th>
                  <th>Note</th>
                </tr>
              </thead>
              <tbody>
                ${mf.missing_flows
                  .map(
                    (m) => `
                  <tr>
                    <td><strong>${escapeHtml(m.flow_name)}</strong> <span class="mono" style="color:var(--text-muted);">(${escapeHtml(m.flow_id)})</span></td>
                    <td class="mono" style="text-align:right;">${formatNumber(m.amount)} ${escapeHtml(m.unit)}</td>
                    <td style="font-size:0.78rem;">${escapeHtml((m.source_nodes || []).join(", ") || "—")}</td>
                    <td style="font-size:0.78rem;color:var(--text-secondary);">${escapeHtml(m.reason)}</td>
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        `
            : `<p style="margin:0;font-size:0.84rem;color:var(--ok);">Every biosphere flow in this model has a non-zero characterization factor in ${escapeHtml(ex.method_name)}.</p>`
        }
      </div>

      <div class="card">
        <div class="panel-title" style="margin-bottom:8px;">Demand Vector (f), Scaling Vector (s = A⁻¹f), and Box Impact (h_j)</div>
        <div style="overflow-x:auto;">
          <table class="db-table">
            <thead>
              <tr>
                <th>Process</th>
                <th>Unit</th>
                <th style="text-align:right;">f (demand)</th>
                <th style="text-align:right;">s (scaling)</th>
                <th style="text-align:right;">Impact (${escapeHtml(ex.impact_unit)})</th>
              </tr>
            </thead>
            <tbody>
              ${ex.process_ids
                .map(
                  (pid, idx) => `
                <tr>
                  <td><strong>${escapeHtml(ex.process_names[idx])}</strong> <span class="mono" style="color:var(--text-muted);">(${escapeHtml(pid)})</span></td>
                  <td class="mono">${escapeHtml(ex.process_units[idx])}</td>
                  <td class="mono" style="text-align:right;">${formatNumber(ex.f_vector[idx])}</td>
                  <td class="mono" style="text-align:right;">${formatNumber(ex.s_vector[idx], 5)}</td>
                  <td class="mono" style="text-align:right;">${formatNumber(ex.box_impacts?.[pid] ?? 0)}</td>
                </tr>
              `
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      ${renderMatrixTable("Technosphere Matrix A (outputs +, inputs −)", ex.process_names, ex.process_names, ex.A_matrix)}
      ${renderMatrixTable(
        "Biosphere Matrix B (elementary flows per step)",
        ex.biosphere_flows.map((f, idx) => `${f} (${ex.biosphere_units[idx]})`),
        ex.process_names,
        ex.B_matrix
      )}
    `;
  } catch (err) {
    container.innerHTML = `<div class="card" style="color:var(--err);">${escapeHtml(err.message)}</div>`;
  }
}
