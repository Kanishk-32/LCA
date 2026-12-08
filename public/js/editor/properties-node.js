import { api } from "../api.js?v=20261206";
import { store } from "../state.js?v=20261206";
import { escapeHtml, formatNumber, showToast } from "../utils.js?v=20261206";
import { renderEdgeJumpList } from "./properties-edge.js?v=20261206";

let providerSearchSeq = 0;

export function renderNodeProperties(panel, titleEl, clearBtn, nodeId, handlers = {}, fallbackRenderProject) {
  const node = store.diagram.nodes.find((n) => n.id === nodeId);
  if (!node) {
    if (fallbackRenderProject) fallbackRenderProject(panel, titleEl, clearBtn);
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
          <input id="prop-node-width" class="input mono" type="number" min="120" step="20" value="${escapeHtml(node.width || 420)}" />
        </div>
        <div class="field">
          <label for="prop-node-height">Height (px)</label>
          <input id="prop-node-height" class="input mono" type="number" min="100" step="20" value="${escapeHtml(node.height || 260)}" />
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
      <details data-prop-section="db-provider" ${node.type === "source" || node.sub_diagram?.provider_meta ? "open" : ""} style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
        <summary style="cursor: pointer; font-size: 0.78rem; font-weight: 650;">
          ${node.sub_diagram?.provider_meta ? "Linked Database Provider ✔" : "Link Database Provider (BAFU / openLCA)"}
        </summary>
        <div style="display: grid; gap: 7px; margin-top: 8px;">
          ${
            node.sub_diagram?.provider_meta
              ? `
            <div style="padding: 7px 9px; border-radius: var(--radius-sm); border: 1px solid var(--brand); background: var(--brand-soft); font-size: 0.76rem; display: grid; grid-template-columns: minmax(0, 1fr); gap: 4px; overflow-wrap: anywhere; word-break: break-word;">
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

    <details data-prop-section="node-advanced" style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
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
      <details data-prop-section="node-subdiag" style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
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

    ${renderEdgeJumpList(`Incoming (${incoming.length})`, incoming)}
    ${renderEdgeJumpList(`Outgoing (${outgoing.length})`, outgoing)}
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
  panel.querySelector("#prop-node-width")?.addEventListener("change", (e) => {
    const val = Number(e.target.value);
    if (Number.isFinite(val) && val >= 120) {
      store.mutate((d) => {
        const n = d.nodes.find((x) => x.id === node.id);
        if (n) n.width = val;
      });
    } else {
      e.target.value = String(node.width || 420);
      showToast("Boundary width must be at least 120 px.");
    }
  });
  panel.querySelector("#prop-node-height")?.addEventListener("change", (e) => {
    const val = Number(e.target.value);
    if (Number.isFinite(val) && val >= 100) {
      store.mutate((d) => {
        const n = d.nodes.find((x) => x.id === node.id);
        if (n) n.height = val;
      });
    } else {
      e.target.value = String(node.height || 260);
      showToast("Boundary height must be at least 100 px.");
    }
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

  panel.querySelector("#prop-open-subdiagram")?.addEventListener("click", () => {
    if (handlers.onEnterSubDiagram) handlers.onEnterSubDiagram(node.id);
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
    const seq = ++providerSearchSeq;
    const q = dbQueryInput.value.trim();
    dbResultsEl.innerHTML = `<div style="font-size:0.74rem;color:var(--text-secondary);">Searching indexed databases...</div>`;
    try {
      const hits = await api.searchDatabaseProcesses({ q, limit: 8 });
      if (seq !== providerSearchSeq) return;
      if (!hits.length) {
        dbResultsEl.innerHTML = `<div style="font-size:0.74rem;color:var(--text-muted);">No matching processes found. Try a shorter keyword.</div>`;
        return;
      }
      dbResultsEl.innerHTML = hits
        .map(
          (h) => `
          <div style="padding:6px 8px;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--bg-surface);display:grid;grid-template-columns:minmax(0,1fr);gap:4px;min-width:0;">
            <div style="font-size:0.76rem;font-weight:650;line-height:1.25;overflow-wrap:anywhere;word-break:break-word;">${escapeHtml(h.name)}</div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;font-size:0.7rem;color:var(--text-secondary);min-width:0;">
              <span style="min-width:0;flex:1 1 auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escapeHtml(`${h.db_id} · ${h.geography || "GLO"} · ${h.unit}`)}">${escapeHtml(h.db_id)} · ${escapeHtml(h.geography || "GLO")} · ${escapeHtml(h.unit)}</span>
              <button class="btn btn-sm btn-primary" data-link-db="${escapeHtml(h.db_id)}" data-link-proc="${escapeHtml(h.process_id)}" data-link-name="${escapeHtml(h.name)}" type="button" style="height:24px;padding:0 8px;font-size:0.72rem;flex-shrink:0;">Link</button>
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
      if (seq !== providerSearchSeq) return;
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
