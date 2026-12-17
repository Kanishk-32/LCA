import { api } from "../api.js?v=20261206";
import { store } from "../state.js?v=20261206";
import { escapeHtml, formatNumber, showToast } from "../utils.js?v=20261206";

export async function renderCompareView(container) {
  if (!container || !store.diagram) return;

  const templates = store.library.templates || [];
  const hasBaseline = Boolean(store.baseline);

  container.innerHTML = `
    <div style="display: grid; gap: 14px;">
      <div class="card" style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px;">
        <div>
          <strong>Scenario Comparison</strong>
          <div style="font-size: 0.82rem; color: var(--text-secondary);">
            ${
              hasBaseline
                ? `Baseline: <strong>${escapeHtml(store.baseline.project.name)}</strong> vs. Current: <strong>${escapeHtml(store.diagram.project.name)}</strong>`
                : "Save a baseline snapshot or pick a template below to compare against your current diagram."
            }
          </div>
        </div>
        <div style="display: flex; flex-wrap: wrap; gap: 8px; align-items: center;">
          <button class="btn btn-sm" id="cmp-save-baseline" type="button">Set Current as Baseline</button>
          <select class="select" id="cmp-template-select" style="width: auto; min-width: 190px;">
            <option value="">Load template as baseline…</option>
            ${templates.map((t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.name)}</option>`).join("")}
          </select>
          <button class="btn btn-sm btn-primary" id="cmp-run" type="button" ${!hasBaseline ? "disabled" : ""}>Compare Now</button>
        </div>
      </div>

      <div id="cmp-results-body"></div>
    </div>
  `;

  container.querySelector("#cmp-save-baseline")?.addEventListener("click", () => {
    const active = store.getActiveDiagramForApi();
    if (!active) return;
    store.setBaseline(active, { silent: true });
    showToast("Saved current diagram as baseline.");
    renderCompareView(container);
  });

  container.querySelector("#cmp-template-select")?.addEventListener("change", async (e) => {
    const id = e.target.value;
    if (!id) return;
    try {
      const tmpl = await api.getTemplate(id);
      store.setBaseline(tmpl.diagram, { silent: true });
      await renderCompareView(container);
    } catch (err) {
      showToast(err.message);
    }
  });

  container.querySelector("#cmp-run")?.addEventListener("click", () => runAndPaintComparison(container));

  if (hasBaseline) {
    await runAndPaintComparison(container);
  }
}

async function runAndPaintComparison(container) {
  const body = container.querySelector("#cmp-results-body");
  const activeDiag = store.getActiveDiagramForApi();
  if (!body || !store.baseline || !activeDiag) return;

  body.innerHTML = `<div class="card" style="color: var(--text-muted);">Comparing scenarios...</div>`;
  try {
    const cmp = await api.compare(store.baseline, activeDiag);
    store.comparison = cmp;

    const improved = cmp.delta_impact < 0;
    const unchanged = Math.abs(cmp.delta_impact) < 1e-9;
    const badgeColor = unchanged ? "var(--text-secondary)" : improved ? "var(--ok)" : "var(--err)";
    const sign = cmp.delta_impact > 0 ? "+" : "";
    const pctNum = Number(cmp.delta_pct);
    const pctText = cmp.delta_pct != null && Number.isFinite(pctNum)
      ? ` (${sign}${pctNum.toFixed(1)}%)`
      : "";

    const compatBanner = cmp.compatibility_warnings?.length
      ? `
        <div class="card" style="margin-bottom: 12px; border-color: ${cmp.comparable === false ? "var(--err)" : "var(--warn)"}; background: rgba(217, 119, 6, 0.08);">
          <div class="panel-title" style="margin-bottom: 6px; color: ${cmp.comparable === false ? "var(--err)" : "var(--warn)"};">
            ${cmp.comparable === false ? "⚠ Indicative Comparison Only — Compatibility Warning" : "⚠ Comparison Compatibility Notes"}
          </div>
          <ul style="margin: 0; padding-left: 18px; font-size: 0.82rem; color: var(--text-primary); display: grid; gap: 4px;">
            ${cmp.compatibility_warnings.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}
          </ul>
        </div>
      `
      : "";

    const changesCard = cmp.change_summary?.length
      ? `
        <div class="card" style="margin-bottom: 12px;">
          <div class="panel-title" style="margin-bottom: 6px;">Model Changes Between Versions (${cmp.change_summary.length})</div>
          <ul style="margin: 0; padding-left: 18px; font-size: 0.8rem; color: var(--text-secondary); display: grid; gap: 3px;">
            ${cmp.change_summary.map((ch) => `<li>${escapeHtml(ch)}</li>`).join("")}
          </ul>
        </div>
      `
      : "";

    body.innerHTML = `
      ${compatBanner}
      ${changesCard}
      <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-bottom: 14px;">
        <div class="card">
          <div class="panel-title">Baseline</div>
          <div class="mono" style="font-size: 1.4rem; font-weight: 700; margin-top: 6px;">
            ${formatNumber(cmp.baseline_impact)} <span style="font-size: 0.85rem; color: var(--text-muted);">${escapeHtml(cmp.impact_unit)}</span>
          </div>
          <div style="font-size: 0.78rem; color: var(--text-secondary); margin-top: 2px;">${escapeHtml(cmp.baseline_name)}</div>
        </div>

        <div class="card">
          <div class="panel-title">Current Scenario</div>
          <div class="mono" style="font-size: 1.4rem; font-weight: 700; margin-top: 6px;">
            ${formatNumber(cmp.alternative_impact)} <span style="font-size: 0.85rem; color: var(--text-muted);">${escapeHtml(cmp.impact_unit)}</span>
          </div>
          <div style="font-size: 0.78rem; color: var(--text-secondary); margin-top: 2px;">${escapeHtml(cmp.alternative_name)}</div>
        </div>

        <div class="card">
          <div class="panel-title">Difference</div>
          <div class="mono" style="font-size: 1.4rem; font-weight: 700; margin-top: 6px; color: ${badgeColor};">
            ${sign}${formatNumber(cmp.delta_impact)} ${escapeHtml(cmp.impact_unit)}
          </div>
          <div style="font-size: 0.78rem; color: ${badgeColor}; margin-top: 2px;">
            ${unchanged ? "No change" : improved ? `Reduction${pctText}` : `Increase${pctText}`}
          </div>
        </div>
      </div>

      ${
        cmp.scope_deltas?.length
          ? `
        <div class="card" style="margin-bottom: 14px;">
          <div class="panel-title" style="margin-bottom: 10px;">Scope 1 / 2 / 3 Differences</div>
          <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px;">
            ${cmp.scope_deltas
              .map((sd) => {
                const sSign = sd.delta_impact > 0 ? "+" : "";
                const sColor = sd.delta_impact < 0 ? "var(--ok)" : sd.delta_impact > 0 ? "var(--err)" : "var(--text-muted)";
                return `
                  <div style="padding: 10px; border: 1px solid var(--border); border-radius: var(--radius-sm); background: var(--bg-subtle);">
                    <div style="font-size: 0.74rem; color: var(--text-muted); font-weight: 700;">${escapeHtml(sd.label)}</div>
                    <div class="mono" style="font-size: 1.05rem; font-weight: 700; color: ${sColor}; margin-top: 4px;">
                      ${sSign}${formatNumber(sd.delta_impact)} ${escapeHtml(cmp.impact_unit)}
                    </div>
                    <div style="font-size: 0.74rem; color: var(--text-secondary); margin-top: 2px;">
                      ${formatNumber(sd.baseline_impact)} → ${formatNumber(sd.alternative_impact)}
                    </div>
                  </div>
                `;
              })
              .join("")}
          </div>
        </div>
      `
          : ""
      }

      <div class="card">
        <div class="panel-title" style="margin-bottom: 10px;">Per-Step Differences</div>
        <div style="overflow-x: auto;">
          <table style="width: 100%; border-collapse: collapse; font-size: 0.84rem;">
            <thead>
              <tr style="text-align: left; border-bottom: 1px solid var(--border); color: var(--text-muted);">
                <th style="padding: 6px 8px;">Step</th>
                <th style="padding: 6px 8px;">Baseline</th>
                <th style="padding: 6px 8px;">Current</th>
                <th style="padding: 6px 8px;">Delta</th>
              </tr>
            </thead>
            <tbody>
              ${cmp.box_deltas
                .map((row) => {
                  const rowSign = row.delta_impact > 0 ? "+" : "";
                  const rowColor = row.delta_impact < 0 ? "var(--ok)" : row.delta_impact > 0 ? "var(--err)" : "var(--text-muted)";
                  return `
                    <tr style="border-bottom: 1px solid var(--bg-muted);">
                      <td style="padding: 7px 8px; font-weight: 600;">${escapeHtml(row.node_name)}</td>
                      <td style="padding: 7px 8px;" class="mono">${formatNumber(row.baseline_impact)}</td>
                      <td style="padding: 7px 8px;" class="mono">${formatNumber(row.alternative_impact)}</td>
                      <td style="padding: 7px 8px; color: ${rowColor}; font-weight: 600;" class="mono">${rowSign}${formatNumber(row.delta_impact)}</td>
                    </tr>
                  `;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  } catch (err) {
    body.innerHTML = `<div class="card" style="border-color: var(--err); color: var(--err);">${escapeHtml(err.message)}</div>`;
  }
}
