import { api } from "../api.js?v=20261206";
import { store } from "../state.js?v=20261206";
import { escapeHtml, formatNumber, showToast } from "../utils.js?v=20261206";

function renderProjectProperties(panel, titleEl, clearBtn) {
  titleEl.textContent = "Project Settings";
  clearBtn.classList.add("hidden");

  const { project, nodes } = store.diagram;
  const methods = store.library.methods || [];
  const scopes = store.library.scopes || [];
  const gridRegions = store.library.gridRegions || [];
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
      <label for="prop-grid-region">Electricity grid region</label>
      <select id="prop-grid-region" class="select">
        <option value="" ${!project.grid_region ? "selected" : ""}>Default (server / global)</option>
        ${gridRegions
          .map(
            (g) =>
              `<option value="${escapeHtml(g.region)}" ${g.region === project.grid_region ? "selected" : ""}>${escapeHtml(g.region.replace(/_/g, " "))} (${formatNumber(g.co2_per_mwh)} kg/MWh)</option>`
          )
          .join("")}
      </select>
    </div>
    <details style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
      <summary style="cursor: pointer; font-size: 0.8rem; font-weight: 650;">Notes &amp; Project Description</summary>
      <div class="field" style="margin: 8px 0 0;">
        <label for="prop-proj-desc">Notes / scope</label>
        <textarea id="prop-proj-desc" class="textarea" rows="3">${escapeHtml(project.description || "")}</textarea>
      </div>
    </details>
    <details style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
      <summary style="cursor: pointer; font-size: 0.8rem; font-weight: 650;">Model Parameters (${(store.diagram.parameters || []).length})</summary>
      <div style="display: grid; gap: 6px; margin-top: 8px;">
        ${(store.diagram.parameters || [])
          .map(
            (p, pIdx) => `
          <div style="display: grid; grid-template-columns: 1.2fr 0.9fr 0.7fr auto; gap: 4px; align-items: center;">
            <input class="input mono" data-param-field="name" data-param-idx="${pIdx}" value="${escapeHtml(p.name)}" placeholder="name" style="padding: 4px 6px; font-size: 0.76rem;" />
            <input class="input mono" data-param-field="value" data-param-idx="${pIdx}" type="number" step="any" value="${p.value}" style="padding: 4px 6px; font-size: 0.76rem;" />
            <input class="input" data-param-field="unit" data-param-idx="${pIdx}" value="${escapeHtml(p.unit || "")}" placeholder="unit" style="padding: 4px 6px; font-size: 0.76rem;" />
            <button type="button" class="btn btn-sm btn-ghost" data-param-del="${pIdx}" title="Remove parameter">✕</button>
          </div>
        `
          )
          .join("")}
        <button id="prop-add-param" class="btn btn-sm" type="button">+ Add Parameter</button>
      </div>
    </details>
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
  panel.querySelector("#prop-grid-region")?.addEventListener("change", (e) => {
    store.mutate((d) => { d.project.grid_region = e.target.value || null; });
  });
  panel.querySelector("#prop-proj-desc").addEventListener("change", (e) => {
    store.mutate((d) => { d.project.description = e.target.value; });
  });
  panel.querySelector("#prop-add-param")?.addEventListener("click", () => {
    store.mutate((d) => {
      d.parameters = d.parameters || [];
      let n = d.parameters.length + 1;
      while (d.parameters.some((p) => p.name === `param_${n}`)) n += 1;
      d.parameters.push({ name: `param_${n}`, value: 1.0, min_value: 0.5, max_value: 1.5 });
    });
  });
  panel.querySelectorAll("[data-param-field]").forEach((el) => {
    el.addEventListener("change", (e) => {
      const idx = Number(el.dataset.paramIdx);
      const field = el.dataset.paramField;
      store.mutate((d) => {
        const p = d.parameters?.[idx];
        if (!p) return;
        if (field === "name") {
          const clean = e.target.value.trim().replace(/[^A-Za-z0-9_]/g, "_");
          if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(clean)) p.name = clean;
        } else if (field === "value") {
          const v = Number(e.target.value);
          if (Number.isFinite(v)) {
            p.value = v;
            if (p.min_value == null) p.min_value = v * 0.8;
            if (p.max_value == null) p.max_value = v * 1.2;
          }
        } else if (field === "unit") {
          p.unit = e.target.value.trim() || null;
        }
      });
    });
  });
  panel.querySelectorAll("[data-param-del]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.paramDel);
      store.mutate((d) => {
        if (d.parameters) d.parameters.splice(idx, 1);
      });
    });
  });
}

let lastPropHandlers = {};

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
        <label for="prop-node-stage">Lifecycle stage</label>
        <select id="prop-node-stage" class="select">
          <option value="" ${!node.stage ? "selected" : ""}>Auto (from type)</option>
          <option value="cradle" ${node.stage === "cradle" ? "selected" : ""}>Cradle (upstream)</option>
          <option value="gate" ${node.stage === "gate" ? "selected" : ""}>Gate (plant)</option>
          <option value="use" ${node.stage === "use" ? "selected" : ""}>Use phase</option>
          <option value="grave" ${node.stage === "grave" ? "selected" : ""}>Grave (EoL)</option>
        </select>
      </div>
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

    ${
      node.type === "process" || node.sub_diagram?.nodes?.length
        ? `
      <div style="margin: 8px 0; display: flex; gap: 6px;">
        <button id="prop-open-subdiagram" class="btn btn-sm" type="button" style="flex: 1;">
          ⊞ ${node.sub_diagram?.nodes?.length ? `Edit Nested Sub-Process (${node.sub_diagram.nodes.length})` : "Open Sub-Process Canvas →"}
        </button>
      </div>
    `
        : ""
    }

    ${
      ["source", "transport", "process"].includes(node.type)
        ? `
      <details ${node.type === "source" || node.sub_diagram?.provider_meta ? "open" : ""} style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
        <summary style="cursor: pointer; font-size: 0.78rem; font-weight: 650;">
          ${node.sub_diagram?.provider_meta ? "Linked Database Provider ✔" : "Link Database Provider (BAFU / openLCA)"}
        </summary>
        <div style="display: grid; gap: 7px; margin-top: 8px;">
          ${
            node.sub_diagram?.provider_meta
              ? `
            <div style="padding: 7px 9px; border-radius: var(--radius-sm); border: 1px solid var(--brand); background: var(--brand-soft); font-size: 0.76rem; display: grid; gap: 4px;">
              <strong>${escapeHtml(node.sub_diagram.provider_meta.name)}</strong>
              <span style="color: var(--text-secondary);">
                ${escapeHtml(node.sub_diagram.provider_meta.db_id)} · ${escapeHtml(node.sub_diagram.provider_meta.geography || "GLO")} · Ref: 1 ${escapeHtml(node.sub_diagram.provider_meta.unit || "kg")}
              </span>
              <div style="display: flex; gap: 6px; margin-top: 2px;">
                <button id="prop-db-unlink" class="btn btn-sm btn-ghost" type="button">Unlink Provider</button>
              </div>
            </div>
          `
              : ""
          }
          <div style="display: flex; gap: 5px;">
            <input id="prop-db-query" class="input" type="search" value="${escapeHtml(node.name)}" placeholder="Search indexed database processes..." style="font-size: 0.78rem; padding: 5px 8px;" />
            <button id="prop-db-search-btn" class="btn btn-sm btn-primary" type="button">Search</button>
          </div>
          <div id="prop-db-results" style="display: grid; gap: 5px; max-height: 185px; overflow-y: auto;">
            <div style="font-size: 0.73rem; color: var(--text-muted);">Search real unit processes to attach upstream LCI per reference unit.</div>
          </div>
        </div>
      </details>
    `
        : ""
    }

    <details style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
      <summary style="cursor: pointer; font-size: 0.78rem; font-weight: 650;">Advanced Step Options</summary>
      <div style="display: grid; gap: 6px; margin-top: 8px;">
        <div class="field-row">
          <div class="field" style="margin:0;">
            <label for="prop-node-quality">Data quality</label>
            <select id="prop-node-quality" class="select">
              <option value="generic" ${node.data_quality === "generic" ? "selected" : ""}>Generic</option>
              <option value="site_specific" ${node.data_quality === "site_specific" ? "selected" : ""}>Site-specific</option>
            </select>
          </div>
          <div class="field" style="margin:0;">
            <label for="prop-node-ghg-scope">GHG Scope</label>
            <select id="prop-node-ghg-scope" class="select">
              <option value="" ${!node.ghg_scope ? "selected" : ""}>Auto (from flow)</option>
              <option value="scope_1" ${node.ghg_scope === "scope_1" ? "selected" : ""}>Scope 1 (Direct)</option>
              <option value="scope_2" ${node.ghg_scope === "scope_2" ? "selected" : ""}>Scope 2 (Energy)</option>
              <option value="scope_3" ${node.ghg_scope === "scope_3" ? "selected" : ""}>Scope 3 (Chain)</option>
            </select>
          </div>
        </div>
        <div class="field" style="margin:0;">
          <label for="prop-node-alloc">Multi-output allocation</label>
          <select id="prop-node-alloc" class="select">
            <option value="none" ${(node.allocation_method || "none") === "none" ? "selected" : ""}>None (physical unallocated)</option>
            <option value="mass" ${node.allocation_method === "mass" ? "selected" : ""}>Mass partitioning (kg)</option>
            <option value="energy" ${node.allocation_method === "energy" ? "selected" : ""}>Energy partitioning (MJ)</option>
            <option value="economic" ${node.allocation_method === "economic" ? "selected" : ""}>Economic value partitioning</option>
          </select>
        </div>
        <div class="field" style="margin:0;">
          <label for="prop-node-source">Source / reference</label>
          <input id="prop-node-source" class="input" type="text" placeholder="e.g. Meter 2026, BAFU" value="${escapeHtml(node.source || "")}" />
        </div>
        <div class="field" style="margin:0;">
          <label for="prop-node-notes">Notes</label>
          <textarea id="prop-node-notes" class="textarea" rows="2">${escapeHtml(node.notes || "")}</textarea>
        </div>
      </div>
    </details>

    ${
      node.type === "process"
        ? `
      <details style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
        <summary style="cursor: pointer; font-size: 0.78rem; font-weight: 650;">Sub-Process Model (${node.sub_diagram?.nodes?.length || 0} nested steps)</summary>
        <div style="display: grid; gap: 6px; margin-top: 8px;">
          <textarea id="prop-node-subdiag" class="textarea mono" rows="4" placeholder='{"nodes":[...],"edges":[...]}' style="font-size:0.72rem;">${node.sub_diagram ? escapeHtml(JSON.stringify(node.sub_diagram, null, 2)) : ""}</textarea>
          <div style="display:flex;gap:6px;">
            <button id="prop-node-subdiag-save" class="btn btn-sm" type="button" style="flex:1;">Apply Sub-Process JSON</button>
            ${node.sub_diagram ? `<button id="prop-node-subdiag-clear" class="btn btn-sm btn-ghost" type="button">Clear</button>` : ""}
          </div>
        </div>
      </details>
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
  panel.querySelector("#prop-node-alloc")?.addEventListener("change", (e) => {
    store.mutate((d) => {
      const n = d.nodes.find((x) => x.id === node.id);
      if (n) n.allocation_method = e.target.value || "none";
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
  panel.querySelector("#prop-node-subdiag-save")?.addEventListener("click", () => {
    const raw = panel.querySelector("#prop-node-subdiag")?.value.trim();
    if (!raw) return;
    try {
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed.nodes) || !Array.isArray(parsed.edges)) {
        throw new Error("Sub-diagram JSON must have 'nodes' and 'edges' arrays.");
      }
      store.mutate((d) => {
        const n = d.nodes.find((x) => x.id === node.id);
        if (n) n.sub_diagram = parsed;
      });
      showToast(`Applied sub-process (${parsed.nodes.length} nested steps).`);
    } catch (err) {
      showToast(err.message);
    }
  });
  panel.querySelector("#prop-node-subdiag-clear")?.addEventListener("click", () => {
    store.mutate((d) => {
      const n = d.nodes.find((x) => x.id === node.id);
      if (n) n.sub_diagram = null;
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
  panel.querySelector("#prop-open-subdiagram")?.addEventListener("click", () => {
    if (lastPropHandlers.onOpenSubDiagram) lastPropHandlers.onOpenSubDiagram(node.id);
  });

  panel.querySelector("#prop-db-unlink")?.addEventListener("click", () => {
    store.mutate((d) => {
      const n = d.nodes.find((x) => x.id === node.id);
      if (n) {
        n.sub_diagram = null;
        n.source = null;
      }
    });
    showToast("Unlinked database provider.");
  });

  const dbQueryInput = panel.querySelector("#prop-db-query");
  const dbResultsEl = panel.querySelector("#prop-db-results");
  const runInlineProviderSearch = async () => {
    if (!dbQueryInput || !dbResultsEl) return;
    const q = dbQueryInput.value.trim();
    dbResultsEl.innerHTML = `<div style="font-size:0.74rem;color:var(--text-secondary);">Searching indexed databases...</div>`;
    try {
      const hits = await api.searchDatabaseProcesses({ q, limit: 8 });
      if (!hits.length) {
        dbResultsEl.innerHTML = `<div style="font-size:0.74rem;color:var(--text-muted);">No matching processes found. Try a shorter keyword.</div>`;
        return;
      }
      dbResultsEl.innerHTML = hits
        .map(
          (h) => `
          <div style="padding:6px 8px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--bg-surface);display:grid;gap:4px;">
            <div style="font-size:0.76rem;font-weight:650;line-height:1.25;">${escapeHtml(h.name)}</div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;font-size:0.7rem;color:var(--text-secondary);">
              <span>${escapeHtml(h.db_id)} · ${escapeHtml(h.geography || "GLO")} · ${escapeHtml(h.unit)}</span>
              <button class="btn btn-sm btn-primary" data-link-db="${escapeHtml(h.db_id)}" data-link-proc="${escapeHtml(h.process_id)}" data-link-name="${escapeHtml(h.name)}" type="button" style="height:24px;padding:0 8px;font-size:0.72rem;">Link</button>
            </div>
          </div>
        `
        )
        .join("");

      dbResultsEl.querySelectorAll("[data-link-proc]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const dbId = btn.dataset.linkDb;
          const procId = btn.dataset.linkProc;
          const procName = btn.dataset.linkName;
          btn.disabled = true;
          btn.textContent = "Linking...";
          try {
            const sub = await api.buildProviderSubdiagram({
              db_id: dbId,
              process_id: procId,
              amount: 1.0,
              upstream_depth: 1,
            });
            store.mutate((d) => {
              const target = d.nodes.find((x) => x.id === node.id);
              if (!target) return;
              target.sub_diagram = sub;
              target.source = `${dbId}: ${procName}`;
              target.data_quality = "generic";
            });
            showToast(`Linked "${procName}" (${sub.edges?.length || 0} database exchanges).`);
          } catch (err) {
            showToast(err.message || "Failed to link provider.");
            btn.disabled = false;
            btn.textContent = "Link";
          }
        });
      });
    } catch (err) {
      dbResultsEl.innerHTML = `<div style="font-size:0.74rem;color:var(--err);">${escapeHtml(err.message)}</div>`;
    }
  };

  panel.querySelector("#prop-db-search-btn")?.addEventListener("click", runInlineProviderSearch);
  dbQueryInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      runInlineProviderSearch();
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

    <details style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
      <summary style="cursor: pointer; font-size: 0.78rem; font-weight: 650;">Provenance &amp; Notes</summary>
      <div style="display: grid; gap: 8px; margin-top: 8px;">
        <div class="field-row">
          <div class="field" style="margin:0;">
            <label for="prop-edge-datatype">Data type</label>
            <select id="prop-edge-datatype" class="select">
              <option value="" ${!edge.data_type ? "selected" : ""}>Unspecified</option>
              <option value="measured" ${edge.data_type === "measured" ? "selected" : ""}>Measured</option>
              <option value="calculated" ${edge.data_type === "calculated" ? "selected" : ""}>Calculated</option>
              <option value="estimated" ${edge.data_type === "estimated" ? "selected" : ""}>Estimated</option>
              <option value="generic" ${edge.data_type === "generic" ? "selected" : ""}>Generic DB</option>
            </select>
          </div>
          <div class="field" style="margin:0;">
            <label for="prop-edge-license">License</label>
            <input id="prop-edge-license" class="input" type="text" placeholder="e.g. Open starter, BAFU" value="${escapeHtml(edge.license || "")}" />
          </div>
        </div>
        <div class="field" style="margin:0;">
          <label for="prop-edge-notes">Notes</label>
          <textarea id="prop-edge-notes" class="textarea" rows="2">${escapeHtml(edge.notes || "")}</textarea>
        </div>
      </div>
    </details>

    <details style="margin: 8px 0 10px; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
      <summary style="cursor: pointer; font-size: 0.78rem; font-weight: 650;">Formula, Allocation &amp; Uncertainty</summary>
      <div style="display: grid; gap: 8px; margin-top: 8px;">
        <div class="field" style="margin:0;">
          <label for="prop-edge-formula">Amount formula (uses Project Parameters)</label>
          <input id="prop-edge-formula" class="input mono" type="text" placeholder="e.g. 1.25 * param_1" value="${escapeHtml(edge.formula || "")}" />
        </div>
        <div class="field-row">
          <div class="field" style="margin:0;">
            <label for="prop-edge-alloc">Alloc factor (0–1)</label>
            <input id="prop-edge-alloc" class="input mono" type="number" step="0.01" min="0" max="1" value="${edge.allocation_factor ?? ""}" />
          </div>
          <div class="field" style="margin:0;">
            <label for="prop-edge-price">Price / unit (econ)</label>
            <input id="prop-edge-price" class="input mono" type="number" step="any" min="0" value="${edge.economic_value ?? ""}" />
          </div>
        </div>
        <div class="field-row">
          <div class="field" style="margin:0;">
            <label for="prop-edge-dist">Uncertainty</label>
            <select id="prop-edge-dist" class="select">
              <option value="" ${!edge.uncertainty ? "selected" : ""}>Default (10% SD)</option>
              <option value="lognormal" ${edge.uncertainty?.distribution === "lognormal" ? "selected" : ""}>Lognormal</option>
              <option value="normal" ${edge.uncertainty?.distribution === "normal" ? "selected" : ""}>Normal</option>
              <option value="uniform" ${edge.uncertainty?.distribution === "uniform" ? "selected" : ""}>Uniform</option>
              <option value="triangular" ${edge.uncertainty?.distribution === "triangular" ? "selected" : ""}>Triangular</option>
            </select>
          </div>
          <div class="field" style="margin:0;">
            <label for="prop-edge-sd">SD %</label>
            <input id="prop-edge-sd" class="input mono" type="number" step="1" min="0" max="200" value="${edge.uncertainty?.sd_pct ?? 10}" />
          </div>
        </div>
        <div style="border-top:1px dashed var(--border);padding-top:6px;">
          <div style="font-size:0.72rem;color:var(--text-secondary);margin-bottom:4px;">Pedigree DQI (1=best, 5=poor; reads pedigree_matrix.csv)</div>
          <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:4px;margin-bottom:6px;">
            <input id="dqi-rel" class="input mono" type="number" min="1" max="5" value="2" title="Reliability (1-5)" style="padding:3px 4px;font-size:0.74rem;" />
            <input id="dqi-comp" class="input mono" type="number" min="1" max="5" value="2" title="Completeness (1-5)" style="padding:3px 4px;font-size:0.74rem;" />
            <input id="dqi-temp" class="input mono" type="number" min="1" max="5" value="2" title="Temporal (1-5)" style="padding:3px 4px;font-size:0.74rem;" />
            <input id="dqi-geo" class="input mono" type="number" min="1" max="5" value="2" title="Geographical (1-5)" style="padding:3px 4px;font-size:0.74rem;" />
            <input id="dqi-tech" class="input mono" type="number" min="1" max="5" value="2" title="Technological (1-5)" style="padding:3px 4px;font-size:0.74rem;" />
          </div>
          <button id="btn-apply-dqi" class="btn btn-sm" type="button" style="width:100%;">Compute SD% from DQI Pedigree</button>
        </div>
      </div>
    </details>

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
  panel.querySelector("#prop-edge-datatype")?.addEventListener("change", (e) => {
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].data_type = e.target.value || null;
    });
  });
  panel.querySelector("#prop-edge-license")?.addEventListener("change", (e) => {
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].license = e.target.value.trim() || null;
    });
  });
  panel.querySelector("#btn-apply-dqi")?.addEventListener("click", async () => {
    const score = {
      reliability: Number(panel.querySelector("#dqi-rel")?.value) || 2,
      completeness: Number(panel.querySelector("#dqi-comp")?.value) || 2,
      temporal: Number(panel.querySelector("#dqi-temp")?.value) || 2,
      geographical: Number(panel.querySelector("#dqi-geo")?.value) || 2,
      technological: Number(panel.querySelector("#dqi-tech")?.value) || 2,
    };
    try {
      const resp = await api.assessQuality([score]);
      const item = resp.results?.[0];
      if (!item) return;
      store.mutate((d) => {
        if (d.edges[edgeIndex]) d.edges[edgeIndex].uncertainty = item.uncertainty;
      });
      showToast(`Applied Pedigree uncertainty (GSD95=${item.gsd95}, SD=${item.sd_pct}%).`);
    } catch (err) {
      showToast(err.message);
    }
  });

  panel.querySelector("#prop-edge-notes").addEventListener("change", (e) => {
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].notes = e.target.value || null;
    });
  });

  panel.querySelector("#prop-edge-formula")?.addEventListener("change", (e) => {
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].formula = e.target.value.trim() || null;
    });
  });
  panel.querySelector("#prop-edge-alloc")?.addEventListener("change", (e) => {
    const raw = e.target.value.trim();
    const v = raw === "" ? null : Number(raw);
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].allocation_factor = (v !== null && Number.isFinite(v) && v >= 0 && v <= 1) ? v : null;
    });
  });
  panel.querySelector("#prop-edge-price")?.addEventListener("change", (e) => {
    const raw = e.target.value.trim();
    const v = raw === "" ? null : Number(raw);
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].economic_value = (v !== null && Number.isFinite(v) && v >= 0) ? v : null;
    });
  });
  const syncUnc = () => {
    const dist = panel.querySelector("#prop-edge-dist")?.value || "";
    const sd = Number(panel.querySelector("#prop-edge-sd")?.value);
    store.mutate((d) => {
      const target = d.edges[edgeIndex];
      if (!target) return;
      if (!dist) target.uncertainty = null;
      else target.uncertainty = { distribution: dist, sd_pct: Number.isFinite(sd) ? sd : 10 };
    });
  };
  panel.querySelector("#prop-edge-dist")?.addEventListener("change", syncUnc);
  panel.querySelector("#prop-edge-sd")?.addEventListener("change", syncUnc);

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

export function renderPropertiesPanel(handlers = {}) {
  lastPropHandlers = handlers;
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
