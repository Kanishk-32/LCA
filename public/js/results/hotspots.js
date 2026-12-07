import { escapeHtml, formatNumber } from "../utils.js?v=20261206";

let chartMode = "bar"; // "bar" | "waterfall"

export function renderHotspots(container, calculation, onFocusNode) {
  if (!container || !calculation) return;
  const { solution, contributions } = calculation.result;
  const boxes = contributions.by_box || [];
  const total = solution.total_impact || 0;

  if (!boxes.length) {
    container.innerHTML = `<p style="color: var(--text-muted);">No process contributions available.</p>`;
    return;
  }

  const maxBar = Math.max(1e-9, ...boxes.map((b) => Math.abs(b.impact)));

  const renderBarRows = () =>
    boxes
      .map((box) => {
        const widthPct = Math.min(100, (Math.abs(box.impact) / maxBar) * 100);
        const scopeTag =
          box.ghg_scope === "scope_2"
            ? " • Scope 2"
            : box.ghg_scope === "scope_3"
              ? " • Scope 3"
              : box.ghg_scope === "scope_1"
                ? " • Scope 1"
                : "";
        const shareNum = Number(box.share_pct ?? 0);
        const creditTag = box.impact < 0 ? " • Credit" : "";
        const color =
          box.impact < 0
            ? "linear-gradient(90deg, #10b981, #059669)"
            : shareNum >= 40
              ? "linear-gradient(90deg, #f97316, #e11d48)"
              : shareNum >= 15
                ? "linear-gradient(90deg, #f59e0b, #f97316)"
                : "linear-gradient(90deg, #0d9488, #2563eb)";
        return `
          <button
            class="hotspot-row"
            data-hotspot-node="${escapeHtml(box.node_id)}"
            type="button"
            title="${escapeHtml(box.scope_detail || "Click to inspect step on canvas")}"
          >
            <div class="hotspot-row-head">
              <span><strong>${escapeHtml(box.node_name)}</strong> <span style="color: var(--text-muted); font-size: 0.76rem;">(${escapeHtml(box.node_type)}${scopeTag}${creditTag})</span></span>
              <span class="mono">${formatNumber(box.impact)} ${escapeHtml(solution.impact_unit)} • ${shareNum.toFixed(1)}%</span>
            </div>
            <div class="hotspot-track">
              <div class="hotspot-fill" style="width: ${widthPct}%; background: ${color};"></div>
            </div>
          </button>
        `;
      })
      .join("");

  const renderWaterfallRows = () => {
    let peakRun = 0;
    const runPeaks = boxes.map((b) => {
      peakRun += b.impact;
      return Math.abs(peakRun);
    });
    let running = 0;
    const scaleMax = Math.max(
      1e-9,
      Math.abs(total),
      ...runPeaks,
      ...boxes.map((b) => Math.abs(b.impact))
    );
    const rows = boxes.map((box) => {
      const start = running;
      running += box.impact;
      const leftPct = Math.max(0, (Math.min(start, running) / scaleMax) * 100);
      const widthPct = Math.max(2, (Math.abs(box.impact) / scaleMax) * 100);
      const deltaPrefix = box.impact >= 0 ? "+" : "";
      return `
        <button class="hotspot-row" data-hotspot-node="${escapeHtml(box.node_id)}" type="button">
          <div class="hotspot-row-head">
            <strong>${escapeHtml(box.node_name)}</strong>
            <span class="mono">${deltaPrefix}${formatNumber(box.impact)} → ${formatNumber(running)} ${escapeHtml(solution.impact_unit)}</span>
          </div>
          <div class="hotspot-track">
            <div class="hotspot-fill" style="margin-left: ${Math.min(98, leftPct)}%; width: ${Math.min(100 - leftPct, widthPct)}%; background: var(--brand);"></div>
          </div>
        </button>
      `;
    });

    rows.push(`
      <div class="hotspot-row" style="cursor: default; background: var(--bg-subtle);">
        <div class="hotspot-row-head">
          <strong>Total Footprint</strong>
          <span class="mono">${formatNumber(total)} ${escapeHtml(solution.impact_unit)} (100%)</span>
        </div>
        <div class="hotspot-track">
          <div class="hotspot-fill" style="width: 100%; background: var(--product);"></div>
        </div>
      </div>
    `);
    return rows.join("");
  };

  container.innerHTML = `
    <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px;">
      <div class="panel-title">Hotspot Ranking</div>
      <div style="display: flex; gap: 6px;">
        <button class="btn btn-sm ${chartMode === "bar" ? "is-active" : ""}" data-chart-mode="bar" type="button">Bars</button>
        <button class="btn btn-sm ${chartMode === "waterfall" ? "is-active" : ""}" data-chart-mode="waterfall" type="button">Waterfall</button>
      </div>
    </div>
    <div style="display: grid; gap: 8px;">
      ${chartMode === "waterfall" ? renderWaterfallRows() : renderBarRows()}
    </div>
  `;

  container.querySelectorAll("[data-chart-mode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      chartMode = btn.dataset.chartMode;
      renderHotspots(container, calculation, onFocusNode);
    });
  });

  container.querySelectorAll("[data-hotspot-node]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (onFocusNode) onFocusNode(btn.dataset.hotspotNode);
    });
  });
}
