import { api } from "./api.js?v=20261206";
import { store } from "./state.js?v=20261206";
import { createModal } from "./ui/modal.js?v=20261206";
import { escapeHtml, formatNumber, showToast } from "./utils.js?v=20261206";

function isSearchableProcessDb(db) {
  return Boolean(db?.indexed && db.process_count > 0 && db.format !== "lcia_xlsx");
}

function renderDbInventoryPills(databases, activeDbId = "") {
  if (!databases?.length) {
    return `<span class="db-source-pill is-pending">No database archives detected in data/databases or data/packs.</span>`;
  }
  return databases
    .map((db) => {
      const counts = [];
      if (db.process_count) counts.push(`${db.process_count.toLocaleString()} processes`);
      if (db.method_count) counts.push(`${db.method_count} methods`);
      if (db.category_count) counts.push(`${db.category_count} categories`);
      const badgeText = counts.length ? counts.join(" · ") : db.format;
      const statusDot = db.indexed ? "●" : "○";
      const statusColor = db.indexed ? "var(--ok)" : "var(--warn)";
      const title = db.note ? ` title="${escapeHtml(db.note)}"` : "";
      const searchable = isSearchableProcessDb(db);
      const activeCls = searchable && activeDbId === db.id ? " is-active" : "";
      const cls = db.indexed ? `db-source-pill${activeCls}` : "db-source-pill is-pending";
      const inner = `
        <span style="color:${statusColor};font-weight:700;">${statusDot}</span>
        <strong>${escapeHtml(db.name)}</strong>
        <span style="color:var(--text-secondary);">${escapeHtml(badgeText)}</span>
      `;
      if (searchable) {
        return `<button type="button" class="${cls}" data-filter-db-id="${escapeHtml(db.id)}"${title}>${inner}</button>`;
      }
      return `<span class="${cls}"${title}>${inner}</span>`;
    })
    .join("");
}

function renderDbSourcesSummary(databases, methods, activeDbId = "") {
  const indexed = (databases || []).filter((d) => d.indexed);
  const pending = (databases || []).filter((d) => !d.indexed);
  const totalProcs = indexed
    .filter((d) => d.format !== "lcia_xlsx")
    .reduce((acc, d) => acc + (d.process_count || 0), 0);
  const totalMethods = methods?.length ?? indexed.reduce((acc, d) => acc + (d.method_count || 0), 0);
  const activeDb = activeDbId ? indexed.find((d) => d.id === activeDbId) : null;

  return `
    <span><strong>${indexed.length}</strong> indexed</span>
    <span>·</span>
    <span><strong>${totalProcs.toLocaleString()}</strong> processes</span>
    <span>·</span>
    <span><strong>${totalMethods}</strong> LCIA methods</span>
    ${pending.length ? `<span>·</span><span>${pending.length} .zolca export needed</span>` : ""}
    ${
      activeDb
        ? `<span class="badge" style="padding:2px 8px;font-size:0.72rem;">Filtered: ${escapeHtml(activeDb.name)}</span>`
        : ""
    }
  `;
}

export async function openDatabasesModal({ onImportDiagram }) {
  window.__ECOLENS_DATABASES_BRIDGE__ = {
    notifyToast: (message) => showToast(message),
  };
  if (window.__ECOLENS_DATABASES_CTRL__) {
    window.__ECOLENS_DATABASES_CTRL__.open({
      onImportDiagram,
      fallbackMethod: store.diagram?.project?.method || store.library?.methods?.[0]?.id || "gwp100_ar6",
      searchLimit: store.runtimeDefaults?.search_limit,
      maxUploadMb: store.runtimeDefaults?.max_upload_mb,
    });
    return;
  }
  document.getElementById("databases-modal-backdrop")?.remove();
  const { backdrop, card, close } = createModal({
    id: "databases-modal-backdrop",
    cardClass: "modal-card db-modal-card",
  });
  card.setAttribute("role", "dialog");
  card.setAttribute("aria-modal", "true");
  card.setAttribute("aria-label", "LCA Databases Explorer");

  card.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-shrink:0;flex-wrap:wrap;">
        <div>
          <span class="badge">openLCA Database &amp; Matrix Engine</span>
          <h3 style="margin:6px 0 2px;">Unit Process &amp; LCIA Explorer</h3>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-sm btn-primary" id="db-btn-new-process" type="button">+ New Process</button>
          <button class="btn btn-sm" id="db-btn-download-db" type="button">+ Download / Upload DB</button>
          <button class="btn btn-sm btn-ghost" id="db-modal-close" type="button">✕</button>
        </div>
      </div>

      <div class="db-sources-shell">
        <div class="db-sources-bar">
          <div id="db-sources-summary" class="db-sources-summary">Loading database index...</div>
          <button id="db-sources-toggle" class="btn btn-sm btn-ghost" type="button" aria-expanded="false">Sources ▾</button>
        </div>
        <div id="db-sources-strip" class="db-sources-strip hidden"></div>
      </div>

      <div class="db-toolbar">
        <input id="db-search-q" class="input" type="search" placeholder="Search unit processes (e.g., urea, ammonia, electricity, polyethylene)..." />
        <select id="db-filter-db" class="select" aria-label="Filter by database">
          <option value="">All databases</option>
        </select>
        <select id="db-filter-geo" class="select" aria-label="Filter by geography">
          <option value="">All geographies</option>
        </select>
        <select id="db-filter-cat" class="select" aria-label="Filter by category">
          <option value="">All categories</option>
        </select>
        <button id="db-search-btn" class="btn btn-sm btn-primary" type="button">Search</button>
      </div>

      <div class="db-split">
        <section class="db-list-pane">
          <div style="padding:8px 10px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;">
            <span class="panel-title">Unit Processes</span>
            <span id="db-list-count" style="font-size:0.74rem;color:var(--text-secondary);">—</span>
          </div>
          <div id="db-process-list" class="db-list-scroll">
            <div style="padding:14px;color:var(--text-secondary);font-size:0.84rem;">Loading processes...</div>
          </div>
        </section>

        <section class="db-detail-pane" id="db-detail-pane">
          <div class="db-detail-scroll">
            <div style="padding:18px;color:var(--text-secondary);font-size:0.86rem;">
              Select a unit process on the left to inspect its exchanges, pre-computed benchmarks, solve its full upstream product system (<code>s = A⁻¹f</code>), or import it onto the flow canvas.
            </div>
          </div>
        </section>
      </div>
  `;

  backdrop.querySelector("#db-modal-close")?.addEventListener("click", close);

  const summaryEl = backdrop.querySelector("#db-sources-summary");
  const sourcesToggleBtn = backdrop.querySelector("#db-sources-toggle");
  const stripEl = backdrop.querySelector("#db-sources-strip");
  const qInput = backdrop.querySelector("#db-search-q");
  const dbSelect = backdrop.querySelector("#db-filter-db");
  const geoSelect = backdrop.querySelector("#db-filter-geo");
  const catSelect = backdrop.querySelector("#db-filter-cat");
  const searchBtn = backdrop.querySelector("#db-search-btn");
  const listEl = backdrop.querySelector("#db-process-list");
  const countEl = backdrop.querySelector("#db-list-count");
  const detailEl = backdrop.querySelector("#db-detail-pane");
  const newProcessBtn = backdrop.querySelector("#db-btn-new-process");
  const downloadDbBtn = backdrop.querySelector("#db-btn-download-db");

  const PAGE_SIZE = Math.max(1, Number(store.runtimeDefaults?.search_limit) || 60);
  const state = {
    databases: [],
    methods: [],
    items: [],
    offset: 0,
    hasMore: false,
    sourcesOpen: false,
    selectedKey: null,
    selectedDetail: null,
    lastSolve: null,
    activeTab: "io",
    calcAmount: 1,
    calcMethodId: "",
    importDepth: "1",
    searchSeq: 0,
    detailSeq: 0,
  };

  function syncSourcesUi() {
    summaryEl.innerHTML = renderDbSourcesSummary(state.databases, state.methods, dbSelect.value);
    stripEl.innerHTML = renderDbInventoryPills(state.databases, dbSelect.value);
    stripEl.classList.toggle("hidden", !state.sourcesOpen);
    sourcesToggleBtn.setAttribute("aria-expanded", state.sourcesOpen ? "true" : "false");
    sourcesToggleBtn.textContent = state.sourcesOpen
      ? `Hide sources (${state.databases.length}) ▴`
      : `Sources (${state.databases.length}) ▾`;

    stripEl.querySelectorAll("[data-filter-db-id]").forEach((pillBtn) => {
      pillBtn.addEventListener("click", () => {
        const nextId = pillBtn.dataset.filterDbId || "";
        dbSelect.value = dbSelect.value === nextId ? "" : nextId;
        syncSourcesUi();
        runSearch({ append: false });
      });
    });
  }

  sourcesToggleBtn?.addEventListener("click", () => {
    state.sourcesOpen = !state.sourcesOpen;
    syncSourcesUi();
  });

  function renderProcessRows() {
    if (!state.items.length) {
      listEl.innerHTML = `<div style="padding:14px;color:var(--text-secondary);font-size:0.84rem;">No matching unit processes found. Try broadening your search or clearing filters.</div>`;
      return;
    }

    const rowsHtml = state.items
      .map((p) => {
        const key = `${p.db_id}::${p.process_id}`;
        const activeCls = state.selectedKey === key ? " is-selected" : "";
        const geoBadge = p.geography
          ? `<span class="badge" style="flex-shrink:0;max-width:110px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(p.geography)}</span>`
          : "";
        return `
          <button type="button" class="db-proc-row${activeCls}" data-db-id="${escapeHtml(p.db_id)}" data-proc-id="${escapeHtml(p.process_id)}">
            <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:6px;min-width:0;width:100%;">
              <span style="font-size:0.84rem;font-weight:650;line-height:1.3;min-width:0;flex:1 1 auto;overflow-wrap:anywhere;word-break:break-word;">${escapeHtml(p.name)}</span>
              ${geoBadge}
            </div>
            <div style="font-size:0.74rem;color:var(--text-secondary);display:flex;justify-content:space-between;gap:8px;align-items:center;min-width:0;width:100%;">
              <span style="min-width:0;flex:1 1 auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escapeHtml([p.db_id, p.category].filter(Boolean).join(" · "))}">${escapeHtml(p.db_id)}${p.category ? ` · ${escapeHtml(p.category)}` : ""}</span>
              <span class="mono" style="flex-shrink:0;white-space:nowrap;">${formatNumber(p.amount)} ${escapeHtml(p.unit)}</span>
            </div>
          </button>
        `;
      })
      .join("");

    const loadMoreHtml = state.hasMore
      ? `<button id="db-load-more" class="btn btn-sm" type="button" style="width:100%;margin-top:4px;">Load next ${PAGE_SIZE} processes</button>`
      : "";

    listEl.innerHTML = rowsHtml + loadMoreHtml;

    listEl.querySelectorAll(".db-proc-row").forEach((btn) => {
      btn.addEventListener("click", () => {
        loadDetail(btn.dataset.dbId, btn.dataset.procId);
      });
    });

    listEl.querySelector("#db-load-more")?.addEventListener("click", () => {
      runSearch({ append: true });
    });
  }

  async function runSearch({ append = false } = {}) {
    const seq = ++state.searchSeq;
    const nextOffset = append ? state.offset : 0;
    if (!append) {
      state.items = [];
      state.offset = 0;
      state.hasMore = false;
      listEl.innerHTML = `<div style="padding:14px;color:var(--text-secondary);font-size:0.84rem;">Searching...</div>`;
    } else {
      const moreBtn = listEl.querySelector("#db-load-more");
      if (moreBtn) {
        moreBtn.disabled = true;
        moreBtn.textContent = "Loading...";
      }
    }
    try {
      const batch = await api.searchDatabaseProcesses({
        q: qInput.value.trim(),
        db_id: dbSelect.value,
        geography: geoSelect.value,
        category: catSelect.value,
        limit: PAGE_SIZE,
        offset: nextOffset,
      });
      if (seq !== state.searchSeq) return;
      state.items = append ? [...state.items, ...batch] : batch;
      state.offset = nextOffset + batch.length;
      state.hasMore = batch.length === PAGE_SIZE;
      countEl.textContent = state.hasMore ? `${state.items.length}+ shown` : `${state.items.length} shown`;
      renderProcessRows();

      if (!append && !state.selectedKey && state.items.length) {
        loadDetail(state.items[0].db_id, state.items[0].process_id);
      }
    } catch (err) {
      if (!append) {
        listEl.innerHTML = `<div style="padding:14px;color:var(--err);font-size:0.84rem;">${escapeHtml(err.message)}</div>`;
      } else {
        showToast(err.message);
      }
    }
  }

  async function loadDetail(dbId, processId) {
    const seq = ++state.detailSeq;
    state.selectedKey = `${dbId}::${processId}`;
    state.lastSolve = null;
    state.activeTab = "io";
    listEl.querySelectorAll(".db-proc-row").forEach((el) => {
      el.classList.toggle("is-selected", el.dataset.dbId === dbId && el.dataset.procId === processId);
    });
    detailEl.innerHTML = `<div class="db-detail-scroll"><div style="padding:16px;color:var(--text-secondary);font-size:0.84rem;">Loading process exchanges...</div></div>`;
    try {
      const loaded = await api.getDatabaseProcess(dbId, processId);
      if (seq !== state.detailSeq) return;
      state.selectedDetail = loaded;
      renderDetail();
    } catch (err) {
      if (seq !== state.detailSeq) return;
      detailEl.innerHTML = `<div class="db-detail-scroll"><div style="padding:16px;color:var(--err);font-size:0.84rem;">${escapeHtml(err.message)}</div></div>`;
    }
  }

  function renderExchangeTable(rows, emptyMsg) {
    if (!rows.length) {
      return `<p style="font-size:0.8rem;color:var(--text-secondary);margin:6px 0 12px;">${escapeHtml(emptyMsg)}</p>`;
    }
    return `
      <div class="db-table-wrap">
        <table class="db-table">
          <thead>
            <tr>
              <th>Flow</th>
              <th>Category</th>
              <th style="text-align:right;">Amount</th>
              <th>Unit</th>
              <th>Loc</th>
            </tr>
          </thead>
          <tbody>
            ${rows
              .map(
                (r) => `
                <tr>
                  <td>${escapeHtml(r.flow_name)}</td>
                  <td style="color:var(--text-secondary);">${escapeHtml([r.category, r.sub_category].filter(Boolean).join(" / ") || "—")}</td>
                  <td class="mono" style="text-align:right;white-space:nowrap;">${formatNumber(r.amount)}</td>
                  <td class="mono" style="white-space:nowrap;">${escapeHtml(r.unit)}</td>
                  <td>${escapeHtml(r.location || "—")}</td>
                </tr>
              `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;
  }

  function renderResultsBody(solve) {
    if (!solve) {
      return `<p style="font-size:0.84rem;color:var(--text-secondary);">Click <strong>Solve Product System</strong> above to run recursive matrix linking (<code>s = A⁻¹f</code>, <code>g = Bs</code>, <code>h = Cg</code>) across the database.</p>`;
    }
    const primaryScore =
      solve.category_scores?.find((c) => c.category_name === solve.primary_category) || solve.category_scores?.[0];

    return `
      <div class="db-summary-cards">
        <div class="db-stat-card">
          <div style="font-size:0.72rem;color:var(--text-secondary);">${escapeHtml(solve.primary_category || "Primary Impact")}</div>
          <div class="mono" style="font-size:1.05rem;font-weight:700;margin-top:2px;">
            ${primaryScore ? `${formatNumber(primaryScore.total_impact)} ${escapeHtml(primaryScore.unit)}` : "—"}
          </div>
          ${
            primaryScore?.benchmark_impact != null
              ? `<div style="font-size:0.72rem;color:var(--text-secondary);margin-top:2px;">BAFU Benchmark: ${formatNumber(primaryScore.benchmark_impact)} ${escapeHtml(primaryScore.unit)}</div>`
              : ""
          }
        </div>
        <div class="db-stat-card">
          <div style="font-size:0.72rem;color:var(--text-secondary);">Linked Supply Chain Processes</div>
          <div class="mono" style="font-size:1.05rem;font-weight:700;margin-top:2px;">${Number(solve.linked_process_count ?? 0).toLocaleString()}</div>
          <div style="font-size:0.72rem;color:var(--text-secondary);margin-top:2px;">Matrix residual: ${Number(solve.residual_error ?? 0).toExponential(2)}</div>
        </div>
        <div class="db-stat-card">
          <div style="font-size:0.72rem;color:var(--text-secondary);">Method &amp; Functional Unit</div>
          <div style="font-size:0.84rem;font-weight:650;margin-top:2px;">${escapeHtml(solve.lcia_method_name)}</div>
          <div class="mono" style="font-size:0.74rem;color:var(--text-secondary);margin-top:2px;">${formatNumber(solve.functional_unit_amount)} ${escapeHtml(solve.functional_unit)}</div>
        </div>
      </div>

      <h4 style="margin:12px 0 6px;font-size:0.84rem;">Impact Categories (${solve.category_scores.length})</h4>
      ${
        solve.warnings?.length
          ? solve.warnings
              .map(
                (w) =>
                  `<div style="font-size:0.78rem;color:var(--warn);margin-bottom:8px;padding:6px 10px;border-radius:6px;border:1px solid rgba(245,158,11,0.35);background:rgba(245,158,11,0.08);">⚠ ${escapeHtml(w)}</div>`
              )
              .join("")
          : ""
      }
      <div class="db-table-wrap">
        <table class="db-table">
          <thead>
            <tr>
              <th>Category</th>
              <th style="text-align:right;">Calculated</th>
              <th>Unit</th>
              <th style="text-align:right;">BAFU Benchmark</th>
            </tr>
          </thead>
          <tbody>
            ${solve.category_scores
              .map(
                (c) => `
                <tr>
                  <td style="font-weight:${c.category_name === solve.primary_category ? "700" : "500"};">${escapeHtml(c.category_name)}</td>
                  <td class="mono" style="text-align:right;white-space:nowrap;">${formatNumber(c.total_impact)}</td>
                  <td class="mono">${escapeHtml(c.unit)}</td>
                  <td class="mono" style="text-align:right;white-space:nowrap;color:var(--text-secondary);">${c.benchmark_impact != null ? formatNumber(c.benchmark_impact) : "—"}</td>
                </tr>
              `
              )
              .join("")}
          </tbody>
        </table>
      </div>

      <h4 style="margin:12px 0 6px;font-size:0.84rem;">Top Upstream Process Contributors</h4>
      <div class="db-table-wrap">
        <table class="db-table">
          <thead>
            <tr>
              <th>Process</th>
              <th>Geo</th>
              <th style="text-align:right;">Scaling</th>
              <th style="text-align:right;">Impact</th>
              <th style="text-align:right;">Share</th>
            </tr>
          </thead>
          <tbody>
            ${(solve.top_processes || [])
              .map(
                (tp) => `
                <tr>
                  <td>${escapeHtml(tp.name)}</td>
                  <td>${escapeHtml(tp.geography || "—")}</td>
                  <td class="mono" style="text-align:right;white-space:nowrap;">${formatNumber(tp.scaling_factor)} ${escapeHtml(tp.unit)}</td>
                  <td class="mono" style="text-align:right;white-space:nowrap;">${formatNumber(tp.impact)}</td>
                  <td class="mono" style="text-align:right;white-space:nowrap;">${Number(tp.share_pct ?? 0).toFixed(1)}%</td>
                </tr>
              `
              )
              .join("")}
          </tbody>
        </table>
      </div>

      <h4 style="margin:12px 0 6px;font-size:0.84rem;">Top Contributing Elementary Flows</h4>
      <div class="db-table-wrap">
        <table class="db-table">
          <thead>
            <tr>
              <th>Elementary Flow</th>
              <th>Compartment</th>
              <th style="text-align:right;">Inventory Amount</th>
              <th style="text-align:right;">Impact</th>
            </tr>
          </thead>
          <tbody>
            ${(solve.top_elementary_flows || [])
              .map(
                (ef) => `
                <tr>
                  <td>${escapeHtml(ef.flow_name)}</td>
                  <td style="color:var(--text-secondary);">${escapeHtml(ef.compartment || "—")}</td>
                  <td class="mono" style="text-align:right;white-space:nowrap;">${formatNumber(ef.amount)} ${escapeHtml(ef.unit)}</td>
                  <td class="mono" style="text-align:right;white-space:nowrap;">${formatNumber(ef.impact)}</td>
                </tr>
              `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;
  }

  function renderDetail() {
    const p = state.selectedDetail;
    if (!p) return;

    const techInputs = (p.exchanges || []).filter((e) => e.is_input && !e.is_elementary);
    const techOutputs = (p.exchanges || []).filter((e) => !e.is_input && !e.is_elementary);
    const elemFlows = (p.exchanges || []).filter((e) => e.is_elementary);
    const defaultMethodObj =
      state.methods.find((m) => m.name.toLowerCase() === "ef v3.1") ||
      state.methods.find((m) => m.name.toLowerCase().includes("ipcc 2021")) ||
      state.methods[0];
    const selectedMethodId =
      state.calcMethodId || state.lastSolve?.lcia_method_id || defaultMethodObj?.id || "";

    const methodOptions = state.methods
      .map(
        (m) =>
          `<option value="${escapeHtml(m.id)}" ${m.id === selectedMethodId ? "selected" : ""}>${escapeHtml(m.name)} (${m.categories?.length || 0} cats)</option>`
      )
      .join("");

    let tabBody = "";
    if (state.activeTab === "io") {
      tabBody = `
        <h4 style="margin:4px 0 6px;font-size:0.84rem;">Outputs / Reference Product (${techOutputs.length})</h4>
        ${renderExchangeTable(techOutputs, "No technosphere output exchanges recorded.")}
        <h4 style="margin:8px 0 6px;font-size:0.84rem;">Technosphere Inputs (${techInputs.length})</h4>
        ${renderExchangeTable(techInputs, "No technosphere inputs recorded.")}
        <h4 style="margin:8px 0 6px;font-size:0.84rem;">Direct Elementary Flows (${elemFlows.length})</h4>
        ${renderExchangeTable(elemFlows, "No direct elementary flows recorded.")}
      `;
    } else if (state.activeTab === "lcia") {
      tabBody = renderResultsBody(state.lastSolve);
    } else {
      const bmEntries = Object.entries(p.benchmarks || {});
      tabBody = `
        <div style="display:grid;gap:8px;font-size:0.82rem;margin-bottom:14px;">
          <div><strong>Geography:</strong> ${escapeHtml(p.geography || "—")} · <strong>Time period:</strong> ${escapeHtml(p.time_period || "—")}</div>
          ${p.technology ? `<div><strong>Technology:</strong> ${escapeHtml(p.technology)}</div>` : ""}
          ${p.included_processes ? `<div><strong>Included processes:</strong> ${escapeHtml(p.included_processes)}</div>` : ""}
          ${p.general_comment ? `<div><strong>Comment:</strong> ${escapeHtml(p.general_comment)}</div>` : ""}
        </div>
        <h4 style="margin:8px 0 6px;font-size:0.84rem;">Pre-Computed Database Benchmarks (${bmEntries.length})</h4>
        ${
          bmEntries.length
            ? `<div class="db-table-wrap"><table class="db-table"><thead><tr><th>Metric</th><th style="text-align:right;">Value</th></tr></thead><tbody>${bmEntries
                .map(([k, v]) => `<tr><td>${escapeHtml(k)}</td><td class="mono" style="text-align:right;white-space:nowrap;">${formatNumber(v)}</td></tr>`)
                .join("")}</tbody></table></div>`
            : `<p style="font-size:0.8rem;color:var(--text-secondary);">No external benchmark row matched this process/geography.</p>`
        }
      `;
    }

    detailEl.innerHTML = `
      <div class="db-detail-header">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap;">
          <div style="min-width:0;flex:1 1 260px;">
            <div style="font-size:0.75rem;color:var(--text-secondary);">${escapeHtml([p.category, p.sub_category].filter(Boolean).join(" / ") || "Unit Process")}</div>
            <h3 style="margin:2px 0 4px;font-size:1rem;line-height:1.3;word-break:break-word;">${escapeHtml(p.name)}</h3>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:0.78rem;color:var(--text-secondary);">
              <span class="badge">${escapeHtml(p.db_id)}</span>
              <span class="badge">${escapeHtml(p.geography || "GLO")}</span>
              <span class="mono">Ref: ${formatNumber(p.amount)} ${escapeHtml(p.unit)}</span>
            </div>
          </div>
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
            <input id="db-calc-amount" class="input mono" type="number" step="any" min="0.0001" value="${state.calcAmount}" style="width:76px;height:30px;padding:4px 8px;" title="Functional unit amount" />
            <span class="mono" style="font-size:0.78rem;">${escapeHtml(p.unit)}</span>
            <select id="db-calc-method" class="select" style="width:auto;max-width:210px;height:30px;padding:2px 8px;font-size:0.78rem;" aria-label="LCIA Method">
              ${methodOptions || `<option value="">No LCIA methods indexed</option>`}
            </select>
            <button id="db-btn-solve" class="btn btn-sm btn-primary" type="button">Solve Product System</button>
            <select id="db-import-depth" class="select" style="width:auto;height:30px;padding:2px 6px;font-size:0.76rem;" title="Upstream tiers to expand on canvas">
              <option value="1" ${state.importDepth === "1" ? "selected" : ""}>Canvas: 1 tier</option>
              <option value="2" ${state.importDepth === "2" ? "selected" : ""}>Canvas: 2 tiers</option>
            </select>
            <button id="db-btn-import" class="btn btn-sm" type="button" title="Convert this process & upstream inputs into editable canvas nodes">+ Import to Canvas</button>
            ${
              p.db_id === "custom_processes" || String(p.process_id).startsWith("custom_")
                ? `<button id="db-btn-delete-custom" class="btn btn-sm btn-ghost" type="button" style="color:var(--err);" title="Delete this custom process">Delete</button>`
                : ""
            }
          </div>
        </div>
      </div>

      <div class="db-tabs">
        <button type="button" class="btn btn-sm ${state.activeTab === "io" ? "btn-primary" : "btn-ghost"}" data-db-tab="io">Inputs &amp; Outputs</button>
        <button type="button" class="btn btn-sm ${state.activeTab === "lcia" ? "btn-primary" : "btn-ghost"}" data-db-tab="lcia">LCIA Results${state.lastSolve ? " ●" : ""}</button>
        <button type="button" class="btn btn-sm ${state.activeTab === "meta" ? "btn-primary" : "btn-ghost"}" data-db-tab="meta">Benchmarks &amp; Notes</button>
      </div>

      <div class="db-detail-scroll">${tabBody}</div>
    `;

    detailEl.querySelector("#db-calc-amount")?.addEventListener("change", (e) => {
      const val = Number(e.target.value);
      if (Number.isFinite(val) && val > 0) state.calcAmount = val;
    });
    detailEl.querySelector("#db-calc-method")?.addEventListener("change", (e) => {
      state.calcMethodId = e.target.value;
    });
    detailEl.querySelector("#db-import-depth")?.addEventListener("change", (e) => {
      state.importDepth = e.target.value;
    });

    detailEl.querySelectorAll("[data-db-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeTab = btn.dataset.dbTab;
        renderDetail();
      });
    });

    detailEl.querySelector("#db-btn-solve")?.addEventListener("click", async () => {
      const solveBtn = detailEl.querySelector("#db-btn-solve");
      const rawAmt = Number(detailEl.querySelector("#db-calc-amount")?.value);
      if (!Number.isFinite(rawAmt) || rawAmt <= 0) {
        showToast("Amount must be greater than zero.");
        return;
      }
      state.calcAmount = rawAmt;
      const methodId = detailEl.querySelector("#db-calc-method")?.value;
      if (!methodId) {
        showToast("No LCIA method available to calculate.");
        return;
      }
      state.calcMethodId = methodId;
      solveBtn.disabled = true;
      solveBtn.textContent = "Solving matrix...";
      try {
        state.lastSolve = await api.calculateDatabaseProcess({
          db_id: p.db_id,
          process_id: p.process_id,
          amount: rawAmt,
          lcia_method_id: methodId,
        });
        state.activeTab = "lcia";
        renderDetail();
        showToast(`Solved ${state.lastSolve.linked_process_count} linked processes.`);
      } catch (err) {
        showToast(err.message);
        solveBtn.disabled = false;
        solveBtn.textContent = "Solve Product System";
      }
    });

    detailEl.querySelector("#db-btn-import")?.addEventListener("click", async () => {
      const importBtn = detailEl.querySelector("#db-btn-import");
      const rawAmt = Number(detailEl.querySelector("#db-calc-amount")?.value);
      if (!Number.isFinite(rawAmt) || rawAmt <= 0) {
        showToast("Amount must be greater than zero.");
        return;
      }
      state.calcAmount = rawAmt;
      const depth = Number(detailEl.querySelector("#db-import-depth")?.value) || 1;
      state.importDepth = String(depth);
      const fallbackMethod =
        store.diagram?.project?.method ||
        store.library?.methods?.[0]?.id ||
        "gwp100_ar6";
      importBtn.disabled = true;
      importBtn.textContent = "Importing...";
      try {
        const diagram = await api.databaseProcessToDiagram({
          db_id: p.db_id,
          process_id: p.process_id,
          amount: rawAmt,
          upstream_depth: depth,
          method: fallbackMethod,
        });
        onImportDiagram(diagram);
        close();
      } catch (err) {
        showToast(err.message);
        importBtn.disabled = false;
        importBtn.textContent = "+ Import to Canvas";
      }
    });

    detailEl.querySelector("#db-btn-delete-custom")?.addEventListener("click", async () => {
      try {
        await api.deleteCustomDatabaseProcess(p.db_id, p.process_id);
        state.selectedKey = null;
        state.selectedDetail = null;
        showToast(`Deleted "${p.name}".`);
        await refreshMetaAndSearch();
      } catch (err) {
        showToast(err.message);
      }
    });
  }

  async function refreshMetaAndSearch({ filterDbId = null, selectProcess = null } = {}) {
    const meta = await api.getDatabases();
    state.databases = meta.databases || [];
    state.methods = meta.methods || [];

    const prevDb = filterDbId !== null ? filterDbId : dbSelect.value;
    const prevGeo = geoSelect.value;
    const prevCat = catSelect.value;

    dbSelect.innerHTML = `<option value="">All databases</option>`;
    state.databases
      .filter(isSearchableProcessDb)
      .forEach((db) => {
        const opt = document.createElement("option");
        opt.value = db.id;
        opt.textContent = `${db.name} (${db.process_count.toLocaleString()})`;
        dbSelect.appendChild(opt);
      });
    dbSelect.value = state.databases.some((d) => d.id === prevDb) ? prevDb : "";

    geoSelect.innerHTML = `<option value="">All geographies</option>`;
    (meta.geographies || []).forEach((g) => {
      const opt = document.createElement("option");
      opt.value = g;
      opt.textContent = g;
      geoSelect.appendChild(opt);
    });
    if ((meta.geographies || []).includes(prevGeo)) geoSelect.value = prevGeo;

    catSelect.innerHTML = `<option value="">All categories</option>`;
    (meta.categories || []).forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c;
      opt.textContent = c;
      catSelect.appendChild(opt);
    });
    if ((meta.categories || []).includes(prevCat)) catSelect.value = prevCat;

    syncSourcesUi();
    if (selectProcess) {
      state.selectedKey = `${selectProcess.db_id}::${selectProcess.process_id}`;
    }
    await runSearch({ append: false });
    if (selectProcess) {
      await loadDetail(selectProcess.db_id, selectProcess.process_id);
    }
  }

  function renderNewProcessForm() {
    state.selectedKey = null;
    listEl.querySelectorAll(".db-proc-row").forEach((el) => el.classList.remove("is-selected"));
    const rows = [];

    function syncExchangeRows() {
      const container = detailEl.querySelector("#db-new-exchanges-list");
      if (!container) return;
      if (!rows.length) {
        container.innerHTML = `<p style="font-size:0.78rem;color:var(--text-secondary);margin:4px 0;">No exchanges added yet. Use the quick-add presets or "+ Blank Row" below.</p>`;
        return;
      }
      container.innerHTML = rows
        .map(
          (r, idx) => `
          <div class="db-exchange-edit-row" data-row-idx="${idx}">
            <input class="input input-sm" data-ex-field="flow_name" value="${escapeHtml(r.flow_name)}" placeholder="Flow name (e.g., Carbon dioxide, fossil)" />
            <select class="select" data-ex-field="kind" style="height:30px;padding:2px 6px;font-size:0.76rem;">
              <option value="elementary_out" ${r.kind === "elementary_out" ? "selected" : ""}>Emission (elem)</option>
              <option value="elementary_in" ${r.kind === "elementary_in" ? "selected" : ""}>Resource (elem)</option>
              <option value="tech_input" ${r.kind === "tech_input" ? "selected" : ""}>Input (tech)</option>
              <option value="tech_output" ${r.kind === "tech_output" ? "selected" : ""}>Co-product (out)</option>
            </select>
            <input class="input input-sm" data-ex-field="category" value="${escapeHtml(r.category)}" placeholder="Compartment / category" />
            <input class="input input-sm mono" type="number" step="any" min="0.000001" data-ex-field="amount" value="${escapeHtml(r.amount)}" />
            <input class="input input-sm mono" data-ex-field="unit" value="${escapeHtml(r.unit)}" placeholder="kg" />
            <button type="button" class="btn btn-sm btn-ghost" data-ex-remove="${idx}" title="Remove flow">✕</button>
          </div>
        `
        )
        .join("");

      container.querySelectorAll("[data-ex-field]").forEach((el) => {
        const update = () => {
          const idx = Number(el.closest("[data-row-idx]").dataset.rowIdx);
          rows[idx][el.dataset.exField] = el.value;
          if (el.dataset.exField === "kind") {
            if (el.value === "elementary_out" && !rows[idx].category) {
              rows[idx].category = "Elementary flows/emission/air";
            } else if (el.value === "elementary_in" && !rows[idx].category) {
              rows[idx].category = "Elementary flows/resource";
            }
          }
        };
        el.addEventListener("input", update);
        el.addEventListener("change", update);
      });

      container.querySelectorAll("[data-ex-remove]").forEach((btn) => {
        btn.addEventListener("click", () => {
          rows.splice(Number(btn.dataset.exRemove), 1);
          syncExchangeRows();
        });
      });
    }

    detailEl.innerHTML = `
      <div class="db-detail-header">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
          <div>
            <span class="badge">Create Custom Unit Process</span>
            <h3 style="margin:4px 0 2px;font-size:1rem;">Add New Process to Explorer</h3>
          </div>
          <button id="db-new-proc-save" class="btn btn-sm btn-primary" type="button">Save Process</button>
        </div>
      </div>
      <div class="db-detail-scroll">
        <div class="db-form-card">
          <div class="db-form-grid">
            <div style="grid-column:span 2;">
              <label class="db-field-label" for="db-np-name">Process Name *</label>
              <input id="db-np-name" class="input" type="text" placeholder="e.g., Recycled Aluminum Rolling (Custom)" />
            </div>
            <div>
              <label class="db-field-label" for="db-np-amount">Ref. Amount *</label>
              <input id="db-np-amount" class="input mono" type="number" step="any" min="0.0001" value="1" />
            </div>
            <div>
              <label class="db-field-label" for="db-np-unit">Ref. Unit *</label>
              <input id="db-np-unit" class="input mono" type="text" value="kg" placeholder="kg, kWh, MJ, m2..." />
            </div>
            <div>
              <label class="db-field-label" for="db-np-geo">Geography</label>
              <input id="db-np-geo" class="input" type="text" value="GLO" placeholder="GLO, US, RER, IN..." />
            </div>
            <div>
              <label class="db-field-label" for="db-np-cat">Category</label>
              <input id="db-np-cat" class="input" type="text" value="Custom Processes" />
            </div>
            <div style="grid-column:1 / -1;">
              <label class="db-field-label" for="db-np-tech">Technology / Documentation Notes</label>
              <input id="db-np-tech" class="input" type="text" placeholder="Optional process boundary, data source, or notes" />
            </div>
          </div>
        </div>

        <div class="db-form-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
            <span class="panel-title">Inputs &amp; Elementary Exchanges</span>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button type="button" class="btn btn-sm btn-ghost" data-preset-flow="Carbon dioxide, fossil|elementary_out|Elementary flows/emission/air|kg|1">+ CO₂ fossil</button>
              <button type="button" class="btn btn-sm btn-ghost" data-preset-flow="Methane, fossil|elementary_out|Elementary flows/emission/air|kg|0.01">+ CH₄</button>
              <button type="button" class="btn btn-sm btn-ghost" data-preset-flow="Electricity, medium voltage|tech_input|Energy|kWh|0.5">+ Electricity</button>
              <button type="button" class="btn btn-sm" id="db-np-add-row">+ Blank Row</button>
            </div>
          </div>
          <div id="db-new-exchanges-list"></div>
        </div>
      </div>
    `;

    syncExchangeRows();

    detailEl.querySelectorAll("[data-preset-flow]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const [flow_name, kind, category, unit, amount] = btn.dataset.presetFlow.split("|");
        rows.push({ flow_name, kind, category, unit, amount });
        syncExchangeRows();
      });
    });

    detailEl.querySelector("#db-np-add-row")?.addEventListener("click", () => {
      rows.push({
        flow_name: "",
        kind: "tech_input",
        category: "Materials",
        amount: "1",
        unit: "kg",
      });
      syncExchangeRows();
    });

    detailEl.querySelector("#db-new-proc-save")?.addEventListener("click", async () => {
      const saveBtn = detailEl.querySelector("#db-new-proc-save");
      const name = detailEl.querySelector("#db-np-name")?.value.trim();
      const amount = Number(detailEl.querySelector("#db-np-amount")?.value);
      const unit = detailEl.querySelector("#db-np-unit")?.value.trim() || "kg";
      const geography = detailEl.querySelector("#db-np-geo")?.value.trim() || "GLO";
      const category = detailEl.querySelector("#db-np-cat")?.value.trim() || "Custom Processes";
      const technology = detailEl.querySelector("#db-np-tech")?.value.trim() || "";

      if (!name) {
        showToast("Enter a process name.");
        return;
      }
      if (!Number.isFinite(amount) || amount <= 0) {
        showToast("Reference amount must be greater than zero.");
        return;
      }

      const exchanges = [];
      for (const r of rows) {
        const fname = String(r.flow_name || "").trim();
        const amt = Number(r.amount);
        if (!fname) continue;
        if (!Number.isFinite(amt) || amt <= 0) {
          showToast(`Exchange "${fname}" amount must be greater than zero.`);
          return;
        }
        const kind = r.kind || "elementary_out";
        exchanges.push({
          flow_name: fname,
          category: String(r.category || "").trim(),
          unit: String(r.unit || "kg").trim() || "kg",
          amount: amt,
          is_input: kind === "tech_input" || kind === "elementary_in",
          is_elementary: kind === "elementary_out" || kind === "elementary_in",
        });
      }

      saveBtn.disabled = true;
      saveBtn.textContent = "Saving...";
      try {
        const created = await api.createCustomDatabaseProcess({
          name,
          geography,
          category,
          unit,
          amount,
          technology,
          exchanges,
        });
        showToast(`Created custom process "${created.name}".`);
        await refreshMetaAndSearch({
          filterDbId: created.db_id,
          selectProcess: created,
        });
      } catch (err) {
        showToast(err.message);
        saveBtn.disabled = false;
        saveBtn.textContent = "Save Process";
      }
    });
  }

  async function renderDownloadManager() {
    state.selectedKey = null;
    listEl.querySelectorAll(".db-proc-row").forEach((el) => el.classList.remove("is-selected"));
    detailEl.innerHTML = `
      <div class="db-detail-header">
        <div>
          <span class="badge">Database Downloader &amp; Importer</span>
          <h3 style="margin:4px 0 2px;font-size:1rem;">Download or Upload Open LCA Databases (.zip)</h3>
        </div>
      </div>
      <div class="db-detail-scroll">
        <div class="db-form-card">
          <div class="panel-title" style="margin-bottom:6px;">1. Upload Local Database Archive (.zip)</div>
          <p style="font-size:0.78rem;color:var(--text-secondary);margin:0 0 10px;">
            Import any openLCA JSON-LD (1.x or 2.x) or EcoSpold v1 <code>.zip</code> archive directly into EcoLens without replacing existing libraries.
          </p>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
            <input id="db-upload-file" type="file" accept=".zip,application/zip" class="input" style="max-width:360px;padding:4px 8px;" />
            <button id="db-upload-submit" class="btn btn-sm btn-primary" type="button">Upload &amp; Index</button>
          </div>
        </div>

        <div class="db-form-card">
          <div class="panel-title" style="margin-bottom:6px;">2. Download Direct HTTPS JSON-LD / EcoSpold .zip URL</div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
            <input id="db-download-url-input" type="url" class="input" style="flex:1 1 280px;" placeholder="https://.../openlca-json-ld-export.zip" />
            <button id="db-download-url-btn" class="btn btn-sm btn-primary" type="button">Download &amp; Index</button>
          </div>
        </div>

        <div class="db-form-card">
          <div class="panel-title" style="margin-bottom:8px;">3. Public Open-Access LCI Repositories</div>
          <div id="db-catalog-list" style="font-size:0.82rem;color:var(--text-secondary);">Loading public catalog...</div>
        </div>
      </div>
    `;

    const installedIds = new Set((state.databases || []).map((d) => d.id.toLowerCase()));
    const catalogEl = detailEl.querySelector("#db-catalog-list");

    detailEl.querySelector("#db-upload-submit")?.addEventListener("click", async () => {
      const fileInput = detailEl.querySelector("#db-upload-file");
      const btn = detailEl.querySelector("#db-upload-submit");
      const file = fileInput?.files?.[0];
      if (!file) {
        showToast("Select a .zip LCA archive first.");
        return;
      }
      const uploadLimitMb = Number(store.runtimeDefaults?.max_upload_mb) || 95;
      if (file.size > uploadLimitMb * 1024 * 1024) {
        showToast(`File exceeds ${uploadLimitMb} MB in-app upload limit. Copy larger archives directly into data/databases/.`);
        return;
      }
      btn.disabled = true;
      btn.textContent = "Indexing...";
      try {
        const b64 = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result || ""));
          reader.onerror = () => reject(new Error("Failed to read local file."));
          reader.readAsDataURL(file);
        });
        const dbInfo = await api.uploadDatabaseZip({
          filename: file.name,
          content_base64: b64,
        });
        showToast(`Indexed "${dbInfo.name}" (${dbInfo.process_count.toLocaleString()} processes).`);
        await refreshMetaAndSearch({ filterDbId: dbInfo.process_count > 0 ? dbInfo.id : "" });
      } catch (err) {
        showToast(err.message);
        btn.disabled = false;
        btn.textContent = "Upload & Index";
      }
    });

    detailEl.querySelector("#db-download-url-btn")?.addEventListener("click", async () => {
      const urlInput = detailEl.querySelector("#db-download-url-input");
      const btn = detailEl.querySelector("#db-download-url-btn");
      const url = urlInput?.value.trim();
      if (!url) {
        showToast("Paste a public https:// .zip URL first.");
        return;
      }
      btn.disabled = true;
      btn.textContent = "Downloading...";
      try {
        const dbInfo = await api.downloadDatabaseUrl({ url });
        showToast(`Downloaded & indexed "${dbInfo.name}" (${dbInfo.process_count.toLocaleString()} processes).`);
        await refreshMetaAndSearch({ filterDbId: dbInfo.process_count > 0 ? dbInfo.id : "" });
      } catch (err) {
        showToast(err.message);
        btn.disabled = false;
        btn.textContent = "Download & Index";
      }
    });

    try {
      const entries = await api.getDatabaseCatalog();
      catalogEl.innerHTML = entries
        .map((entry) => {
          const isInstalled = installedIds.has(entry.id.toLowerCase());
          const actionHtml = isInstalled
            ? `<span class="badge" style="border-color:var(--ok);color:var(--ok);">Installed</span>`
            : entry.direct_zip
              ? `<button type="button" class="btn btn-sm btn-primary" data-catalog-install="${escapeHtml(entry.url)}" data-catalog-name="${escapeHtml(entry.id)}.zip">Download &amp; Install</button>`
              : `<a href="${escapeHtml(entry.url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm">Open Portal ↗</a>`;
          return `
            <div class="db-catalog-row">
              <div style="min-width:0;flex:1 1 260px;">
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                  <strong style="color:var(--text-primary);">${escapeHtml(entry.name)}</strong>
                  <span class="badge">${escapeHtml(entry.region)}</span>
                  <span style="font-size:0.72rem;color:var(--text-secondary);">${escapeHtml(entry.processes_hint)}</span>
                </div>
                <div style="font-size:0.76rem;color:var(--text-secondary);margin-top:3px;">${escapeHtml(entry.description)}</div>
              </div>
              <div style="flex-shrink:0;">${actionHtml}</div>
            </div>
          `;
        })
        .join("");

      catalogEl.querySelectorAll("[data-catalog-install]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const url = btn.dataset.catalogInstall;
          const filename = btn.dataset.catalogName;
          btn.disabled = true;
          btn.textContent = "Installing...";
          try {
            const dbInfo = await api.downloadDatabaseUrl({ url, filename });
            showToast(`Installed "${dbInfo.name}" (${dbInfo.process_count.toLocaleString()} processes).`);
            await refreshMetaAndSearch({ filterDbId: dbInfo.process_count > 0 ? dbInfo.id : "" });
          } catch (err) {
            showToast(err.message);
            btn.disabled = false;
            btn.textContent = "Download & Install";
          }
        });
      });
    } catch (err) {
      catalogEl.innerHTML = `<span style="color:var(--err);">Failed to load catalog: ${escapeHtml(err.message)}</span>`;
    }
  }

  newProcessBtn?.addEventListener("click", () => renderNewProcessForm());
  downloadDbBtn?.addEventListener("click", () => renderDownloadManager());

  searchBtn?.addEventListener("click", () => runSearch({ append: false }));
  dbSelect?.addEventListener("change", () => {
    syncSourcesUi();
    runSearch({ append: false });
  });
  geoSelect?.addEventListener("change", () => runSearch({ append: false }));
  catSelect?.addEventListener("change", () => runSearch({ append: false }));
  qInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      runSearch({ append: false });
    }
  });

  try {
    await refreshMetaAndSearch();
  } catch (err) {
    summaryEl.innerHTML = `<span style="color:var(--err);">Failed to load databases: ${escapeHtml(err.message)}</span>`;
    listEl.innerHTML = "";
  }
}
