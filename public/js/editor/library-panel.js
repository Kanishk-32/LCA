import { store } from "../state.js?v=20261206";
import { escapeHtml, showToast } from "../utils.js?v=20261206";

const TYPE_COLORS = {
  source: "var(--material)",
  process: "var(--process)",
  transport: "var(--energy)",
  product: "var(--product)",
  environment: "var(--emission)",
  waste: "#9333ea",
  boundary: "var(--text-muted)",
};

const KIND_COLORS = {
  material: "var(--material)",
  energy: "var(--energy)",
  emission: "var(--emission)",
};

const DATA_STATUS_LABELS = {
  published: "Published source (verbatim)",
  derived: "Derived from literature",
  synthetic: "Synthetic demo",
  structural: "Structural scaffold",
};

function dataStatusLabel(entry, fallback = "") {
  return DATA_STATUS_LABELS[String(entry?.data_status || "").toLowerCase()] || fallback;
}

const STEP_GROUPS = [
  { id: "all", label: "All", match: () => true },
  { id: "inputs", label: "Inputs", match: (item) => item.node_type === "source" },
  { id: "transport", label: "Transport", match: (item) => item.node_type === "transport" },
  {
    id: "process",
    label: "Process",
    match: (item) => item.node_type === "process" && item.default_stage !== "use" && item.default_stage !== "grave",
  },
  {
    id: "lifecycle",
    label: "Use / EoL",
    match: (item) => item.default_stage === "use" || item.default_stage === "grave",
  },
  {
    id: "outputs",
    label: "Outputs",
    match: (item) => ["product", "environment", "waste", "boundary"].includes(item.node_type),
  },
];

const FLOW_KINDS = [
  { id: "all", label: "All" },
  { id: "material", label: "Material" },
  { id: "energy", label: "Energy" },
  { id: "emission", label: "Emission" },
];

let activeTab = "steps";
let stepFilter = "all";
let flowFilter = "all";
const collapsedCategories = new Set();
let lastHandlers = null;

export function getLibraryTab() {
  if (window.__ECOLENS_SIDEBARS_CTRL__) {
    return window.__ECOLENS_SIDEBARS_CTRL__.getLibraryTab();
  }
  return activeTab;
}

export function setLibraryTab(tab) {
  if (!["steps", "flows", "structures"].includes(tab)) return;
  activeTab = tab;
  if (window.__ECOLENS_SIDEBARS_CTRL__) {
    window.__ECOLENS_SIDEBARS_CTRL__.setLibraryTab(tab);
    return;
  }
  if (lastHandlers) renderLibraryPanel(lastHandlers);
}

function renderStepsView(query) {
  const stepChipsHtml = `
    <div class="library-chips" role="tablist" aria-label="Filter step types">
      ${STEP_GROUPS.map(
        (g) => `
        <button
          class="library-chip ${stepFilter === g.id ? "is-active" : ""}"
          data-step-filter="${g.id}"
          type="button"
        >${escapeHtml(g.label)}</button>
      `
      ).join("")}
    </div>
  `;

  const chipObj = STEP_GROUPS.find((g) => g.id === stepFilter) || STEP_GROUPS[0];
  const processes = (store.library.processes || []).filter((item) => {
    if (!chipObj.match(item)) return false;
    if (!query) return true;
    return (
      item.name.toLowerCase().includes(query) ||
      item.category.toLowerCase().includes(query) ||
      item.node_type.toLowerCase().includes(query) ||
      (item.description || "").toLowerCase().includes(query)
    );
  });

  const grouped = new Map();
  for (const item of processes) {
    if (!grouped.has(item.category)) grouped.set(item.category, []);
    grouped.get(item.category).push(item);
  }

  const sections = [];
  for (const [category, items] of grouped.entries()) {
    const isCollapsed = !query && collapsedCategories.has(category);
    sections.push(`
      <div class="palette-group">
        <button
          class="palette-group-title is-collapsible"
          data-toggle-cat="${escapeHtml(category)}"
          type="button"
          aria-expanded="${!isCollapsed}"
        >
          <span>${escapeHtml(category)}</span>
          <span class="palette-cat-meta">${items.length} ${isCollapsed ? "▸" : "▾"}</span>
        </button>
        ${
          isCollapsed
            ? ""
            : items
                .map(
                  (item) => `
          <div
            class="palette-item"
            draggable="true"
            data-process-id="${escapeHtml(item.id)}"
            title="${escapeHtml(item.description || item.name)}"
          >
            <div class="palette-item-meta">
              <span class="type-dot" style="background: ${TYPE_COLORS[item.node_type] || "var(--process)"};"></span>
              <span class="palette-item-name">${escapeHtml(item.name)}</span>
            </div>
            <div class="palette-item-actions">
              <span class="palette-unit-tag mono">${escapeHtml(item.default_unit || "")}</span>
              <button class="btn btn-sm btn-ghost" data-quick-add="${escapeHtml(item.id)}" type="button" title="Add step to canvas">+</button>
            </div>
          </div>
        `
                )
                .join("")
        }
      </div>
    `);
  }

  return `
    ${stepChipsHtml}
    <div class="library-hint">Drag or click any block to add it to your diagram.</div>
    ${sections.join("") || `<p class="library-empty">No building blocks match "${escapeHtml(query)}".</p>`}
  `;
}

function renderFlowsView(query) {
  const edgeSelected = store.selection?.type === "edge" ? store.diagram?.edges?.[store.selection.id] : null;
  const nodeSelected =
    store.selection?.type === "node"
      ? store.diagram?.nodes?.find((n) => n.id === store.selection.id)
      : null;

  const hintHtml = edgeSelected
    ? `<div class="library-hint is-highlighted">Click any flow to apply to <strong>${escapeHtml(edgeSelected.from)} → ${escapeHtml(edgeSelected.to)}</strong>.</div>`
    : nodeSelected && !["environment", "waste", "boundary"].includes(nodeSelected.type)
      ? `<div class="library-hint">Select an arrow to swap flow, or click <strong>+</strong> to feed into <strong>${escapeHtml(nodeSelected.name)}</strong>.</div>`
      : `<div class="library-hint">Click an arrow on canvas to swap its flow, or click <strong>+</strong> to add a connected source.</div>`;

  const chipsHtml = `
    <div class="library-chips" role="tablist" aria-label="Filter flow kinds">
      ${FLOW_KINDS.map(
        (k) => `
        <button
          class="library-chip ${flowFilter === k.id ? "is-active" : ""}"
          data-flow-filter="${k.id}"
          type="button"
        >${escapeHtml(k.label)}</button>
      `
      ).join("")}
    </div>
  `;

  const flows = (store.library.flows || []).filter((flow) => {
    if (flowFilter !== "all" && flow.kind !== flowFilter) return false;
    if (!query) return true;
    return (
      flow.name.toLowerCase().includes(query) ||
      flow.id.toLowerCase().includes(query) ||
      flow.kind.toLowerCase().includes(query) ||
      (flow.description || "").toLowerCase().includes(query)
    );
  });

  const itemsHtml = flows
    .slice(0, 80)
    .map(
      (flow) => `
      <div
        class="palette-item is-clickable"
        data-flow-pick="${escapeHtml(flow.id)}"
        title="${escapeHtml(flow.description || flow.name)}"
      >
        <div class="palette-item-meta">
          <span class="type-dot" style="background: ${KIND_COLORS[flow.kind] || "var(--material)"};"></span>
          <span class="palette-item-name">${escapeHtml(flow.name)}</span>
        </div>
        <div class="palette-item-actions">
          <span class="palette-unit-tag mono">${escapeHtml(flow.default_unit || "")}</span>
          ${
            edgeSelected
              ? `<span class="palette-action-tag">Apply</span>`
              : `<button class="btn btn-sm btn-ghost" data-flow-add="${escapeHtml(flow.id)}" type="button" title="Add flow source to canvas">+</button>`
          }
        </div>
      </div>
    `
    )
    .join("");

  return `
    ${chipsHtml}
    ${hintHtml}
    <div class="palette-group">
      <div class="palette-group-title">${flows.length > 80 ? `Showing 80 of ${flows.length} flows (refine search)` : `${flows.length} flow${flows.length === 1 ? "" : "s"}`}</div>
      ${itemsHtml || `<p class="library-empty">No flows match "${escapeHtml(query)}".</p>`}
    </div>
  `;
}

function renderStructuresView(query) {
  const blueprints = (store.library.blueprints || []).filter(
    (bp) =>
      !query ||
      bp.name.toLowerCase().includes(query) ||
      (bp.description || "").toLowerCase().includes(query)
  );
  const templates = (store.library.templates || []).filter(
    (tmpl) =>
      !query ||
      tmpl.name.toLowerCase().includes(query) ||
      (tmpl.description || "").toLowerCase().includes(query)
  );

  const blankItem =
    !query || "blank empty custom project start".includes(query)
      ? `
      <button class="palette-item is-structure" data-load-blank="true" type="button">
        <div class="palette-item-meta">
          <span class="type-dot" style="background: var(--text-muted);"></span>
          <div style="min-width:0;">
            <div class="palette-item-name">Blank Custom Project</div>
            <div class="palette-item-sub">Minimal Process → Product canvas</div>
          </div>
        </div>
        <span class="palette-action-tag">Start</span>
      </button>
    `
      : "";

  const bpHtml = blueprints
    .map(
      (bp) => `
      <button
        class="palette-item is-structure"
        data-load-blueprint="${escapeHtml(bp.id)}"
        type="button"
        title="${escapeHtml(bp.description || bp.name)}"
      >
        <div class="palette-item-meta">
          <span class="type-dot" style="background: var(--brand);"></span>
          <div style="min-width:0;">
            <div class="palette-item-name">${escapeHtml(bp.name.replace(/\s+Structure$/i, ""))}</div>
            <div class="palette-item-sub">${escapeHtml(bp.diagram.nodes.length)} steps · ${escapeHtml(bp.diagram.project.functional_unit.unit)} FU · ${escapeHtml(dataStatusLabel(bp, "Structure"))}</div>
          </div>
        </div>
        <span class="palette-action-tag">Use</span>
      </button>
    `
    )
    .join("");

  const tmplHtml = templates
    .map(
      (tmpl) => `
      <button
        class="palette-item is-structure"
        data-load-template="${escapeHtml(tmpl.id)}"
        type="button"
        title="${escapeHtml(tmpl.description || tmpl.name)}"
      >
        <div class="palette-item-meta">
          <span class="type-dot" style="background: var(--glow-amber);"></span>
          <div style="min-width:0;">
            <div class="palette-item-name">${escapeHtml(tmpl.name)}</div>
            <div class="palette-item-sub">${escapeHtml(tmpl.diagram.nodes.length)} steps · ${escapeHtml(dataStatusLabel(tmpl, "Worked example"))}</div>
          </div>
        </div>
        <span class="palette-action-tag">Load</span>
      </button>
    `
    )
    .join("");

  return `
    <div class="library-hint">Switch structure anytime — press <strong>Undo</strong> (Ctrl/Cmd+Z) to revert.</div>
    <div class="palette-group">
      <div class="palette-group-title">Universal Starting Structures</div>
      ${blankItem}${bpHtml || (!blankItem ? `<p class="library-empty">No matching structures.</p>` : "")}
    </div>
    <div class="palette-group">
      <div class="palette-group-title">Worked Example Studies</div>
      ${tmplHtml || `<p class="library-empty">No matching examples.</p>`}
    </div>
  `;
}

export function renderLibraryPanel(handlers = {}) {
  lastHandlers = handlers || {};

  const prev = window.__ECOLENS_WORKSPACE_BRIDGE__ || {};
  window.__ECOLENS_WORKSPACE_BRIDGE__ = {
    mutate: (fn) => store.mutate(fn),
    select: (type, id) => store.select(type, id),
    setConnectMode: (enabled, fromId) => store.setConnectMode(enabled, fromId),
    deleteNode: (id) => store.deleteNode(id),
    deleteEdge: (idx) => store.deleteEdge(idx),
    notifyToast: (msg) => showToast(msg),
    libraryHandlers: lastHandlers,
    propertiesHandlers: prev.propertiesHandlers || {},
  };
  const snap = {
    diagram: store.diagram,
    selection: store.selection,
    library: store.library,
    apiOnline: store.apiOnline,
    runtimeDefaults: store.runtimeDefaults,
  };
  if (window.__ECOLENS_SIDEBARS_CTRL__) {
    window.__ECOLENS_SIDEBARS_CTRL__.sync(snap);
    return;
  }
  const container = document.getElementById("library-panel");
  if (container?.dataset.reactMounted === "1") {
    window.__ECOLENS_PENDING_SIDEBARS__ = snap;
    return;
  }
  const searchInput = document.getElementById("library-search");
  if (!container) return;

  const prevScroll = container.scrollTop;
  const query = (searchInput?.value || "").trim().toLowerCase();

  const stepCount = (store.library.processes || []).length;
  const flowCount = (store.library.flows || []).length;
  const structCount =
    (store.library.blueprints || []).length + (store.library.templates || []).length + 1;

  const tabsHtml = `
    <div class="library-tabs" role="tablist" aria-label="Library sections">
      <button class="library-tab ${activeTab === "steps" ? "is-active" : ""}" data-lib-tab="steps" type="button" role="tab" aria-selected="${activeTab === "steps"}">Steps (${stepCount})</button>
      <button class="library-tab ${activeTab === "flows" ? "is-active" : ""}" data-lib-tab="flows" type="button" role="tab" aria-selected="${activeTab === "flows"}">Flows (${flowCount})</button>
      <button class="library-tab ${activeTab === "structures" ? "is-active" : ""}" data-lib-tab="structures" type="button" role="tab" aria-selected="${activeTab === "structures"}">Layouts (${structCount})</button>
    </div>
  `;

  const offlineBannerHtml =
    store.apiOnline === false
      ? `
      <div class="library-offline-banner">
        <div>
          <strong>API Server Offline</strong>
          <div style="font-size:0.72rem;color:var(--text-secondary);margin-top:2px;">
            Start <span class="mono">.venv/bin/python api/index.py</span> for full flows, databases &amp; calculations.
          </div>
        </div>
        <button class="btn btn-sm btn-primary" data-retry-api="true" type="button">Retry Connection</button>
      </div>
    `
      : "";

  const dbFooterHtml = `
    <div style="margin-top: 14px; padding-top: 10px; border-top: 1px solid var(--border);">
      <button class="library-db-cta" data-open-databases="true" type="button">
        <span>EcoSpold &amp; openLCA Explorer</span>
        <span style="font-size: 0.72rem; color: var(--brand);">Browse →</span>
      </button>
    </div>
  `;

  let bodyHtml = "";
  if (activeTab === "flows") bodyHtml = renderFlowsView(query);
  else if (activeTab === "structures") bodyHtml = renderStructuresView(query);
  else bodyHtml = renderStepsView(query);

  container.innerHTML = `${tabsHtml}${offlineBannerHtml}${bodyHtml}${dbFooterHtml}`;
  container.scrollTop = prevScroll;

  container.querySelectorAll("[data-lib-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeTab = btn.dataset.libTab;
      renderLibraryPanel(handlers);
    });
  });

  container.querySelectorAll("[data-toggle-cat]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cat = btn.dataset.toggleCat;
      if (collapsedCategories.has(cat)) collapsedCategories.delete(cat);
      else collapsedCategories.add(cat);
      renderLibraryPanel(handlers);
    });
  });

  container.querySelectorAll("[data-step-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      stepFilter = btn.dataset.stepFilter;
      renderLibraryPanel(handlers);
    });
  });

  container.querySelectorAll("[data-flow-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      flowFilter = btn.dataset.flowFilter;
      renderLibraryPanel(handlers);
    });
  });

  const byProcessId = new Map((store.library.processes || []).map((p) => [p.id, p]));
  container.querySelectorAll("[data-process-id]").forEach((el) => {
    const item = byProcessId.get(el.dataset.processId);
    if (!item) return;
    el.addEventListener("dragstart", (event) => {
      event.dataTransfer.setData("application/json", JSON.stringify(item));
    });
    el.addEventListener("click", (event) => {
      if (event.target.closest("[data-quick-add]")) return;
      if (handlers.onAddCenterNode) handlers.onAddCenterNode(item);
    });
  });

  container.querySelectorAll("[data-quick-add]").forEach((btn) => {
    btn.addEventListener("click", (event) => {
      event.stopPropagation();
      const item = byProcessId.get(btn.dataset.quickAdd);
      if (item && handlers.onAddCenterNode) handlers.onAddCenterNode(item);
    });
  });

  const byFlowId = new Map((store.library.flows || []).map((f) => [f.id, f]));
  container.querySelectorAll("[data-flow-pick]").forEach((el) => {
    const flow = byFlowId.get(el.dataset.flowPick);
    if (!flow) return;
    el.addEventListener("click", (event) => {
      if (event.target.closest("[data-flow-add]")) return;
      if (handlers.onApplyOrAddFlow) handlers.onApplyOrAddFlow(flow, { applyOnly: true });
    });
  });

  container.querySelectorAll("[data-flow-add]").forEach((btn) => {
    btn.addEventListener("click", (event) => {
      event.stopPropagation();
      const flow = byFlowId.get(btn.dataset.flowAdd);
      if (flow && handlers.onApplyOrAddFlow) handlers.onApplyOrAddFlow(flow, { forceAdd: true });
    });
  });

  container.querySelector("[data-load-blank]")?.addEventListener("click", () => {
    if (handlers.onSelectBlank) handlers.onSelectBlank();
  });

  container.querySelectorAll("[data-load-blueprint]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (handlers.onSelectBlueprint) handlers.onSelectBlueprint(btn.dataset.loadBlueprint);
    });
  });

  container.querySelectorAll("[data-load-template]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (handlers.onSelectTemplate) handlers.onSelectTemplate(btn.dataset.loadTemplate);
    });
  });

  container.querySelector("[data-open-databases]")?.addEventListener("click", () => {
    if (handlers.onOpenDatabases) handlers.onOpenDatabases();
  });

  container.querySelector("[data-retry-api]")?.addEventListener("click", () => {
    if (handlers.onRetryApi) handlers.onRetryApi();
  });
}
