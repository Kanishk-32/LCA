import { api } from "../api.js?v=20261206";
import { store } from "../state.js?v=20261206";
import { escapeHtml, formatNumber, showToast } from "../utils.js?v=20261206";

function renderSensitivitySection(host) {
  const activeDiag = store.getActiveDiagramForApi();
  const params = activeDiag?.parameters || store.diagram?.parameters || [];
  if (!params.length) {
    host.innerHTML = `
      <div class="card">
        <div class="panel-title" style="margin-bottom: 6px;">Parameter Sensitivity Sweep</div>
        <p style="font-size: 0.84rem; color: var(--text-secondary); margin: 0;">
          No model parameters defined yet. Open <strong>Project Settings → Model Parameters</strong> in the right sidebar to add parameters and reference them in flow formulas (e.g. <code>0.58 * steam_ratio</code>).
        </p>
      </div>
    `;
    return;
  }

  host.innerHTML = `
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px;">
        <div>
          <div class="panel-title">Parameter Sensitivity (One-at-a-Time Tornado)</div>
          <div style="font-size:0.78rem;color:var(--text-secondary);">${params.length} active parameter(s) swept across declared bounds</div>
        </div>
        <button id="btn-run-sensitivity" class="btn btn-sm btn-primary" type="button">Run Sensitivity Sweep</button>
      </div>
      <div id="sensitivity-output" style="font-size:0.84rem;color:var(--text-secondary);">
        Click <strong>Run Sensitivity Sweep</strong> to evaluate how each parameter shifts the total footprint.
      </div>
    </div>
  `;

  host.querySelector("#btn-run-sensitivity")?.addEventListener("click", async () => {
    const btn = host.querySelector("#btn-run-sensitivity");
    const outEl = host.querySelector("#sensitivity-output");
    btn.disabled = true;
    btn.textContent = "Sweeping...";
    try {
      const diag = store.getActiveDiagramForApi();
      const steps = Number(store.runtimeDefaults?.sensitivity_steps) || 7;
      const res = await api.runSensitivity(diag, null, steps);
      const maxSwing = Math.max(...res.parameters.map((p) => p.swing_abs), 1e-12);
      outEl.innerHTML = `
        <div style="margin-bottom:10px;font-size:0.8rem;">
          Baseline: <strong class="mono">${formatNumber(res.baseline_impact)} ${escapeHtml(res.impact_unit)}</strong> (${escapeHtml(res.method_name)})
        </div>
        <div style="display:grid;gap:8px;">
          ${res.parameters
            .map((p) => {
              const widthPct = Math.min(100, (p.swing_abs / maxSwing) * 100);
              return `
                <div style="border:1px solid var(--border);border-radius:var(--radius-sm);padding:8px 10px;background:var(--bg-subtle);">
                  <div style="display:flex;justify-content:space-between;font-size:0.82rem;font-weight:650;">
                    <span><code>${escapeHtml(p.name)}</code> [${formatNumber(p.min_value)} → ${formatNumber(p.max_value)} ${escapeHtml(p.unit || "")}]</span>
                    <span class="mono">Δ ${formatNumber(p.swing_abs)} ${escapeHtml(res.impact_unit)} (${Number(p.swing_pct ?? 0).toFixed(1)}%)</span>
                  </div>
                  <div style="height:8px;border-radius:99px;background:var(--bg-muted);margin:6px 0;overflow:hidden;">
                    <div style="height:100%;width:${widthPct.toFixed(1)}%;background:var(--accent);"></div>
                  </div>
                  <div style="display:flex;justify-content:space-between;font-size:0.74rem;color:var(--text-secondary);" class="mono">
                    <span>At min: ${formatNumber(p.impact_at_min)}</span>
                    <span>Base (${formatNumber(p.baseline_value)}): ${formatNumber(res.baseline_impact)}</span>
                    <span>At max: ${formatNumber(p.impact_at_max)}</span>
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>
      `;
    } catch (err) {
      outEl.innerHTML = `<span style="color:var(--err);">${escapeHtml(err.message)}</span>`;
      showToast(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Run Sensitivity Sweep";
    }
  });
}

function renderMonteCarloSection(host) {
  const defaults = store.runtimeDefaults || {};
  const mcDefault = Number(defaults.mc_iterations) || 250;
  const mcMin = Number(defaults.mc_min_iterations) || 10;
  const mcMax = Number(defaults.mc_max_iterations) || 2000;
  const sdDefault = Number(defaults.uncertainty_sd_pct ?? 10);
  host.innerHTML = `
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px;">
        <div>
          <div class="panel-title">Monte Carlo Uncertainty Analysis</div>
          <div style="font-size:0.78rem;color:var(--text-secondary);">Stochastic matrix propagation (edges without explicit uncertainty use default % SD)</div>
        </div>
        <div style="display:flex;gap:8px;align-items:center;">
          <label style="font-size:0.76rem;color:var(--text-secondary);">Runs</label>
          <input id="mc-iterations" class="input mono" type="number" min="${mcMin}" max="${mcMax}" step="50" value="${mcDefault}" style="width:76px;height:30px;padding:4px 8px;" />
          <label style="font-size:0.76rem;color:var(--text-secondary);">Default SD %</label>
          <input id="mc-sd-pct" class="input mono" type="number" min="0" max="200" step="1" value="${sdDefault}" style="width:66px;height:30px;padding:4px 8px;" />
          <button id="btn-run-montecarlo" class="btn btn-sm btn-primary" type="button">Run Monte Carlo</button>
        </div>
      </div>
      <div id="mc-output" style="font-size:0.84rem;color:var(--text-secondary);">
        Click <strong>Run Monte Carlo</strong> to compute p5 / median / p95 confidence intervals and distribution histogram.
      </div>
    </div>
  `;

  host.querySelector("#btn-run-montecarlo")?.addEventListener("click", async () => {
    const btn = host.querySelector("#btn-run-montecarlo");
    const outEl = host.querySelector("#mc-output");
    const iterations = Number(host.querySelector("#mc-iterations")?.value) || mcDefault;
    const rawSd = host.querySelector("#mc-sd-pct")?.value;
    const sdPct = rawSd === "" || rawSd == null ? sdDefault : Math.max(0, Number(rawSd) || 0);
    btn.disabled = true;
    btn.textContent = "Simulating...";
    try {
      const res = await api.runMonteCarlo(store.getActiveDiagramForApi(), iterations, sdPct);
      const maxCount = Math.max(...(res.histogram || []).map((b) => b.count), 1);
      outEl.innerHTML = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px;margin-bottom:12px;">
          <div style="padding:9px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--bg-subtle);">
            <div style="font-size:0.72rem;color:var(--text-muted);">Median (p50)</div>
            <div class="mono" style="font-size:1.05rem;font-weight:700;">${formatNumber(res.p50)} ${escapeHtml(res.impact_unit)}</div>
          </div>
          <div style="padding:9px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--bg-subtle);">
            <div style="font-size:0.72rem;color:var(--text-muted);">90% Interval (p5 – p95)</div>
            <div class="mono" style="font-size:0.9rem;font-weight:700;">${formatNumber(res.p5)} – ${formatNumber(res.p95)}</div>
          </div>
          <div style="padding:9px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--bg-subtle);">
            <div style="font-size:0.72rem;color:var(--text-muted);">Mean ± SD</div>
            <div class="mono" style="font-size:0.9rem;font-weight:700;">${formatNumber(res.mean)} ± ${formatNumber(res.std)}</div>
          </div>
          <div style="padding:9px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--bg-subtle);">
            <div style="font-size:0.72rem;color:var(--text-muted);">CV / Valid Runs</div>
            <div class="mono" style="font-size:0.9rem;font-weight:700;">${Number(res.cv_pct ?? 0).toFixed(1)}% · ${res.successful_runs}/${res.iterations}</div>
          </div>
        </div>
        <div style="font-size:0.76rem;color:var(--text-secondary);margin-bottom:6px;">Frequency distribution (${res.uncertain_edges} sampled flows)</div>
        <div style="display:flex;align-items:flex-end;gap:4px;height:96px;padding:8px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--bg-subtle);">
          ${(res.histogram || [])
            .map((bin) => {
              const hPct = Math.max(4, (bin.count / maxCount) * 100);
              const tip = `${formatNumber(bin.start)} – ${formatNumber(bin.end)} ${res.impact_unit}: ${bin.count} runs`;
              return `<div title="${escapeHtml(tip)}" style="flex:1;height:${hPct.toFixed(1)}%;background:var(--accent);border-radius:3px 3px 0 0;opacity:0.88;"></div>`;
            })
            .join("")}
        </div>
      `;
    } catch (err) {
      outEl.innerHTML = `<span style="color:var(--err);">${escapeHtml(err.message)}</span>`;
      showToast(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Run Monte Carlo";
    }
  });
}

export function renderLevel2View(body) {
  const sensHost = document.createElement("div");
  const mcHost = document.createElement("div");
  body.appendChild(sensHost);
  body.appendChild(mcHost);
  renderSensitivitySection(sensHost);
  renderMonteCarloSection(mcHost);
}
