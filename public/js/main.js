import { api } from "./api.js?v=20261206";
import { initChecksToggle, renderChecksDock, runChecksNow, scheduleLiveCheck } from "./checks.js?v=20261206";
import { initCursorFlow } from "./cursor-flow.js?v=20261206";
import { openDatabasesModal } from "./databases.js?v=20261206";
import { FlowCanvas } from "./editor/canvas.js?v=20261206";
import { autoLayoutDiagram } from "./editor/layout.js?v=20261206";
import { getLibraryTab, renderLibraryPanel, setLibraryTab } from "./editor/library-panel.js?v=20261206";
import { renderPropertiesPanel } from "./editor/properties.js?v=20261206";
import { renderExplainView } from "./explain.js?v=20261206";
import { openGlossaryModal, renderProvenanceStampBanner } from "./provenance.js?v=20261206";
import { buildMarkdownReport, exportMarkdownReport } from "./report.js?v=20261206";
import { renderCompareView } from "./results/compare.js?v=20261206";
import { renderHotspots } from "./results/hotspots.js?v=20261206";
import { renderLevel2View } from "./results/level2.js?v=20261206";
import { renderSankey } from "./results/sankey.js?v=20261206";
import { createBlankDiagram, store } from "./state.js?v=20261206";
import { initThemeToggle } from "./theme.js?v=20261206";
import { downloadTextFile, escapeHtml, formatNumber, showToast, slugifyId } from "./utils.js?v=20261206";
import { openWizardModal } from "./wizard.js?v=20261206";

const canvas = new FlowCanvas();

function syncTopbar() {
  if (!store.diagram) return;
  const titleInput = document.getElementById("project-name-input");
  const fuPill = document.getElementById("fu-pill");
  const scopeSelect = document.getElementById("scope-select");
  const undoBtn = document.getElementById("btn-undo");
  const redoBtn = document.getElementById("btn-redo");
  const connectBtn = document.getElementById("btn-connect-mode");
  const viewBtn = document.getElementById("btn-view-toggle");
  const heatmapBtn = document.getElementById("btn-heatmap-toggle");
  const emissionsBtn = document.getElementById("btn-toggle-emissions");
  const labelsBtn = document.getElementById("btn-labels-mode");
  const totalPill = document.getElementById("total-result-pill");

  if (titleInput && document.activeElement !== titleInput) {
    titleInput.value = store.diagram.project.name;
  }
  if (fuPill) {
    const fu = store.diagram.project.functional_unit;
    const targetNode = store.diagram.nodes.find((n) => n.id === fu.node);
    fuPill.textContent = `FU: ${formatNumber(fu.amount)} ${fu.unit} ${targetNode ? targetNode.name : fu.node}`;
  }
  if (scopeSelect) {
    const scopes = store.library.scopes || [];
    const activeScope = store.diagram.project.scope || "";
    scopeSelect.innerHTML = [
      `<option value="">Scope: All stages</option>`,
      ...scopes.map(
        (s) =>
          `<option value="${escapeHtml(s.id)}" ${s.id === activeScope ? "selected" : ""} title="${escapeHtml(s.description || "")}">Scope: ${escapeHtml(s.name)}</option>`
      ),
    ].join("");
  }
  if (undoBtn) undoBtn.disabled = store.undoStack.length === 0;
  if (redoBtn) redoBtn.disabled = store.redoStack.length === 0;
  if (connectBtn) connectBtn.classList.toggle("is-active", store.connectMode);

  if (totalPill) {
    const res = store.calculation?.result;
    if (res) {
      const sol = res.solution;
      const fuAmt = res.functional_unit_amount ?? store.diagram.project.functional_unit.amount;
      const fuUnit = res.functional_unit_unit || store.diagram.project.functional_unit.unit;
      const perUnit = res.impact_per_unit ?? (fuAmt > 0 ? sol.total_impact / fuAmt : 0);
      totalPill.classList.remove("hidden");
      totalPill.textContent =
        fuAmt !== 1
          ? `Total: ${formatNumber(sol.total_impact)} ${sol.impact_unit} (${formatNumber(perUnit)}/${fuUnit})`
          : `Total: ${formatNumber(sol.total_impact)} ${sol.impact_unit}`;
    } else {
      totalPill.classList.add("hidden");
    }
  }

  if (viewBtn) {
    const hasResults = Boolean(store.calculation) || store.viewMode === "results";
    viewBtn.classList.toggle("hidden", !hasResults);
    viewBtn.textContent = store.viewMode === "results" ? "← Flow" : "Results";
  }

  if (heatmapBtn) {
    heatmapBtn.classList.toggle("hidden", !store.calculation);
    heatmapBtn.classList.toggle("is-active", store.heatmapEnabled);
  }
  if (emissionsBtn) {
    emissionsBtn.classList.toggle("is-active", store.showEmissions);
    emissionsBtn.textContent = store.showEmissions ? "Emissions: On" : "Emissions: Off";
  }
  if (labelsBtn) {
    const labelMap = { clean: "Clean", full: "Full", minimal: "Minimal" };
    labelsBtn.textContent = `Labels: ${labelMap[store.labelMode] || "Clean"}`;
  }
}

function renderReportTab(container) {
  if (!store.calculation) {
    container.innerHTML = `<div class="card">Run <strong>Calculate</strong> first to generate a report.</div>`;
    return;
  }

  const md = buildMarkdownReport(store.diagram, store.calculation, store.comparison);
  const stampBanner = renderProvenanceStampBanner(store.calculation.stamp);
  container.innerHTML = `
    ${stampBanner}
    <div class="card" style="display: grid; gap: 12px;">
      <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px;" class="no-print">
        <div>
          <strong>Export LCA Report &amp; Open Formats</strong>
          <div style="font-size: 0.82rem; color: var(--text-secondary);">
            Download Markdown, CSV results, openLCA JSON-LD, or print to PDF.
          </div>
        </div>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <button class="btn btn-sm" id="btn-export-csv" type="button">Download CSV</button>
          <button class="btn btn-sm" id="btn-export-jsonld" type="button">Export openLCA JSON-LD</button>
          <button class="btn btn-sm" id="btn-export-md" type="button">Download Markdown (.md)</button>
          <button class="btn btn-sm btn-primary" id="btn-print-pdf" type="button">Print / Save PDF</button>
        </div>
      </div>
      <div id="report-checklist-host"></div>
      <pre id="report-md-preview" class="mono" style="margin: 0; padding: 14px; background: var(--bg-subtle); border: 1px solid var(--border); border-radius: var(--radius-sm); overflow-x: auto; font-size: 0.8rem; line-height: 1.5; white-space: pre-wrap;">${escapeHtml(md)}</pre>
    </div>
  `;

  let latestReportPayload = null;
  api.generateReport(store.diagram)
    .then((rep) => {
      latestReportPayload = rep;
      const list = rep.interpretation_checklist || [];
      const clHost = container.querySelector("#report-checklist-host");
      const previewEl = container.querySelector("#report-md-preview");
      if (clHost && list.length) {
        clHost.innerHTML = `
          <div style="display:grid;gap:6px;margin-bottom:4px;">
            <div class="panel-title">ISO Interpretation Checklist</div>
            ${list
              .map(
                (item) => `
              <div style="display:flex;justify-content:space-between;gap:8px;padding:6px 10px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--bg-subtle);font-size:0.8rem;">
                <span><strong style="color:${item.status ? "var(--ok)" : "var(--warn)"};">${item.status ? "✔" : "⚠"}</strong> ${escapeHtml(item.title)}</span>
                <span style="color:var(--text-secondary);">${escapeHtml(item.detail)}</span>
              </div>
            `
              )
              .join("")}
          </div>
        `;
      }
      if (previewEl) {
        previewEl.textContent = buildMarkdownReport(store.diagram, store.calculation, store.comparison, latestReportPayload);
      }
    })
    .catch(() => {});

  container.querySelector("#btn-export-csv")?.addEventListener("click", async () => {
    try {
      const res = await api.exportCsv(store.diagram, store.calculation);
      downloadTextFile(res.filename, res.csv, "text/csv");
      showToast(`Downloaded ${res.filename}`);
    } catch (err) {
      showToast(err.message);
    }
  });
  container.querySelector("#btn-export-jsonld")?.addEventListener("click", async () => {
    try {
      const doc = await api.exportJsonLd(store.diagram);
      const filename = `${slugifyId(store.diagram.project.name, "ecolens")}_olca.jsonld`;
      downloadTextFile(filename, JSON.stringify(doc, null, 2), "application/ld+json");
      showToast(`Exported ${filename}`);
    } catch (err) {
      showToast(err.message);
    }
  });
  container.querySelector("#btn-export-md")?.addEventListener("click", () => {
    const filename = exportMarkdownReport(store.diagram, store.calculation, store.comparison, latestReportPayload);
    showToast(`Downloaded ${filename}`);
  });
  container.querySelector("#btn-print-pdf")?.addEventListener("click", () => {
    window.print();
  });
}

function renderResultsView() {
  const overlay = document.getElementById("results-overlay");
  if (!overlay) return;
  const showResults = store.viewMode === "results";
  overlay.classList.toggle("hidden", !showResults);
  if (!showResults) return;

  const calc = store.calculation;
  const headerHtml = calc
    ? (() => {
        const res = calc.result;
        const sol = res.solution;
        const fuAmt = res.functional_unit_amount ?? store.diagram.project.functional_unit.amount;
        const fuUnit = res.functional_unit_unit || store.diagram.project.functional_unit.unit;
        const perUnit = res.impact_per_unit ?? (fuAmt > 0 ? sol.total_impact / fuAmt : 0);
        const sitePct = res.site_specific_share_pct ?? 0;
        const topBox = res.contributions?.by_box?.[0];
        const unchar = sol.uncharacterized_flows || [];
        return `
      <div style="width: 100%; display: grid; gap: 12px;">
        <div style="display: flex; align-items: flex-start; justify-content: space-between; flex-wrap: wrap; gap: 12px;">
          <div>
            <span class="badge">${escapeHtml(sol.method_name)}</span>
            <h2 style="margin: 8px 0 4px; font-size: 1.9rem;">
              Total Result: ${formatNumber(sol.total_impact)}
              <span style="font-size: 1rem; color: var(--text-secondary);">${escapeHtml(sol.impact_unit)}</span>
            </h2>
            <div style="font-size: 0.84rem; color: var(--text-secondary);">
              ${escapeHtml(calc.data_notice)}
            </div>
            ${
              unchar.length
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
            <div style="font-size: 0.92rem; font-weight: 700; margin-top: 4px;">${topBox ? `${escapeHtml(topBox.node_name)} (${topBox.share_pct.toFixed(1)}%)` : "—"}</div>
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
          <h2 style="margin: 8px 0 4px; font-size: 1.4rem;">${escapeHtml(store.diagram.project.name)}</h2>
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
    body.querySelector("#btn-calc-from-empty")?.addEventListener("click", runCalculateAction);
    return;
  }

  if (store.resultsTab === "sankey") {
    const sankeyCard = document.createElement("div");
    sankeyCard.className = "card";
    body.appendChild(sankeyCard);
    renderSankey(sankeyCard, store.diagram, calc);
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
    const s1Pct = Math.max(0, Math.min(100, scopes.scope_1_share_pct || 0));
    const s2Pct = Math.max(0, Math.min(100, scopes.scope_2_share_pct || 0));
    const s3Pct = Math.max(0, Math.min(100, scopes.scope_3_share_pct || 0));
    const scopeCard = document.createElement("div");
    scopeCard.className = "card";
    scopeCard.innerHTML = `
      <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin-bottom: 10px;">
        <div class="panel-title">Scope 1 / Scope 2 / Scope 3 Breakdown (${escapeHtml(scopes.impact_unit)})</div>
        <div class="mono" style="font-size: 0.8rem; color: var(--text-secondary);">
          Operational (Scope 1 + 2): <strong>${formatNumber(scopes.scope_1_2_impact)} ${escapeHtml(scopes.impact_unit)}</strong> (${(scopes.scope_1_2_share_pct || 0).toFixed(1)}%)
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
              <span class="mono">${formatNumber(cat.impact)} ${escapeHtml(scopes.impact_unit)} • ${cat.share_pct.toFixed(1)}%</span>
            </div>
          `
            )
            .join("")}
        </div>
      `
          : ""
      }
    `;
    body.prepend(scopeCard);
  }

  const categories = calc.result.category_impacts || [];
  if (categories.length > 1) {
    const catCard = document.createElement("div");
    catCard.className = "card";
    catCard.innerHTML = `
      <div class="panel-title" style="margin-bottom: 10px;">Multi-Category Impact Profile</div>
      <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px;">
        ${categories
          .map(
            (cat) => `
          <div style="padding: 10px 12px; border: 1px solid var(--border); border-radius: var(--radius-sm); background: var(--bg-subtle);">
            <div style="font-size: 0.74rem; color: var(--text-muted); text-transform: uppercase; font-weight: 700;">${escapeHtml(cat.category.replace(/_/g, " "))}</div>
            <div class="mono" style="font-size: 1.15rem; font-weight: 700; margin-top: 4px;">
              ${formatNumber(cat.total_impact)} <span style="font-size: 0.78rem; color: var(--text-secondary);">${escapeHtml(cat.impact_unit)}</span>
            </div>
            <div style="font-size: 0.74rem; color: var(--text-secondary); margin-top: 2px;">${escapeHtml(cat.method_name)}</div>
          </div>
        `
          )
          .join("")}
      </div>
    `;
    body.prepend(catCard);
  }

  const flowsCard = document.createElement("div");
  flowsCard.className = "card";
  flowsCard.innerHTML = `
    <div class="panel-title" style="margin-bottom: 10px;">Scaled Flows</div>
    <div style="overflow-x: auto;">
      <table style="width: 100%; border-collapse: collapse; font-size: 0.84rem;">
        <thead>
          <tr style="text-align: left; border-bottom: 1px solid var(--border); color: var(--text-muted);">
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

function renderAll(reason) {
  syncTopbar();
  canvas.render();
  renderPropertiesPanel();
  if (reason === "library" || (reason === "selection" && getLibraryTab() === "flows")) {
    renderLibraryPanel(libraryHandlers);
  }
  renderChecksDock({
    onFocusNode: (nodeId) => {
      store.setViewMode("editor");
      canvas.focusNode(nodeId);
    },
    onFocusEdge: (edgeIdx) => {
      store.setViewMode("editor");
      store.select("edge", edgeIdx);
    },
  });
  renderResultsView();

  if (reason === "diagram") {
    scheduleLiveCheck();
  }
}

async function runCheckAction() {
  const report = await runChecksNow();
  if (report?.valid) showToast("All required checks passed.");
  else if (report) showToast("Validation found issues — check the bottom bar.");
}

async function runCalculateAction() {
  try {
    const response = await api.calculate(store.diagram);
    store.setValidation(response.validation);
    store.setCalculation(response);
    store.resultsTab = "hotspots";
    store.setViewMode("results");
  } catch (err) {
    if (err.payload?.detail?.validation) {
      store.setValidation(err.payload.detail.validation);
    }
    showToast(err.message);
  }
}

async function loadInitialDiagram() {
  const params = new URLSearchParams(window.location.search);
  const blueprintId = params.get("blueprint");
  const templateId = params.get("template");

  if (blueprintId) {
    try {
      const bp = await api.getBlueprint(blueprintId);
      store.setDiagram(bp.diagram);
      return;
    } catch {
      showToast(`Blueprint '${blueprintId}' could not be loaded.`);
    }
  }

  if (templateId) {
    try {
      const tmpl = await api.getTemplate(templateId);
      store.setDiagram(tmpl.diagram);
      return;
    } catch {
      showToast(`Template '${templateId}' could not be loaded.`);
    }
  }

  const saved = store.loadSavedDiagram();
  if (saved) {
    store.setDiagram(saved);
    return;
  }

  const defaultBp =
    store.library.blueprints?.find((b) => b.id === "cradle_to_gate") ||
    store.library.blueprints?.[0];
  if (defaultBp) {
    store.setDiagram(defaultBp.diagram);
    return;
  }

  const defaultMethod = store.library.methods?.[0]?.id || "";
  const defaultUnit = store.library.units?.[0]?.symbol || "kg";
  store.setDiagram(createBlankDiagram(defaultMethod, defaultUnit));
}

function bindTopbarAndShortcuts() {
  document.getElementById("project-name-input")?.addEventListener("change", (e) => {
    store.mutate((d) => {
      d.project.name = e.target.value.trim() || "Untitled";
    });
  });

  document.getElementById("fu-pill")?.addEventListener("click", () => {
    store.setViewMode("editor");
    store.clearSelection();
  });

  document.getElementById("scope-select")?.addEventListener("change", (e) => {
    store.mutate((d) => {
      d.project.scope = e.target.value || null;
    });
  });

  document.getElementById("btn-clear-selection")?.addEventListener("click", () => {
    store.clearSelection();
  });

  document.getElementById("btn-undo")?.addEventListener("click", () => store.undo());
  document.getElementById("btn-redo")?.addEventListener("click", () => store.redo());
  document.getElementById("btn-connect-mode")?.addEventListener("click", () => {
    store.setConnectMode(!store.connectMode, null);
  });

  document.getElementById("btn-auto-layout")?.addEventListener("click", () => {
    store.mutate((draft) => autoLayoutDiagram(draft));
    canvas.fitToDiagram();
  });

  document.getElementById("btn-heatmap-toggle")?.addEventListener("click", () => {
    store.toggleHeatmap();
  });

  document.getElementById("btn-toggle-emissions")?.addEventListener("click", () => {
    store.toggleEmissions();
  });

  document.getElementById("total-result-pill")?.addEventListener("click", () => {
    if (store.calculation) {
      store.resultsTab = "hotspots";
      store.setViewMode("results");
    }
  });

  document.getElementById("btn-labels-mode")?.addEventListener("click", () => {
    store.cycleLabelMode();
  });

  const gridEl = document.getElementById("workspace-grid");
  document.getElementById("btn-toggle-left")?.addEventListener("click", () => {
    gridEl?.classList.toggle("hide-left");
  });
  document.getElementById("btn-toggle-right")?.addEventListener("click", () => {
    gridEl?.classList.toggle("hide-right");
  });

  document.getElementById("btn-databases")?.addEventListener("click", openDatabasesDialog);

  document.getElementById("menu-glossary")?.addEventListener("click", openGlossaryModal);

  document.getElementById("btn-wizard")?.addEventListener("click", () => {
    openWizardModal({
      onRunCheck: runCheckAction,
      onRunCalculate: runCalculateAction,
    });
  });

  document.getElementById("btn-check")?.addEventListener("click", runCheckAction);
  document.getElementById("btn-calculate")?.addEventListener("click", runCalculateAction);
  document.getElementById("btn-compare")?.addEventListener("click", () => {
    store.resultsTab = "compare";
    store.setViewMode("results");
  });

  document.getElementById("btn-view-toggle")?.addEventListener("click", () => {
    store.setViewMode(store.viewMode === "results" ? "editor" : "results");
  });

  const moreBtn = document.getElementById("btn-more-menu");
  const moreMenu = document.getElementById("more-menu");
  moreBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    moreMenu.classList.toggle("hidden");
  });
  window.addEventListener("click", () => moreMenu?.classList.add("hidden"));

  document.getElementById("menu-export-json")?.addEventListener("click", () => {
    const filename = `${slugifyId(store.diagram.project.name, "ecolens_project")}.json`;
    downloadTextFile(filename, JSON.stringify(store.diagram, null, 2));
    showToast(`Exported ${filename}`);
  });

  const fileInput = document.getElementById("workspace-file-input");
  document.getElementById("menu-import-json")?.addEventListener("click", () => fileInput.click());
  fileInput?.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      store.setDiagram(parsed, { recordHistory: true });
      canvas.fitToDiagram();
      showToast("Project imported.");
    } catch {
      showToast("Invalid project JSON.");
    } finally {
      fileInput.value = "";
    }
  });

  const tabularInput = document.getElementById("tabular-file-input");
  document.getElementById("menu-import-tabular")?.addEventListener("click", () => tabularInput?.click());
  tabularInput?.addEventListener("change", async () => {
    const file = tabularInput.files?.[0];
    if (!file) return;
    try {
      const buf = await file.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = "";
      for (let i = 0; i < bytes.length; i += 1) bin += String.fromCharCode(bytes[i]);
      const b64 = btoa(bin);
      const res = await api.importActivityTable({
        filename: file.name,
        content_base64: b64,
        diagram: store.diagram || null,
      });
      store.setDiagram(res.diagram, { recordHistory: true });
      canvas.fitToDiagram();
      showToast(`Imported ${res.rows_parsed} rows (${res.updated_edges} updated, ${res.added_edges} added).`);
    } catch (err) {
      showToast(err.message || "Failed to import CSV/Excel activity data.");
    } finally {
      tabularInput.value = "";
    }
  });

  document.getElementById("menu-save-baseline")?.addEventListener("click", () => {
    store.saveAsBaseline();
    showToast("Saved current diagram as baseline.");
  });

  document.getElementById("menu-blueprints")?.addEventListener("click", () => {
    gridEl?.classList.remove("hide-left");
    setLibraryTab("structures");
  });

  document.getElementById("menu-new-blank")?.addEventListener("click", loadBlankDiagram);

  document.getElementById("library-search")?.addEventListener("input", () => {
    renderLibraryPanel(libraryHandlers);
  });

  window.addEventListener("keydown", (event) => {
    const tag = document.activeElement?.tagName;
    const isTyping = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";

    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "z") {
      if (isTyping) return;
      event.preventDefault();
      if (event.shiftKey) store.redo();
      else store.undo();
      return;
    }

    if (event.key === "Escape") {
      document.getElementById("wizard-modal-backdrop")?.remove();
      document.getElementById("databases-modal-backdrop")?.remove();
      document.getElementById("glossary-modal-backdrop")?.remove();
      if (store.connectMode) store.setConnectMode(false, null);
      else store.clearSelection();
      return;
    }

    if ((event.key === "Delete" || event.key === "Backspace") && !isTyping) {
      if (store.selection.type === "node") store.deleteNode(store.selection.id);
      else if (store.selection.type === "edge") store.deleteEdge(store.selection.id);
    }
  });
}

let quickAddStep = 0;

function addItemToCenter(item) {
  const vp = document.getElementById("canvas-viewport");
  const rect = vp.getBoundingClientRect();
  const pt = canvas.screenToWorld(rect.left + rect.width / 2, rect.top + rect.height / 2);
  const offset = (quickAddStep % 5) * 26;
  quickAddStep += 1;
  store.addNode({
    type: item.node_type,
    name: item.name,
    x: Math.max(40, pt.x - 90 + offset),
    y: Math.max(40, pt.y - 38 + offset),
    ...(item.node_type === "boundary" ? { width: 420, height: 260 } : {}),
    stage: item.default_stage || null,
    data_quality: "generic",
  });
}

function loadBlankDiagram() {
  const defaultMethod = store.library.methods?.[0]?.id || "";
  const defaultUnit = store.library.units?.[0]?.symbol || "kg";
  store.setViewMode("editor");
  store.setDiagram(createBlankDiagram(defaultMethod, defaultUnit), { recordHistory: true });
  canvas.fitToDiagram();
  showToast("Started blank custom project.");
}

async function loadBlueprintById(id) {
  try {
    const bp = await api.getBlueprint(id);
    store.setViewMode("editor");
    store.setDiagram(bp.diagram, { recordHistory: true });
    canvas.fitToDiagram();
    showToast(`Loaded "${bp.name}"`);
  } catch (err) {
    showToast(err.message);
  }
}

async function loadTemplateById(id) {
  try {
    const tmpl = await api.getTemplate(id);
    store.setViewMode("editor");
    store.setDiagram(tmpl.diagram, { recordHistory: true });
    canvas.fitToDiagram();
    showToast(`Loaded "${tmpl.name}"`);
  } catch (err) {
    showToast(err.message);
  }
}

function applyOrAddFlow(flow, { applyOnly = false, forceAdd = false } = {}) {
  if (!store.diagram || !flow) return;
  if (!forceAdd && store.selection?.type === "edge") {
    const idx = store.selection.id;
    store.mutate((d) => {
      const target = d.edges[idx];
      if (!target) return;
      target.flow = flow.id;
      target.kind = flow.kind;
      target.unit = flow.default_unit || target.unit;
    });
    showToast(`Applied flow "${flow.name}" (${flow.default_unit}).`);
    return;
  }

  if (applyOnly) {
    showToast(`Select an arrow on canvas to swap its flow, or click + to add "${flow.name}".`);
    return;
  }

  const selectedNode =
    store.selection?.type === "node"
      ? store.diagram.nodes.find((n) => n.id === store.selection.id)
      : store.diagram.nodes.find((n) => n.type === "process");

  if (flow.kind === "emission") {
    let envNode = store.diagram.nodes.find((n) => n.type === "environment");
    if (!envNode) {
      const envId = store.addNode({
        type: "environment",
        name: "Environment",
        x: (selectedNode?.x ?? 320) + 120,
        y: (selectedNode?.y ?? 160) + 180,
        stage: "gate",
        data_quality: "generic",
      });
      envNode = store.diagram.nodes.find((n) => n.id === envId);
    }
    if (selectedNode && envNode && selectedNode.id !== envNode.id) {
      store.addEdge({
        from: selectedNode.id,
        to: envNode.id,
        flow: flow.id,
        kind: "emission",
        amount: 0,
        unit: flow.default_unit || "kg",
        source: "user entry",
      });
      showToast(`Added emission "${flow.name}" from ${selectedNode.name}.`);
      return;
    }
  }

  const baseX = Math.max(40, (selectedNode?.x ?? 320) - 250);
  const baseY = Math.max(40, (selectedNode?.y ?? 160) + (quickAddStep % 4) * 32);
  quickAddStep += 1;
  const sourceId = store.addNode({
    type: "source",
    name: flow.name,
    x: baseX,
    y: baseY,
    stage: "cradle",
    data_quality: "generic",
  });
  if (selectedNode && !["source", "environment", "waste", "boundary"].includes(selectedNode.type)) {
    store.addEdge({
      from: sourceId,
      to: selectedNode.id,
      flow: flow.id,
      kind: flow.kind || "material",
      amount: 0,
      unit: flow.default_unit || "kg",
      source: "user entry",
    });
    showToast(`Added "${flow.name}" feeding ${selectedNode.name}.`);
  } else {
    showToast(`Added "${flow.name}" source box.`);
  }
}

const OFFLINE_STRUCTURAL_STEPS = [
  { id: "raw_material_supply", name: "Raw material / feedstock", node_type: "source", default_unit: "kg", category: "1. Inputs & Energy", default_stage: "cradle", description: "Generic upstream material input" },
  { id: "component_supply", name: "Sub-component / part", node_type: "source", default_unit: "item", category: "1. Inputs & Energy", default_stage: "cradle", description: "Purchased component or module" },
  { id: "electricity_grid", name: "Grid electricity", node_type: "source", default_unit: "kWh", category: "1. Inputs & Energy", default_stage: "cradle", description: "Grid electricity supply" },
  { id: "thermal_heat_supply", name: "Thermal heat / steam", node_type: "source", default_unit: "MJ", category: "1. Inputs & Energy", default_stage: "cradle", description: "Process heat or steam supply" },
  { id: "water_supply", name: "Water supply", node_type: "source", default_unit: "L", category: "1. Inputs & Energy", default_stage: "cradle", description: "Municipal or process water" },
  { id: "road_transport", name: "Road / truck freight", node_type: "transport", default_unit: "tkm", category: "2. Transport & Logistics", default_stage: "gate", description: "Freight transport step" },
  { id: "sea_transport", name: "Sea / ocean shipping", node_type: "transport", default_unit: "tkm", category: "2. Transport & Logistics", default_stage: "gate", description: "Marine cargo shipping" },
  { id: "manufacturing_step", name: "Core production / conversion", node_type: "process", default_unit: "kg", category: "3. Core Operations", default_stage: "gate", description: "Primary processing step" },
  { id: "service_operation", name: "Service / digital operation", node_type: "process", default_unit: "item", category: "3. Core Operations", default_stage: "gate", description: "Operational service step" },
  { id: "use_phase", name: "Customer use phase", node_type: "process", default_unit: "kg", category: "4. Use & End-of-Life", default_stage: "use", description: "Product use stage" },
  { id: "recycling_loop", name: "Reuse / recycling recovery", node_type: "process", default_unit: "kg", category: "4. Use & End-of-Life", default_stage: "grave", description: "Recovery or recycling loop" },
  { id: "grave_disposal", name: "End-of-life treatment", node_type: "process", default_unit: "kg", category: "4. Use & End-of-Life", default_stage: "grave", description: "End-of-life disposal stage" },
  { id: "final_product", name: "Delivered product / service (FU)", node_type: "product", default_unit: "kg", category: "5. Outputs & Boundaries", default_stage: "gate", description: "Functional unit output" },
  { id: "environment", name: "Environment (emissions sink)", node_type: "environment", default_unit: "kg", category: "5. Outputs & Boundaries", default_stage: "gate", description: "Air/water/soil sink" },
  { id: "waste_sink", name: "Waste / effluent sink", node_type: "waste", default_unit: "kg", category: "5. Outputs & Boundaries", default_stage: "grave", description: "Receiving waste sink" },
  { id: "system_boundary", name: "System boundary frame", node_type: "boundary", default_unit: "kg", category: "5. Outputs & Boundaries", default_stage: "gate", description: "Group foreground vs background" },
];

const OFFLINE_STRUCTURAL_FLOWS = [
  { id: "raw_material", name: "Raw material / feedstock", kind: "material", default_unit: "kg" },
  { id: "intermediate_material", name: "Intermediate output", kind: "material", default_unit: "kg" },
  { id: "finished_product", name: "Delivered product / output", kind: "material", default_unit: "kg" },
  { id: "electricity_grid", name: "Electricity (grid)", kind: "energy", default_unit: "kWh" },
  { id: "thermal_energy", name: "Thermal heat / energy", kind: "energy", default_unit: "MJ" },
  { id: "freight_transport", name: "Freight transport", kind: "material", default_unit: "tkm" },
  { id: "co2_fossil", name: "CO2 (to air)", kind: "emission", default_unit: "kg" },
  { id: "solid_waste", name: "Solid process waste", kind: "material", default_unit: "kg" },
];

function createInitialPlaceholderDiagram() {
  return {
    project: {
      name: "Cradle-to-Gate Starting Structure",
      functional_unit: { node: "final_product", amount: 1, unit: "kg" },
      method: "gwp100_ar6",
      scope: "cradle_to_gate",
      description: "Generic cradle-to-gate starting skeleton. Replace placeholder values with measured data.",
    },
    nodes: [
      { id: "raw_input", type: "source", name: "Raw material / feedstock", x: 80, y: 90, stage: "cradle", data_quality: "generic" },
      { id: "energy_supply", type: "source", name: "Grid electricity", x: 80, y: 240, stage: "cradle", data_quality: "generic" },
      { id: "core_process", type: "process", name: "Core production step", x: 380, y: 150, stage: "gate", data_quality: "site_specific" },
      { id: "final_product", type: "product", name: "Delivered product (FU)", x: 680, y: 150, stage: "gate", data_quality: "site_specific" },
      { id: "env", type: "environment", name: "Environment (direct emissions)", x: 380, y: 330, stage: "gate", data_quality: "generic" },
    ],
    edges: [
      { from: "raw_input", to: "core_process", flow: "raw_material", kind: "material", amount: 1.0, unit: "kg", source: "starting structure placeholder" },
      { from: "energy_supply", to: "core_process", flow: "electricity_grid", kind: "energy", amount: 1.0, unit: "kWh", source: "starting structure placeholder" },
      { from: "core_process", to: "final_product", flow: "finished_product", kind: "material", amount: 1.0, unit: "kg", source: "starting structure placeholder" },
    ],
  };
}

function openDatabasesDialog() {
  openDatabasesModal({
    onImportDiagram: (diagram) => {
      store.setDiagram(diagram, { recordHistory: true });
      store.setViewMode("editor");
      canvas.fitToDiagram();
      showToast(`Imported "${diagram.project.name}" to canvas.`);
    },
  });
}

async function loadLibraryFromApi({ notifySuccess = false } = {}) {
  try {
    const [processes, flows, units, methods, scopes, gridRegions, blueprints, templates] = await Promise.all([
      api.getLibrary("processes"),
      api.getLibrary("flows"),
      api.getLibrary("units"),
      api.getLibrary("methods"),
      api.getLibrary("scopes"),
      api.getLibrary("grid_regions"),
      api.getBlueprints().catch(() => []),
      api.getTemplates().catch(() => []),
    ]);
    store.apiOnline = true;
    store.setLibrary({ processes, flows, units, methods, scopes, gridRegions, blueprints, templates });
    if (notifySuccess) showToast("Connected to EcoLens API.");
    return true;
  } catch {
    store.apiOnline = false;
    store.setLibrary({
      processes: OFFLINE_STRUCTURAL_STEPS,
      flows: OFFLINE_STRUCTURAL_FLOWS,
      units: [
        { symbol: "kg", name: "Kilogram" },
        { symbol: "t", name: "Tonne" },
        { symbol: "kWh", name: "Kilowatt-hour" },
        { symbol: "MJ", name: "Megajoule" },
        { symbol: "tkm", name: "Tonne-km" },
        { symbol: "item", name: "Item / unit" },
      ],
      methods: [],
      scopes: [],
      gridRegions: [],
      blueprints: [],
      templates: [],
    });
    showToast("API offline — start .venv/bin/python api/index.py to calculate & browse databases.");
    return false;
  }
}

const libraryHandlers = {
  onAddCenterNode: addItemToCenter,
  onSelectBlank: loadBlankDiagram,
  onSelectBlueprint: loadBlueprintById,
  onSelectTemplate: loadTemplateById,
  onApplyOrAddFlow: applyOrAddFlow,
  onOpenDatabases: openDatabasesDialog,
  onRetryApi: async () => {
    const ok = await loadLibraryFromApi({ notifySuccess: true });
    if (ok) runChecksNow();
  },
};

async function initApp() {
  window.__ECOLENS_BOOTED__ = true;
  try {
    initThemeToggle(() => {
      canvas.render();
      renderResultsView();
    });
  } catch (err) {
    console.warn("Theme toggle init error:", err);
  }
  try {
    initCursorFlow();
  } catch (err) {
    console.warn("Cursor flow init error:", err);
  }
  try {
    initChecksToggle();
    bindTopbarAndShortcuts();
  } catch (err) {
    console.warn("Topbar bind error:", err);
  }

  store.subscribe((_, reason) => renderAll(reason));

  // Render immediately synchronously so Library, Canvas, and Properties never appear blank.
  store.setLibrary({
    processes: OFFLINE_STRUCTURAL_STEPS,
    flows: OFFLINE_STRUCTURAL_FLOWS,
    units: [
      { symbol: "kg", name: "Kilogram" },
      { symbol: "kWh", name: "Kilowatt-hour" },
      { symbol: "tkm", name: "Tonne-km" },
      { symbol: "item", name: "Item / unit" },
    ],
    methods: [],
    scopes: [],
    gridRegions: [],
    blueprints: [],
    templates: [],
  });

  const saved = store.loadSavedDiagram();
  store.setDiagram(saved || createInitialPlaceholderDiagram());
  renderLibraryPanel(libraryHandlers);
  canvas.fitToDiagram();

  const ok = await loadLibraryFromApi();
  if (ok) {
    const params = new URLSearchParams(window.location.search);
    if (params.get("blueprint") || params.get("template") || !saved) {
      await loadInitialDiagram();
    }
    canvas.fitToDiagram();
    runChecksNow();
  }
}

initApp().catch((err) => {
  console.error("EcoLens startup error:", err);
  const libEl = document.getElementById("library-panel");
  if (libEl && !libEl.innerHTML.trim()) {
    libEl.innerHTML = `<div class="library-offline-banner"><strong>Startup Error</strong><div style="font-size:0.74rem;">${escapeHtml(err?.message || String(err))}</div></div>`;
  }
});
