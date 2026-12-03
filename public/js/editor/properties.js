import { store } from "../state.js";
import { escapeHtml, formatNumber } from "../utils.js";

function renderProjectProperties(panel, titleEl, clearBtn) {
  titleEl.textContent = "Project Settings";
  clearBtn.classList.add("hidden");

  const { project, nodes } = store.diagram;
  const methods = store.library.methods || [];
  const scopes = store.library.scopes || [];
  const units = store.library.units || [];
  const productTargets = nodes.filter((n) => n.type === "product" || n.type === "process");

  panel.innerHTML = `
    <div class="field">
      <label for="prop-proj-name">Project name</label>
      <input id="prop-proj-name" class="input" type="text" value="${escapeHtml(project.name)}" />
    </div>
    <div class="field">
      <label for="prop-fu-node">Functional unit target node</label>
      <select id="prop-fu-node" class="select">
        ${productTargets
          .map(
            (n) =>
              `<option value="${escapeHtml(n.id)}" ${n.id === project.functional_unit.node ? "selected" : ""}>${escapeHtml(n.name)} (${escapeHtml(n.type)})</option>`
          )
          .join("")}
      </select>
    </div>
    <div class="field-row">
      <div class="field">
        <label for="prop-fu-amount">Amount</label>
        <input id="prop-fu-amount" class="input mono" type="number" min="0.0001" step="any" value="${project.functional_unit.amount}" />
      </div>
      <div class="field">
        <label for="prop-fu-unit">Unit</label>
        <select id="prop-fu-unit" class="select">
          ${units
            .map(
              (u) =>
                `<option value="${escapeHtml(u.symbol)}" ${u.symbol === project.functional_unit.unit ? "selected" : ""}>${escapeHtml(u.symbol)} — ${escapeHtml(u.name)}</option>`
            )
            .join("")}
        </select>
      </div>
    </div>
    <div class="field">
      <label for="prop-method">Impact method</label>
      <select id="prop-method" class="select">
        ${methods
          .map(
            (m) =>
              `<option value="${escapeHtml(m.id)}" ${m.id === project.method ? "selected" : ""}>${escapeHtml(m.name)} (${escapeHtml(m.unit)})</option>`
          )
          .join("")}
      </select>
    </div>
    <div class="field">
      <label for="prop-scope">System boundary scope</label>
      <select id="prop-scope" class="select">
        <option value="">All nodes (unfiltered)</option>
        ${scopes
          .map(
            (s) =>
              `<option value="${escapeHtml(s.id)}" ${s.id === project.scope ? "selected" : ""}>${escapeHtml(s.name)}</option>`
          )
          .join("")}
      </select>
    </div>
    <div class="field">
      <label for="prop-proj-desc">Notes / scope</label>
      <textarea id="prop-proj-desc" class="textarea" rows="3">${escapeHtml(project.description || "")}</textarea>
    </div>
    <p style="font-size: 0.78rem; color: var(--text-muted); line-height: 1.45;">
      Tip: Click any box or flow pill on the canvas to edit its properties, or double-click a flow pill to type an amount directly.
    </p>
  `;

  panel.querySelector("#prop-proj-name").addEventListener("change", (e) => {
    store.mutate((d) => { d.project.name = e.target.value.trim() || "Untitled"; });
  });
  panel.querySelector("#prop-fu-node").addEventListener("change", (e) => {
    store.mutate((d) => { d.project.functional_unit.node = e.target.value; });
  });
  panel.querySelector("#prop-fu-amount").addEventListener("change", (e) => {
    const val = Number(e.target.value);
    if (Number.isFinite(val) && val > 0) {
      store.mutate((d) => { d.project.functional_unit.amount = val; });
    }
  });
  panel.querySelector("#prop-fu-unit").addEventListener("change", (e) => {
    store.mutate((d) => { d.project.functional_unit.unit = e.target.value; });
  });
  panel.querySelector("#prop-method").addEventListener("change", (e) => {
    store.mutate((d) => { d.project.method = e.target.value; });
  });
  panel.querySelector("#prop-scope").addEventListener("change", (e) => {
    store.mutate((d) => { d.project.scope = e.target.value || null; });
  });
  panel.querySelector("#prop-proj-desc").addEventListener("change", (e) => {
    store.mutate((d) => { d.project.description = e.target.value; });
  });
}

function renderNodeProperties(panel, titleEl, clearBtn, nodeId) {
  const node = store.diagram.nodes.find((n) => n.id === nodeId);
  if (!node) {
    renderProjectProperties(panel, titleEl, clearBtn);
    return;
  }

  titleEl.textContent = "Step Properties";
  clearBtn.classList.remove("hidden");

  const nodeTypes = ["source", "process", "transport", "product", "environment", "waste", "boundary"];
  const incoming = store.diagram.edges
    .map((e, idx) => ({ e, idx }))
    .filter(({ e }) => e.to === node.id);
  const outgoing = store.diagram.edges
    .map((e, idx) => ({ e, idx }))
    .filter(({ e }) => e.from === node.id);

  panel.innerHTML = `
    <div class="field">
      <label for="prop-node-name">Name</label>
      <input id="prop-node-name" class="input" type="text" value="${escapeHtml(node.name)}" />
    </div>
    <div class="field-row">
      <div class="field">
        <label for="prop-node-type">Type</label>
        <select id="prop-node-type" class="select">
          ${nodeTypes
            .map((t) => `<option value="${t}" ${t === node.type ? "selected" : ""}>${t}</option>`)
            .join("")}
        </select>
      </div>
      <div class="field">
        <label for="prop-node-quality">Data quality</label>
        <select id="prop-node-quality" class="select">
          <option value="generic" ${node.data_quality === "generic" ? "selected" : ""}>Generic</option>
          <option value="site_specific" ${node.data_quality === "site_specific" ? "selected" : ""}>Site-specific</option>
        </select>
      </div>
    </div>
    <div class="field-row">
      <div class="field">
        <label for="prop-node-stage">Lifecycle stage</label>
        <select id="prop-node-stage" class="select">
          <option value="" ${!node.stage ? "selected" : ""}>Auto (from type)</option>
          <option value="cradle" ${node.stage === "cradle" ? "selected" : ""}>Cradle (upstream)</option>
          <option value="gate" ${node.stage === "gate" ? "selected" : ""}>Gate (plant)</option>
          <option value="use" ${node.stage === "use" ? "selected" : ""}>Use phase</option>
          <option value="grave" ${node.stage === "grave" ? "selected" : ""}>Grave (EoL)</option>
        </select>
      </div>
      <div class="field">
        <label for="prop-node-ghg-scope">GHG Scope</label>
        <select id="prop-node-ghg-scope" class="select">
          <option value="" ${!node.ghg_scope ? "selected" : ""}>Auto (from flow)</option>
          <option value="scope_1" ${node.ghg_scope === "scope_1" ? "selected" : ""}>Scope 1 (Direct)</option>
          <option value="scope_2" ${node.ghg_scope === "scope_2" ? "selected" : ""}>Scope 2 (Energy)</option>
          <option value="scope_3" ${node.ghg_scope === "scope_3" ? "selected" : ""}>Scope 3 (Chain)</option>
        </select>
      </div>
    </div>
    <div class="field">
      <label for="prop-node-source">Source / reference</label>
      <input id="prop-node-source" class="input" type="text" placeholder="e.g. Plant meter 2026" value="${escapeHtml(node.source || "")}" />
    </div>
    <div class="field">
      <label for="prop-node-notes">Notes</label>
      <textarea id="prop-node-notes" class="textarea" rows="2">${escapeHtml(node.notes || "")}</textarea>
    </div>

    ${
      node.type === "boundary"
        ? `
      <div class="field-row">
        <div class="field">
          <label for="prop-node-width">Width (px)</label>
          <input id="prop-node-width" class="input mono" type="number" min="120" step="20" value="${node.width || 420}" />
        </div>
        <div class="field">
          <label for="prop-node-height">Height (px)</label>
          <input id="prop-node-height" class="input mono" type="number" min="100" step="20" value="${node.height || 260}" />
        </div>
      </div>
    `
        : ""
    }

    <div style="display: flex; gap: 8px; margin: 12px 0;">
      ${node.type !== "boundary" ? `<button id="prop-node-connect" class="btn btn-sm" type="button" style="flex: 1;">⇄ Add Outgoing Flow</button>` : ""}
      <button id="prop-node-delete" class="btn btn-sm btn-danger" type="button" style="${node.type === "boundary" ? "flex: 1;" : ""}">Delete</button>
    </div>

    <div class="palette-group">
      <div class="palette-group-title">Incoming (${incoming.length})</div>
      ${
        incoming.length
          ? incoming
              .map(
                ({ e, idx }) => `
            <button class="palette-item" style="width: 100%; cursor: pointer;" data-jump-edge="${idx}" type="button">
              <span class="palette-item-name">${escapeHtml(e.flow)}</span>
              <span class="mono" style="font-size: 0.76rem;">${formatNumber(e.amount)} ${escapeHtml(e.unit)}</span>
            </button>
          `
              )
              .join("")
          : `<div style="font-size: 0.78rem; color: var(--text-muted);">None</div>`
      }
    </div>

    <div class="palette-group">
      <div class="palette-group-title">Outgoing (${outgoing.length})</div>
      ${
        outgoing.length
          ? outgoing
              .map(
                ({ e, idx }) => `
            <button class="palette-item" style="width: 100%; cursor: pointer;" data-jump-edge="${idx}" type="button">
              <span class="palette-item-name">${escapeHtml(e.flow)}</span>
              <span class="mono" style="font-size: 0.76rem;">${formatNumber(e.amount)} ${escapeHtml(e.unit)}</span>
            </button>
          `
              )
              .join("")
          : `<div style="font-size: 0.78rem; color: var(--text-muted);">None</div>`
      }
    </div>
  `;

  panel.querySelector("#prop-node-name").addEventListener("change", (e) => {
    store.mutate((d) => {
      const n = d.nodes.find((x) => x.id === node.id);
      if (n) n.name = e.target.value.trim() || n.id;
    });
  });
  panel.querySelector("#prop-node-type").addEventListener("change", (e) => {
    store.mutate((d) => {
      const n = d.nodes.find((x) => x.id === node.id);
      if (n) n.type = e.target.value;
    });
  });
  panel.querySelector("#prop-node-quality").addEventListener("change", (e) => {
    store.mutate((d) => {
      const n = d.nodes.find((x) => x.id === node.id);
      if (n) n.data_quality = e.target.value;
    });
  });
  panel.querySelector("#prop-node-stage").addEventListener("change", (e) => {
    store.mutate((d) => {
      const n = d.nodes.find((x) => x.id === node.id);
      if (n) n.stage = e.target.value || null;
    });
  });
  panel.querySelector("#prop-node-ghg-scope")?.addEventListener("change", (e) => {
    store.mutate((d) => {
      const n = d.nodes.find((x) => x.id === node.id);
      if (n) n.ghg_scope = e.target.value || null;
    });
  });
  panel.querySelector("#prop-node-source").addEventListener("change", (e) => {
    store.mutate((d) => {
      const n = d.nodes.find((x) => x.id === node.id);
      if (n) n.source = e.target.value || null;
    });
  });
  panel.querySelector("#prop-node-notes").addEventListener("change", (e) => {
    store.mutate((d) => {
      const n = d.nodes.find((x) => x.id === node.id);
      if (n) n.notes = e.target.value || null;
    });
  });
  panel.querySelector("#prop-node-width")?.addEventListener("change", (e) => {
    const val = Number(e.target.value);
    if (Number.isFinite(val) && val >= 120) {
      store.mutate((d) => {
        const n = d.nodes.find((x) => x.id === node.id);
        if (n) n.width = val;
      });
    }
  });
  panel.querySelector("#prop-node-height")?.addEventListener("change", (e) => {
    const val = Number(e.target.value);
    if (Number.isFinite(val) && val >= 100) {
      store.mutate((d) => {
        const n = d.nodes.find((x) => x.id === node.id);
        if (n) n.height = val;
      });
    }
  });
  panel.querySelector("#prop-node-connect")?.addEventListener("click", () => {
    store.setConnectMode(true, node.id);
  });
  panel.querySelector("#prop-node-delete").addEventListener("click", () => {
    store.deleteNode(node.id);
  });
  panel.querySelectorAll("[data-jump-edge]").forEach((btn) => {
    btn.addEventListener("click", () => store.select("edge", Number(btn.dataset.jumpEdge)));
  });
}

function renderEdgeProperties(panel, titleEl, clearBtn, edgeIndex) {
  const edge = store.diagram.edges[edgeIndex];
  if (!edge) {
    renderProjectProperties(panel, titleEl, clearBtn);
    return;
  }

  titleEl.textContent = "Flow Properties";
  clearBtn.classList.remove("hidden");

  const flows = store.library.flows || [];
  const units = store.library.units || [];
  const hasKnownFlow = flows.some((f) => f.id === edge.flow);

  panel.innerHTML = `
    <div style="font-size: 0.78rem; color: var(--text-muted); margin-bottom: 10px;">
      <strong>${escapeHtml(edge.from)}</strong> → <strong>${escapeHtml(edge.to)}</strong>
    </div>

    <div class="field">
      <label for="prop-edge-flow-select">Library flow</label>
      <select id="prop-edge-flow-select" class="select">
        ${flows
          .map(
            (f) =>
              `<option value="${escapeHtml(f.id)}" ${f.id === edge.flow ? "selected" : ""}>${escapeHtml(f.name)} (${escapeHtml(f.kind)})</option>`
          )
          .join("")}
        <option value="__custom__" ${!hasKnownFlow ? "selected" : ""}>Custom flow ID…</option>
      </select>
    </div>

    <div class="field">
      <label for="prop-edge-flow-id">Flow ID</label>
      <input id="prop-edge-flow-id" class="input mono" type="text" value="${escapeHtml(edge.flow)}" />
    </div>

    <div class="field">
      <label for="prop-edge-kind">Kind</label>
      <select id="prop-edge-kind" class="select">
        <option value="material" ${edge.kind === "material" ? "selected" : ""}>Material</option>
        <option value="energy" ${edge.kind === "energy" ? "selected" : ""}>Energy</option>
        <option value="emission" ${edge.kind === "emission" ? "selected" : ""}>Emission</option>
      </select>
    </div>

    <div class="field-row">
      <div class="field">
        <label for="prop-edge-amount">Amount</label>
        <input id="prop-edge-amount" class="input mono" type="number" step="any" min="0" value="${edge.amount}" />
      </div>
      <div class="field">
        <label for="prop-edge-unit">Unit</label>
        <select id="prop-edge-unit" class="select">
          ${units
            .map(
              (u) =>
                `<option value="${escapeHtml(u.symbol)}" ${u.symbol === edge.unit ? "selected" : ""}>${escapeHtml(u.symbol)}</option>`
            )
            .join("")}
          ${
            !units.some((u) => u.symbol === edge.unit)
              ? `<option value="${escapeHtml(edge.unit)}" selected>${escapeHtml(edge.unit)}</option>`
              : ""
          }
        </select>
      </div>
    </div>

    <div class="field">
      <label for="prop-edge-source">Data source</label>
      <input id="prop-edge-source" class="input" type="text" placeholder="e.g. Utility bill, IPCC AR6" value="${escapeHtml(edge.source || "")}" />
    </div>

    <div class="field">
      <label for="prop-edge-notes">Notes</label>
      <textarea id="prop-edge-notes" class="textarea" rows="2">${escapeHtml(edge.notes || "")}</textarea>
    </div>

    <button id="prop-edge-delete" class="btn btn-sm btn-danger" type="button" style="width: 100%; margin-top: 6px;">
      Delete Flow
    </button>
  `;

  const flowMap = new Map(flows.map((f) => [f.id, f]));
  panel.querySelector("#prop-edge-flow-select").addEventListener("change", (e) => {
    const val = e.target.value;
    if (val === "__custom__") return;
    const def = flowMap.get(val);
    store.mutate((d) => {
      const target = d.edges[edgeIndex];
      if (!target) return;
      target.flow = val;
      if (def) {
        target.kind = def.kind;
        target.unit = def.default_unit;
      }
    });
  });

  panel.querySelector("#prop-edge-flow-id").addEventListener("change", (e) => {
    const cleaned = e.target.value.trim();
    if (!cleaned) return;
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].flow = cleaned;
    });
  });

  panel.querySelector("#prop-edge-kind").addEventListener("change", (e) => {
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].kind = e.target.value;
    });
  });

  panel.querySelector("#prop-edge-amount").addEventListener("change", (e) => {
    const val = Number(e.target.value);
    if (Number.isFinite(val) && val >= 0) {
      store.mutate((d) => {
        if (d.edges[edgeIndex]) d.edges[edgeIndex].amount = val;
      });
    }
  });

  panel.querySelector("#prop-edge-unit").addEventListener("change", (e) => {
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].unit = e.target.value;
    });
  });

  panel.querySelector("#prop-edge-source").addEventListener("change", (e) => {
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].source = e.target.value || null;
    });
  });

  panel.querySelector("#prop-edge-notes").addEventListener("change", (e) => {
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].notes = e.target.value || null;
    });
  });

  panel.querySelector("#prop-edge-delete").addEventListener("click", () => {
    store.deleteEdge(edgeIndex);
  });
}

function renderEdgeGroupProperties(panel, titleEl, clearBtn, groupKey) {
  const [fromId, toId] = String(groupKey).split("->");
  const matches = store.diagram.edges
    .map((e, idx) => ({ e, idx }))
    .filter(({ e }) => e.from === fromId && e.to === toId);

  if (!matches.length) {
    renderProjectProperties(panel, titleEl, clearBtn);
    return;
  }

  const allEmissions = matches.every(({ e }) => e.kind === "emission");
  titleEl.textContent = `${allEmissions ? "Emissions" : "Flows"} (${matches.length})`;
  clearBtn.classList.remove("hidden");

  panel.innerHTML = `
    <div style="font-size: 0.78rem; color: var(--text-muted); margin-bottom: 10px;">
      <strong>${escapeHtml(fromId)}</strong> → <strong>${escapeHtml(toId)}</strong>
    </div>
    <div style="display: grid; gap: 6px;">
      ${matches
        .map(
          ({ e, idx }) => `
        <button class="palette-item" style="width: 100%; cursor: pointer;" data-jump-edge="${idx}" type="button">
          <span class="palette-item-name">${escapeHtml(e.flow)}</span>
          <span class="mono" style="font-size: 0.76rem;">${formatNumber(e.amount)} ${escapeHtml(e.unit)}</span>
        </button>
      `
        )
        .join("")}
    </div>
  `;

  panel.querySelectorAll("[data-jump-edge]").forEach((btn) => {
    btn.addEventListener("click", () => store.select("edge", Number(btn.dataset.jumpEdge)));
  });
}

export function renderPropertiesPanel() {
  const panel = document.getElementById("properties-panel");
  const titleEl = document.getElementById("properties-title");
  const clearBtn = document.getElementById("btn-clear-selection");
  if (!panel || !titleEl || !clearBtn || !store.diagram) return;

  if (store.selection.type === "node") {
    renderNodeProperties(panel, titleEl, clearBtn, store.selection.id);
  } else if (store.selection.type === "edge") {
    renderEdgeProperties(panel, titleEl, clearBtn, store.selection.id);
  } else if (store.selection.type === "edge_group") {
    renderEdgeGroupProperties(panel, titleEl, clearBtn, store.selection.id);
  } else {
    renderProjectProperties(panel, titleEl, clearBtn);
  }
}
