import { escapeHtml, formatNumber } from "../utils.js?v=20261206";

export function renderResultCard(session, qa, explanation) {
  if (!qa && !explanation) return "";

  const grade = qa?.grade || explanation?.grade || "C";
  const gates = qa?.gates || [];
  const stageBreakdown = explanation?.stage_breakdown || explanation?.hotspots || [];
  const scopes = (explanation?.scopes || []).filter((s) => Number(s.impact) !== 0 || Number(s.share_pct) !== 0);
  const categories = explanation?.category_impacts || [];
  const uncert = explanation?.uncertainty || null;
  const dbRef = explanation?.db_reference || null;
  const sectorBench = explanation?.sector_benchmark || null;
  const invFlows = explanation?.inventory_flows || [];
  const provCounts = explanation?.provenance_summary?.counts || null;
  const whatIfs = explanation?.what_ifs || [];
  const impactUnit = explanation?.impact_unit || "kg CO2 eq";

  return `
    <div class="agent-card" id="agent-result-card">
      <div class="agent-card-title">
        <span>Detailed LCA Output</span>
        <div style="display:flex;gap:4px;align-items:center;">
          ${Number(session?.llm_usage?.total_tokens || 0) > 0 ? `<span class="agent-stage-tag" title="Optional Tier-2 LLM used for stage plan">Tier-2 ${escapeHtml(String(session.llm_usage.total_tokens))}t</span>` : ""}
          <span id="agent-result-grade" class="agent-grade-badge agent-grade-${escapeHtml(grade)}">Grade ${escapeHtml(grade)}</span>
        </div>
      </div>
      ${
        explanation
          ? `
          <div style="font-size:0.78rem;line-height:1.45;color:var(--text-primary);">${escapeHtml(explanation.headline)}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
            <div class="agent-kpi-box">
              <div class="agent-kpi-label">Total Impact</div>
              <div class="mono agent-kpi-val">${formatNumber(explanation.total_impact)} ${escapeHtml(impactUnit)}</div>
            </div>
            <div class="agent-kpi-box">
              <div class="agent-kpi-label">Per Unit FU</div>
              <div class="mono agent-kpi-val">${formatNumber(explanation.impact_per_unit)} ${escapeHtml(impactUnit)}</div>
            </div>
          </div>
          ${
            uncert
              ? `<div class="agent-kpi-box">
                  <div class="agent-kpi-label">Monte Carlo 90% Interval (CV ${escapeHtml(String(uncert.cv_pct))}%)</div>
                  <div class="mono" style="font-size:0.74rem;font-weight:600;">${formatNumber(uncert.p5)} – ${formatNumber(uncert.p95)} ${escapeHtml(impactUnit)} (mean ${formatNumber(uncert.mean)})</div>
                </div>`
              : ""
          }`
          : ""
      }
      ${
        scopes.length
          ? `<div class="agent-sub-section">
              <div class="agent-sub-heading">GHG Scope 1 / 2 / 3 Split</div>
              ${scopes
                .map(
                  (s) => `
                  <div class="agent-scope-row">
                    <div style="display:flex;justify-content:space-between;font-size:0.71rem;">
                      <span>${escapeHtml(s.label)}</span>
                      <span class="mono">${formatNumber(s.impact)} ${escapeHtml(impactUnit)} (${escapeHtml(String(s.share_pct))}%)</span>
                    </div>
                    <div class="agent-scope-track">
                      <div class="agent-scope-fill" style="width:${Math.max(2, Math.min(100, Math.abs(Number(s.share_pct) || 0)))}%;"></div>
                    </div>
                  </div>`
                )
                .join("")}
            </div>`
          : ""
      }
      ${
        stageBreakdown.length
          ? `<div class="agent-sub-section">
              <div class="agent-sub-heading">Stage &amp; Flow Breakdown</div>
              ${stageBreakdown
                .slice(0, 6)
                .map((st, idx) => {
                  const flows = st.top_flows || [];
                  return `
                  <details class="agent-stage-detail" ${idx < 2 ? "open" : ""}>
                    <summary class="agent-stage-summary">
                      <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(st.node_name)}</span>
                      <span class="mono" style="white-space:nowrap;">${formatNumber(st.impact)} (${escapeHtml(String(st.share_pct))}%)</span>
                    </summary>
                    ${
                      flows.length
                        ? `<div class="agent-stage-flows">
                            ${flows
                              .map(
                                (f) => `
                                <div class="agent-flow-line">
                                  <span>${escapeHtml(f.flow)}: <strong class="mono">${formatNumber(f.amount)} ${escapeHtml(f.unit)}</strong>${f.avoided ? " (credit)" : ""}</span>
                                  <span style="color:var(--text-muted);">${escapeHtml(f.source || f.data_type)}</span>
                                </div>`
                              )
                              .join("")}
                          </div>`
                        : `<div class="agent-stage-flows"><span style="color:var(--text-muted);">Scope: ${escapeHtml(st.ghg_scope || "scope_1")}</span></div>`
                    }
                  </details>`;
                })
                .join("")}
            </div>`
          : ""
      }
      ${
        dbRef
          ? `<div class="agent-kpi-box">
              <div class="agent-kpi-label">Database Anchor (${escapeHtml(dbRef.db_id)})</div>
              <div style="font-size:0.72rem;font-weight:600;">${escapeHtml(dbRef.name)} (${escapeHtml(dbRef.geography || "GLO")}, ${escapeHtml(dbRef.unit)})</div>
              ${
                dbRef.xcheck
                  ? `<div style="font-size:0.69rem;color:var(--text-secondary);margin-top:2px;">DB Solve (${escapeHtml(dbRef.xcheck.method || "EF v3.1")}): ${formatNumber(dbRef.xcheck.db_value)} kg CO2e/unit (${escapeHtml(String(dbRef.xcheck.delta_pct))}% delta)</div>`
                  : ""
              }
            </div>`
          : ""
      }
      ${
        sectorBench
          ? `<div class="agent-kpi-box">
              <div class="agent-kpi-label">Empirical Sector Benchmark (${escapeHtml(sectorBench.method)}, n=${escapeHtml(String(sectorBench.sample_count))})</div>
              <div class="mono" style="font-size:0.71rem;">IQR p25–p75: ${formatNumber(sectorBench.p25_kg_co2e)} – ${formatNumber(sectorBench.p75_kg_co2e)} kg CO2e/unit (median ${formatNumber(sectorBench.median_kg_co2e)})</div>
            </div>`
          : ""
      }
      ${
        invFlows.length
          ? `<details style="margin-top:2px;">
              <summary style="font-size:0.72rem;color:var(--text-secondary);cursor:pointer;">Inventory Flow Audit (${invFlows.length} flows${provCounts ? ` · ${provCounts.measured || 0} measured, ${provCounts.calculated || 0} calc, ${provCounts.estimated || 0} est` : ""})</summary>
              <div style="display:flex;flex-direction:column;gap:4px;margin-top:6px;">
                ${invFlows
                  .map(
                    (f) => `
                    <div class="agent-stage-flows" style="border-top:none;background:var(--bg-subtle);padding:5px 6px;border-radius:5px;">
                      <div style="display:flex;justify-content:space-between;gap:6px;font-weight:600;">
                        <span>${escapeHtml(f.flow)} (${escapeHtml(f.data_type || "est")})</span>
                        <span class="mono">${formatNumber(f.amount)} ${escapeHtml(f.unit)} · ${formatNumber(f.impact)} ${escapeHtml(impactUnit)}</span>
                      </div>
                      <div style="color:var(--text-muted);">${escapeHtml(f.from)} → ${escapeHtml(f.to)}${f.source ? ` · ${escapeHtml(f.source)}` : ""}</div>
                    </div>`
                  )
                  .join("")}
              </div>
            </details>`
          : ""
      }
      ${
        categories.length
          ? `<details style="margin-top:2px;">
              <summary style="font-size:0.72rem;color:var(--text-secondary);cursor:pointer;">Multi-Category Impact Profile (${categories.length} indicators)</summary>
              <div style="display:flex;flex-direction:column;gap:3px;margin-top:6px;">
                ${categories
                  .map(
                    (c) => `
                    <div style="display:flex;justify-content:space-between;gap:6px;font-size:0.7rem;padding:4px 6px;border-radius:5px;background:var(--bg-subtle);">
                      <span>${escapeHtml(c.category)}</span>
                      <span class="mono">${formatNumber(c.impact)} ${escapeHtml(c.unit)}</span>
                    </div>`
                  )
                  .join("")}
              </div>
            </details>`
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
          ? `<div class="agent-sub-section" style="border-top:1px dashed var(--border);padding-top:6px;">
              <div class="agent-sub-heading">Recommended Actions</div>
              <ul style="margin:0;padding-left:15px;display:flex;flex-direction:column;gap:3px;font-size:0.71rem;color:var(--text-secondary);">
                ${whatIfs.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}
              </ul>
            </div>`
          : ""
      }
      <div class="agent-chip-row" style="padding-top:4px;border-top:1px solid var(--border);">
        <button class="agent-chip" type="button" data-agent-mod="add_credit">+ Recycling Credit</button>
        ${session?.data_mode === "no_database" ? "" : `<button class="agent-chip" type="button" data-agent-mod="strip_db_links">No Database Links</button>`}
        <button class="agent-chip" type="button" id="agent-recheck-canvas">Re-verify Canvas</button>
        <button class="agent-chip" type="button" id="agent-clone-scenario">Save Baseline (${session?.scenarios?.length || 0})</button>
      </div>
    </div>`;
}
