import { api } from "../api.js?v=20261206";
import { renderExplainView } from "../explain.js?v=20261206";
import { renderProvenanceStampBanner } from "../provenance.js?v=20261206";
import { buildMarkdownReport, exportMarkdownReport } from "../report.js?v=20261206";
import { store } from "../state.js?v=20261206";
import { downloadTextFile, escapeHtml, formatNumber, showToast, slugifyId } from "../utils.js?v=20261206";
import { renderCompareView } from "./compare.js?v=20261206";
import { renderHotspots } from "./hotspots.js?v=20261206";
import { renderLevel2View } from "./level2.js?v=20261206";
import { renderSankey } from "./sankey.js?v=20261206";

let reportFetchSeq = 0;

function renderReportTab(container) {
  if (!store.calculation) {
    container.innerHTML = `<div class="card">Run <strong>Calculate</strong> first to generate a report.</div>`;
    return;
  }

  const rootDiag = store.getActiveDiagramForApi();
  const md = buildMarkdownReport(rootDiag, store.calculation, store.comparison);
  const stampBanner = renderProvenanceStampBanner(store.calculation.stamp);
  container.innerHTML = `
    ${stampBanner}
    <div class="card" style="display: grid; gap: 12px;">
      <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px;" class="no-print">
        <div>
          <strong>Export LCA Report &amp; Open Formats</strong>
          <div style="font-size: 0.82rem; color: var(--text-secondary);">
            Includes functional unit, GHG Scopes, hotspots, scaled flows, version stamp, and ISO checklist.
          </div>
        </div>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <button class="btn btn-sm" id="btn-export-csv" type="button">Export Results CSV</button>
          <button class="btn btn-sm" id="btn-export-jsonld" type="button">Export openLCA JSON-LD</button>
          <button class="btn btn-sm btn-primary" id="btn-export-md" type="button">Download Markdown (.md)</button>
          <button class="btn btn-sm" id="btn-print-pdf" type="button">Print / Save PDF</button>
        </div>
      </div>
      <div id="report-checklist-host"></div>
      <pre id="report-md-preview" style="white-space: pre-wrap; margin: 0; font-family: var(--font-mono); font-size: 0.78rem; padding: 14px; background: var(--bg-subtle); border: 1px solid var(--border); border-radius: var(--radius-sm); overflow-x: auto;">${escapeHtml(md)}</pre>
    </div>
  `;

  let latestReportPayload = null;
  const seq = ++reportFetchSeq;
  api.generateReport(rootDiag)
    .then((rep) => {
      if (seq !== reportFetchSeq) return;
      latestReportPayload = rep;
      const list = rep.interpretation_checklist || [];
      const isoList = rep.iso_compliance || [];
      const sections = rep.report_sections || [];
      const clHost = container.querySelector("#report-checklist-host");
      const previewEl = container.querySelector("#report-md-preview");
      if (clHost && (list.length || isoList.length || sections.length)) {
        const renderItem = (item) => `
          <div style="display:flex;justify-content:space-between;gap:8px;padding:6px 10px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--bg-subtle);font-size:0.8rem;">
            <span><strong style="color:${item.status ? "var(--ok)" : "var(--warn)"};">${item.status ? "✔" : "⚠"}</strong> ${escapeHtml(item.title)}</span>
            <span style="color:var(--text-secondary);text-align:right;">${escapeHtml(item.detail)}</span>
          </div>
        `;
        const sectionsHtml = sections.length
          ? `
            <details style="margin-top:4px;">
              <summary style="cursor:pointer;font-size:0.8rem;font-weight:600;color:var(--text-secondary);">ISO 14040/14044 15-Section Report Structure (${sections.length} sections)</summary>
              <div style="display:grid;gap:4px;margin-top:6px;">
                ${sections.map((s) => `<div style="padding:5px 8px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--bg-subtle);font-size:0.78rem;"><strong>${s.number}. ${escapeHtml(s.title)}:</strong> <span style="color:var(--text-secondary);">${escapeHtml(s.summary)}</span></div>`).join("")}
              </div>
            </details>
          `
          : "";
        clHost.innerHTML = `
          <div style="display:grid;gap:6px;margin-bottom:4px;">
            <div class="panel-title">ISO Interpretation &amp; Goal/Scope Compliance</div>
            ${list.map(renderItem).join("")}
            ${isoList.map(renderItem).join("")}
            ${sectionsHtml}
          </div>
        `;
      }
      if (previewEl) {
        previewEl.textContent = buildMarkdownReport(rootDiag, store.calculation, store.comparison, latestReportPayload);
      }
    })
    .catch((err) => {
      if (seq !== reportFetchSeq) return;
      const clHost = container.querySelector("#report-checklist-host");
      if (clHost) {
        clHost.innerHTML = `<div style="font-size:0.78rem;color:var(--warn);">ISO checklist unavailable: ${escapeHtml(err.message || "API error")}</div>`;
      }
    });

  container.querySelector("#btn-export-csv")?.addEventListener("click", async () => {
    try {
      const res = await api.exportCsv(rootDiag, store.calculation);
      downloadTextFile(res.filename, res.csv, "text/csv");
      showToast(`Downloaded ${res.filename}`);
    } catch (err) {
      showToast(err.message);
    }
  });
  container.querySelector("#btn-export-jsonld")?.addEventListener("click", async () => {
    try {
      const doc = await api.exportJsonLd(rootDiag);
      const filename = `${slugifyId(rootDiag.project.name, "ecolens")}_olca.jsonld`;
      downloadTextFile(filename, JSON.stringify(doc, null, 2), "application/ld+json");
      showToast(`Exported ${filename}`);
    } catch (err) {
      showToast(err.message);
    }
  });
  container.querySelector("#btn-export-md")?.addEventListener("click", () => {
    const filename = exportMarkdownReport(rootDiag, store.calculation, store.comparison, latestReportPayload);
    showToast(`Downloaded ${filename}`);
  });
  container.querySelector("#btn-print-pdf")?.addEventListener("click", () => {
    window.print();
  });
}

function buildScopeCard(scopes) {
  const s1Pct = Math.max(0, Math.min(100, Number(scopes.scope_1_share_pct ?? 0)));
  const s2Pct = Math.max(0, Math.min(100, Number(scopes.scope_2_share_pct ?? 0)));
  const s3Pct = Math.max(0, Math.min(100, Number(scopes.scope_3_share_pct ?? 0)));
  const card = document.createElement("div");
  card.className = "card";
  card.innerHTML = `
    <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin-bottom: 10px;">
      <div class="panel-title">Scope 1 / Scope 2 / Scope 3 Breakdown (${escapeHtml(scopes.impact_unit)})</div>
      <div class="mono" style="font-size: 0.8rem; color: var(--text-secondary);">
        Operational (Scope 1 + 2): <strong>${formatNumber(scopes.scope_1_2_impact)} ${escapeHtml(scopes.impact_unit)}</strong> (${Number(scopes.scope_1_2_share_pct ?? 0).toFixed(1)}%)
      </div>
    </div>

    <div style="height: 10px; border-radius: 999px; overflow: hidden; display: flex; background: var(--bg-muted); margin-bottom: 12px;">
      <div style="width: ${s1Pct}%; background: #0d9488;" title="Scope 1: ${s1Pct.toFixed(1)}%"></div>
      <div style="width: ${s2Pct}%; background: #f59e0b;" title="Scope 2: ${s2Pct.toFixed(1)}%"></div>
      <div style="width: ${s3Pct}%; background: #2563eb;" title="Scope 3: ${s3Pct.toFixed(1)}%"></div>
    </div>

    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px; margin-bottom: 12px;">
      <div style="padding: 10px 12px; border: 1px solid var(--border); border-left: 4px solid #0d9488; border-radius: var(--radius-sm); background: var(--bg-subtle);">
        <div style="font-size: 0.74rem; color: var(--text-muted); font-weight: 700; text-transform: uppercase;">Scope 1 • Direct On-Site</div>
        <div class="mono" style="font-size: 1.15rem; font-weight: 700; margin-top: 4px;">
          ${formatNumber(scopes.scope_1_impact)} <span style="font-size: 0.78rem; color: var(--text-secondary);">${escapeHtml(scopes.impact_unit)}</span>
        </div>
        <div style="font-size: 0.76rem; color: var(--text-secondary); margin-top: 2px;">${s1Pct.toFixed(1)}% of footprint</div>
      </div>

      <div style="padding: 10px 12px; border: 1px solid var(--border); border-left: 4px solid #f59e0b; border-radius: var(--radius-sm); background: var(--bg-subtle);">
        <div style="font-size: 0.74rem; color: var(--text-muted); font-weight: 700; text-transform: uppercase;">Scope 2 • Purchased Energy</div>
        <div class="mono" style="font-size: 1.15rem; font-weight: 700; margin-top: 4px;">
          ${formatNumber(scopes.scope_2_impact)} <span style="font-size: 0.78rem; color: var(--text-secondary);">${escapeHtml(scopes.impact_unit)}</span>
        </div>
        <div style="font-size: 0.76rem; color: var(--text-secondary); margin-top: 2px;">${s2Pct.toFixed(1)}% (electricity, steam, heat)</div>
      </div>

      <div style="padding: 10px 12px; border: 1px solid var(--border); border-left: 4px solid #2563eb; border-radius: var(--radius-sm); background: var(--bg-subtle);">
        <div style="font-size: 0.74rem; color: var(--text-muted); font-weight: 700; text-transform: uppercase;">Scope 3 • Value Chain</div>
        <div class="mono" style="font-size: 1.15rem; font-weight: 700; margin-top: 4px;">
          ${formatNumber(scopes.scope_3_impact)} <span style="font-size: 0.78rem; color: var(--text-secondary);">${escapeHtml(scopes.impact_unit)}</span>
        </div>
        <div style="font-size: 0.76rem; color: var(--text-secondary); margin-top: 2px;">
          ${s3Pct.toFixed(1)}% • Up: ${formatNumber(scopes.scope_3_upstream_impact)} / Down: ${formatNumber(scopes.scope_3_downstream_impact)}
        </div>
      </div>
    </div>

    ${
      scopes.categories?.length
        ? `
      <div style="display: grid; gap: 6px;">
        ${scopes.categories
          .map(
            (cat) => `
          <div style="display: flex; align-items: center; justify-content: space-between; font-size: 0.82rem; padding: 5px 8px; border-radius: 6px; background: var(--bg-subtle);">
            <span>${escapeHtml(cat.label)}</span>
            <span class="mono">${formatNumber(cat.impact)} ${escapeHtml(scopes.impact_unit)} • ${Number(cat.share_pct ?? 0).toFixed(1)}%</span>
          </div>
        `
          )
          .join("")}
      </div>
    `
        : ""
    }
  `;
  return card;
}

function buildMultiCategoryCard(categories, nw) {
  const card = document.createElement("div");
  card.className = "card";
  const tnebPill =
    nw?.active && nw.total_weighted_score != null
      ? `<span class="pill" style="background:rgba(16,185,129,0.12);border-color:rgba(16,185,129,0.35);color:var(--ok);">TNEB: ${formatNumber(nw.total_weighted_score)}</span>`
      : "";
  card.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap;">
      <div class="panel-title" style="margin:0;">Multi-Category Impact Profile</div>
      ${tnebPill}
    </div>
    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr)); gap: 10px;">
      ${categories
        .map((cat) => {
          const groupTag = cat.group_label
            ? `<span style="margin-left:6px;padding:1px 6px;border-radius:99px;border:1px solid var(--border);font-size:0.65rem;color:var(--text-secondary);text-transform:none;">${escapeHtml(cat.group_label)}</span>`
            : "";
          const normLine =
            cat.normalized_impact != null
              ? `<div style="font-size:0.72rem;color:var(--text-secondary);margin-top:4px;">NEB: <strong class="mono">${formatNumber(cat.normalized_impact)}</strong>${cat.weighted_score != null ? ` &middot; Wt(${formatNumber(cat.weight_factor)}): <strong class="mono">${formatNumber(cat.weighted_score)}</strong>` : ""}</div>`
              : cat.weighted_score != null
                ? `<div style="font-size:0.72rem;color:var(--text-secondary);margin-top:4px;">Weighted (${formatNumber(cat.weight_factor)}): <strong class="mono">${formatNumber(cat.weighted_score)}</strong></div>`
                : "";
          return `
        <div style="padding: 10px 12px; border: 1px solid var(--border); border-radius: var(--radius-sm); background: var(--bg-subtle);">
          <div style="font-size: 0.74rem; color: var(--text-muted); text-transform: uppercase; font-weight: 700; display:flex; align-items:center; flex-wrap:wrap; gap:4px;">
            <span>${escapeHtml(cat.category.replace(/_/g, " "))}</span>${groupTag}
          </div>
          <div class="mono" style="font-size: 1.15rem; font-weight: 700; margin-top: 4px;">
            ${formatNumber(cat.total_impact)} <span style="font-size: 0.78rem; color: var(--text-secondary);">${escapeHtml(cat.impact_unit)}</span>
          </div>
          <div style="font-size: 0.74rem; color: var(--text-secondary); margin-top: 2px;">${escapeHtml(cat.method_name)}</div>
          ${normLine}
        </div>
      `;
        })
        .join("")}
    </div>
  `;
  return card;
}

export function renderResultsView(canvas, onRunCalculate) {
  const overlay = document.getElementById("results-overlay");
  if (!overlay) return;
  const showResults = store.viewMode === "results";
  overlay.classList.toggle("hidden", !showResults);

  const calc = store.calculation;
  const activeDiag = store.getActiveDiagramForApi() || store.diagram;

  window.__ECOLENS_RESULTS_BRIDGE__ = {
    focusNode(nodeId) {
      store.setViewMode("editor");
      canvas.focusNode(nodeId);
    },
    backToCanvas() {
      store.setViewMode("editor");
    },
    setResultsTab(tabId) {
      store.setResultsTab(tabId);
    },
    toggleHeatmap() {
      store.heatmapEnabled = true;
      store.setViewMode("editor");
    },
    runCalculate() {
      if (onRunCalculate) onRunCalculate();
    },
    renderStampHtml(stamp) {
      return renderProvenanceStampBanner(stamp);
    },
    renderLegacySubTab(tabId, bodyEl) {
      if (!bodyEl) return;
      const diag = store.getActiveDiagramForApi() || store.diagram;
      const curCalc = store.calculation;
      bodyEl.innerHTML = "";
      if (tabId === "sankey" && curCalc) {
        const card = document.createElement("div");
        card.className = "card";
        bodyEl.appendChild(card);
        renderSankey(card, diag, curCalc);
      } else if (tabId === "explain") {
        renderExplainView(bodyEl, curCalc);
      } else if (tabId === "level2") {
        renderLevel2View(bodyEl, onRunCalculate);
      } else if (tabId === "compare") {
        renderCompareView(bodyEl);
      } else if (tabId === "report") {
        renderReportTab(bodyEl);
      }
    },
  };

  const syncPayload = {
    viewMode: store.viewMode,
    resultsTab: store.resultsTab,
    heatmapEnabled: store.heatmapEnabled,
    calculation: calc,
    diagram: activeDiag,
  };

  if (window.__ECOLENS_RESULTS_CTRL__) {
    window.__ECOLENS_RESULTS_CTRL__.sync(syncPayload);
    return;
  }
  if (overlay.dataset.reactMounted === "1") {
    window.__ECOLENS_PENDING_RESULTS__ = syncPayload;
    return;
  }

  if (!showResults) return;
  const headerHtml = calc
    ? (() => {
        const res = calc.result;
        const sol = res.solution;
        const fuAmt = res.functional_unit_amount ?? activeDiag.project.functional_unit.amount;
        const fuUnit = res.functional_unit_unit || activeDiag.project.functional_unit.unit;
        const perUnit = res.impact_per_unit ?? (fuAmt > 0 ? sol.total_impact / fuAmt : 0);
        const sitePct = Number(res.site_specific_share_pct ?? 0);
        const topBox = res.contributions?.by_box?.[0];
        const unchar = sol.uncharacterized_flows || [];
        const calcWarnings = res.warnings || [];
        const creditedSteps = sol.credited_steps || [];
        return `
      <div style="width: 100%; display: grid; gap: 12px;">
        <div style="display: flex; align-items: flex-start; justify-content: space-between; flex-wrap: wrap; gap: 12px;">
          <div>
            <span class="badge">${escapeHtml(sol.method_name)}</span>
            <h2 style="margin: 8px 0 4px; font-size: 1.9rem;">
              Total Result: ${formatNumber(sol.total_impact)}
              <span style="font-size: 1rem; color: var(--text-secondary);">${escapeHtml(sol.impact_unit)}</span>
            </h2>
            <div style="font-size: 0.84rem; color: var(--text-secondary);">${escapeHtml(calc.data_notice)}</div>
            ${
              creditedSteps.length
                ? `<div style="font-size: 0.8rem; color: var(--ok); margin-top: 4px; padding: 5px 9px; border-radius: 6px; border: 1px solid rgba(16, 185, 129, 0.35); background: rgba(16, 185, 129, 0.08);">↩ Substitution / recycling credits active (negative scaling): ${escapeHtml(creditedSteps.join(", "))}</div>`
                : ""
            }
            ${
              calcWarnings.length
                ? calcWarnings
                    .map(
                      (w) =>
                        `<div style="font-size: 0.8rem; color: var(--warn); margin-top: 4px; padding: 5px 9px; border-radius: 6px; border: 1px solid rgba(245, 158, 11, 0.35); background: rgba(245, 158, 11, 0.08);">⚠ ${escapeHtml(w)}</div>`
                    )
                    .join("")
                : unchar.length
                  ? `<div style="font-size: 0.78rem; color: var(--text-muted); margin-top: 2px;">Uncharacterized in ${escapeHtml(sol.method_id)}: ${escapeHtml(unchar.slice(0, 6).join(", "))}${unchar.length > 6 ? ` (+${unchar.length - 6} more)` : ""}</div>`
                  : ""
            }
          </div>
          <div style="display: flex; gap: 8px;" class="no-print">
            <button class="btn" id="btn-view-heatmap" type="button">View Heat-Colored Diagram</button>
            <button class="btn" id="btn-back-to-canvas" type="button">← Back to Flow Canvas</button>
          </div>
        </div>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px;">
          <div class="card" style="padding: 12px;">
            <div class="panel-title">Total Footprint</div>
            <div class="mono" style="font-size: 1.2rem; font-weight: 700; margin-top: 4px;">${formatNumber(sol.total_impact)} ${escapeHtml(sol.impact_unit)}</div>
          </div>
          <div class="card" style="padding: 12px;">
            <div class="panel-title">Intensity per ${escapeHtml(fuUnit)}</div>
            <div class="mono" style="font-size: 1.2rem; font-weight: 700; margin-top: 4px;">${formatNumber(perUnit)} ${escapeHtml(sol.impact_unit)}</div>
          </div>
          <div class="card" style="padding: 12px;">
            <div class="panel-title">Top Hotspot</div>
            <div style="font-size: 0.92rem; font-weight: 700; margin-top: 4px;">${topBox ? `${escapeHtml(topBox.node_name)} (${Number(topBox.share_pct ?? 0).toFixed(1)}%)` : "—"}</div>
          </div>
          <div class="card" style="padding: 12px;">
            <div class="panel-title">Site-Specific Share</div>
            <div class="mono" style="font-size: 1.2rem; font-weight: 700; margin-top: 4px;">${sitePct.toFixed(1)}%</div>
          </div>
        </div>
      </div>
    `;
      })()
    : `
      <div style="width: 100%; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px;">
        <div>
          <span class="badge">Results &amp; Scenarios</span>
          <h2 style="margin: 8px 0 4px; font-size: 1.4rem;">${escapeHtml(activeDiag.project.name)}</h2>
        </div>
        <div style="display: flex; gap: 8px;" class="no-print">
          <button class="btn" id="btn-back-to-canvas" type="button">← Back to Flow Canvas</button>
        </div>
      </div>
    `;

  const tabs = [
    { id: "hotspots", label: "Hotspots & Flows" },
    { id: "sankey", label: "Sankey Diagram" },
    { id: "explain", label: "Show the Math" },
    { id: "level2", label: "Sensitivity & Uncertainty" },
    { id: "compare", label: "Scenario Compare" },
    { id: "report", label: "Export Report" },
  ];

  overlay.innerHTML = `
    <div style="max-width: 980px; margin: 0 auto; display: grid; gap: 16px;">
      <div>${headerHtml}</div>

      <div class="results-tabs no-print">
        ${tabs
          .map(
            (t) =>
              `<button class="btn btn-sm ${store.resultsTab === t.id ? "is-active" : ""}" data-res-tab="${t.id}" type="button">${t.label}</button>`
          )
          .join("")}
      </div>

      <div id="results-tab-body" style="display: grid; gap: 16px;"></div>
    </div>
  `;

  overlay.querySelector("#btn-back-to-canvas")?.addEventListener("click", () => {
    store.setViewMode("editor");
  });
  overlay.querySelector("#btn-view-heatmap")?.addEventListener("click", () => {
    store.heatmapEnabled = true;
    store.setViewMode("editor");
  });
  overlay.querySelectorAll("[data-res-tab]").forEach((btn) => {
    btn.addEventListener("click", () => store.setResultsTab(btn.dataset.resTab));
  });

  const body = overlay.querySelector("#results-tab-body");
  if (!body) return;

  if (store.resultsTab === "explain") {
    renderExplainView(body);
    return;
  }
  if (store.resultsTab === "level2") {
    renderLevel2View(body);
    return;
  }
  if (store.resultsTab === "compare") {
    renderCompareView(body);
    return;
  }
  if (store.resultsTab === "report") {
    renderReportTab(body);
    return;
  }

  if (!calc) {
    body.innerHTML = `
      <div class="card">
        <strong>No calculation results yet.</strong>
        <p style="margin: 6px 0 12px; color: var(--text-secondary);">Run Calculate to view hotspots, Sankey flows, and heat-map shading.</p>
        <button class="btn btn-primary btn-sm" id="btn-calc-from-empty" type="button">Calculate Now</button>
      </div>
    `;
    body.querySelector("#btn-calc-from-empty")?.addEventListener("click", onRunCalculate);
    return;
  }

  if (store.resultsTab === "sankey") {
    const sankeyCard = document.createElement("div");
    sankeyCard.className = "card";
    body.appendChild(sankeyCard);
    renderSankey(sankeyCard, activeDiag, calc);
    return;
  }

  const hotspotCard = document.createElement("div");
  hotspotCard.className = "card";
  body.appendChild(hotspotCard);
  renderHotspots(hotspotCard, calc, (nodeId) => {
    store.setViewMode("editor");
    canvas.focusNode(nodeId);
  });

  const scopes = calc.result.climate_scopes || calc.result.scope_breakdown;
  if (scopes) {
    body.prepend(buildScopeCard(scopes));
  }

  const categories = calc.result.category_impacts || [];
  const nw = calc.result.normalization_weighting;
  if (categories.length > 1 || nw?.active) {
    body.prepend(buildMultiCategoryCard(categories, nw));
  }

  const flowsCard = document.createElement("div");
  flowsCard.className = "card";
  flowsCard.innerHTML = `
    <div class="panel-title" style="margin-bottom: 10px;">Scaled Flow Contributions</div>
    <div style="overflow-x: auto;">
      <table style="width: 100%; border-collapse: collapse; font-size: 0.84rem;">
        <thead>
          <tr style="border-bottom: 1px solid var(--border); text-align: left; color: var(--text-muted);">
            <th style="padding: 6px 8px;">Flow</th>
            <th style="padding: 6px 8px;">From → To</th>
            <th style="padding: 6px 8px;">Scaled Amount</th>
            <th style="padding: 6px 8px;">Impact</th>
          </tr>
        </thead>
        <tbody>
          ${calc.result.contributions.by_flow
            .map(
              (f) => `
              <tr style="border-bottom: 1px solid var(--bg-muted);">
                <td style="padding: 7px 8px; font-weight: 600;">${escapeHtml(f.flow)}</td>
                <td style="padding: 7px 8px; color: var(--text-secondary);">${escapeHtml(f.source_node)} → ${escapeHtml(f.target_node)}</td>
                <td style="padding: 7px 8px;" class="mono">${formatNumber(f.scaled_amount)} ${escapeHtml(f.unit)}</td>
                <td style="padding: 7px 8px;" class="mono">${formatNumber(f.impact)} ${escapeHtml(calc.result.solution.impact_unit)}</td>
              </tr>
            `
            )
            .join("")}
        </tbody>
      </table>
    </div>
  `;
  body.appendChild(flowsCard);
  if (calc.stamp) {
    const stampWrap = document.createElement("div");
    stampWrap.innerHTML = renderProvenanceStampBanner(calc.stamp);
    if (stampWrap.firstElementChild) body.appendChild(stampWrap.firstElementChild);
  }
}
