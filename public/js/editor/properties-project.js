import { store } from "../state.js?v=20261206";
import { escapeHtml, formatNumber, showToast } from "../utils.js?v=20261206";

export function renderProjectProperties(panel, titleEl, clearBtn) {
  titleEl.textContent = "Project Settings";
  clearBtn.classList.add("hidden");

  const { project, nodes } = store.diagram;
  const methods = store.library.methods || [];
  const scopes = store.library.scopes || [];
  const gridRegions = store.library.gridRegions || [];
  const units = store.library.units || [];
  const fuNodeId = project.functional_unit?.node || "";
  const productTargets = nodes.filter(
    (n) => ["product", "process", "source", "transport"].includes(n.type) || n.id === fuNodeId
  );
  const normMap = project.normalization_factors || {};
  const weightMap = project.weighting_factors || {};
  const groupMap = project.grouping_labels || {};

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
              `<option value="${escapeHtml(n.id)}" ${n.id === fuNodeId ? "selected" : ""}>${escapeHtml(n.name)} (${escapeHtml(n.type)})</option>`
          )
          .join("")}
      </select>
    </div>
    <div class="field-row">
      <div class="field">
        <label for="prop-fu-amount">Amount</label>
        <input id="prop-fu-amount" class="input mono" type="number" min="0.0001" step="any" value="${escapeHtml(project.functional_unit.amount)}" />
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
        ${!project.method ? `<option value="" selected>Select impact method…</option>` : ""}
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
    <details data-prop-section="notes" style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
      <summary style="cursor: pointer; font-size: 0.8rem; font-weight: 650;">Notes &amp; Project Description</summary>
      <div class="field" style="margin: 8px 0 0;">
        <label for="prop-proj-desc">Notes / scope</label>
        <textarea id="prop-proj-desc" class="textarea" rows="3">${escapeHtml(project.description || "")}</textarea>
      </div>
    </details>
    <details data-prop-section="iso" style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
      <summary style="cursor: pointer; font-size: 0.8rem; font-weight: 650;">ISO 14040 Goal, Scope &amp; Interpretation</summary>
      <div style="display: grid; gap: 7px; margin-top: 8px;">
        <div class="field" style="margin:0;">
          <label for="prop-iso-app">Intended application</label>
          <input id="prop-iso-app" class="input" type="text" value="${escapeHtml(project.intended_application || "")}" placeholder="e.g. Hotspot screening / Eco-design" />
        </div>
        <div class="field" style="margin:0;">
          <label for="prop-iso-reason">Reason for carrying out study</label>
          <input id="prop-iso-reason" class="input" type="text" value="${escapeHtml(project.reasons_for_study || "")}" placeholder="e.g. Internal comparison of process routes" />
        </div>
        <div class="field" style="margin:0;">
          <label for="prop-iso-audience">Intended audience</label>
          <input id="prop-iso-audience" class="input" type="text" value="${escapeHtml(project.intended_audience || "")}" placeholder="e.g. Engineering team / Public" />
        </div>
        <label style="display:flex;align-items:center;gap:6px;font-size:0.78rem;cursor:pointer;">
          <input id="prop-iso-comp" type="checkbox" ${project.comparative_assertion ? "checked" : ""} />
          <span>Public comparative assertion (ISO 14044)</span>
        </label>
        <div class="field-row">
          <div class="field" style="margin:0;">
            <label for="prop-iso-review">Critical review</label>
            <select id="prop-iso-review" class="select">
              <option value="" ${!project.critical_review_type ? "selected" : ""}>None declared</option>
              <option value="internal_expert" ${project.critical_review_type === "internal_expert" ? "selected" : ""}>Internal expert</option>
              <option value="external_expert" ${project.critical_review_type === "external_expert" ? "selected" : ""}>External expert</option>
              <option value="interested_party_panel" ${project.critical_review_type === "interested_party_panel" ? "selected" : ""}>Interested-party panel</option>
            </select>
          </div>
          <div class="field" style="margin:0;">
            <label for="prop-iso-tol">Energy tol. (%)</label>
            <input id="prop-iso-tol" class="input mono" type="number" min="0.1" max="100" step="0.5" value="${escapeHtml(project.energy_balance_tolerance_pct ?? 10)}" />
          </div>
        </div>
        <div class="field" style="margin:0;">
          <label for="prop-iso-cutoff">Cut-off criteria (mass / energy / env.)</label>
          <input id="prop-iso-cutoff" class="input" type="text" value="${escapeHtml(project.cut_off_criteria || "")}" placeholder="e.g. &lt;1% mass, energy &amp; env. significance" />
        </div>
        <div class="field" style="margin:0;">
          <label for="prop-iso-assume">Assumptions &amp; limitations</label>
          <textarea id="prop-iso-assume" class="textarea" rows="2" placeholder="Data gaps, allocation choices, proxy datasets...">${escapeHtml(project.assumptions_limitations || "")}</textarea>
        </div>
        <div class="field" style="margin:0;">
          <label for="prop-iso-concl">Conclusions &amp; recommendations</label>
          <textarea id="prop-iso-concl" class="textarea" rows="2" placeholder="Key drivers and improvement recommendations...">${escapeHtml(project.conclusions_recommendations || "")}</textarea>
        </div>
      </div>
    </details>
    <details data-prop-section="norm-weight" style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
      <summary style="cursor: pointer; font-size: 0.8rem; font-weight: 650;">Normalization, Grouping &amp; Weighting</summary>
      <div style="display: grid; gap: 6px; margin-top: 8px;">
        <div style="font-size: 0.72rem; color: var(--text-secondary); line-height: 1.4;">
          Optional LCIA step: NEB = EB / N, TNEB = &Sigma;(W &times; NEB). Enter literature/user values below.
        </div>
        ${methods
          .map(
            (m) => `
          <div style="border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 5px 6px; background: var(--bg-elevated);">
            <div style="font-size: 0.72rem; font-weight: 650; margin-bottom: 4px; color: var(--text-primary);">${escapeHtml(m.name)} <span style="color:var(--text-muted); font-weight:500;">(${escapeHtml(m.unit)})</span></div>
            <div style="display: grid; grid-template-columns: 1fr 0.75fr 0.9fr; gap: 4px;">
              <input class="input mono" data-norm-method="${escapeHtml(m.id)}" type="number" min="0" step="any" value="${escapeHtml(normMap[m.id] ?? "")}" placeholder="Norm N" title="Normalization baseline N" style="padding: 3px 5px; font-size: 0.72rem;" />
              <input class="input mono" data-weight-method="${escapeHtml(m.id)}" type="number" min="0" step="any" value="${escapeHtml(weightMap[m.id] ?? "")}" placeholder="Wt W" title="Weighting factor W" style="padding: 3px 5px; font-size: 0.72rem;" />
              <input class="input" data-group-method="${escapeHtml(m.id)}" type="text" value="${escapeHtml(groupMap[m.id] || "")}" placeholder="Group" title="Optional group label" style="padding: 3px 5px; font-size: 0.72rem;" />
            </div>
          </div>
        `
          )
          .join("")}
        <div style="display: flex; gap: 6px;">
          <button id="btn-equal-weights" class="btn btn-sm" type="button" style="flex: 1;">Set Equal Weights (W=1)</button>
          <button id="btn-clear-norm-weights" class="btn btn-sm btn-ghost" type="button">Clear</button>
        </div>
      </div>
    </details>
    <details data-prop-section="parameters" style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
      <summary style="cursor: pointer; font-size: 0.8rem; font-weight: 650;">Model Parameters (${(store.diagram.parameters || []).length})</summary>
      <div style="display: grid; gap: 6px; margin-top: 8px;">
        ${(store.diagram.parameters || [])
          .map(
            (p, pIdx) => `
          <div style="display: grid; grid-template-columns: 1.2fr 0.9fr 0.7fr auto; gap: 4px; align-items: center;">
            <input class="input mono" data-param-field="name" data-param-idx="${pIdx}" value="${escapeHtml(p.name)}" placeholder="name" style="padding: 4px 6px; font-size: 0.76rem;" />
            <input class="input mono" data-param-field="value" data-param-idx="${pIdx}" type="number" step="any" value="${escapeHtml(p.value)}" style="padding: 4px 6px; font-size: 0.76rem;" />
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
    } else {
      e.target.value = String(project.functional_unit.amount);
      showToast("Functional unit amount must be greater than zero.");
    }
  });
  panel.querySelector("#prop-fu-unit").addEventListener("change", (e) => {
    store.mutate((d) => { d.project.functional_unit.unit = e.target.value; });
  });
  panel.querySelector("#prop-method").addEventListener("change", (e) => {
    if (!e.target.value) return;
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
  panel.querySelector("#prop-iso-app")?.addEventListener("change", (e) => {
    store.mutate((d) => { d.project.intended_application = e.target.value.trim() || null; });
  });
  panel.querySelector("#prop-iso-reason")?.addEventListener("change", (e) => {
    store.mutate((d) => { d.project.reasons_for_study = e.target.value.trim() || null; });
  });
  panel.querySelector("#prop-iso-audience")?.addEventListener("change", (e) => {
    store.mutate((d) => { d.project.intended_audience = e.target.value.trim() || null; });
  });
  panel.querySelector("#prop-iso-comp")?.addEventListener("change", (e) => {
    store.mutate((d) => { d.project.comparative_assertion = Boolean(e.target.checked); });
  });
  panel.querySelector("#prop-iso-review")?.addEventListener("change", (e) => {
    store.mutate((d) => { d.project.critical_review_type = e.target.value || null; });
  });
  panel.querySelector("#prop-iso-tol")?.addEventListener("change", (e) => {
    const val = Number(e.target.value);
    if (Number.isFinite(val) && val > 0) {
      store.mutate((d) => { d.project.energy_balance_tolerance_pct = val; });
    } else {
      e.target.value = String(project.energy_balance_tolerance_pct ?? 5);
      showToast("Energy balance tolerance must be greater than zero.");
    }
  });
  panel.querySelector("#prop-iso-cutoff")?.addEventListener("change", (e) => {
    store.mutate((d) => { d.project.cut_off_criteria = e.target.value.trim() || null; });
  });
  panel.querySelector("#prop-iso-assume")?.addEventListener("change", (e) => {
    store.mutate((d) => { d.project.assumptions_limitations = e.target.value.trim() || null; });
  });
  panel.querySelector("#prop-iso-concl")?.addEventListener("change", (e) => {
    store.mutate((d) => { d.project.conclusions_recommendations = e.target.value.trim() || null; });
  });
  panel.querySelectorAll("[data-norm-method]").forEach((el) => {
    el.addEventListener("change", (e) => {
      const mId = el.dataset.normMethod;
      const raw = e.target.value.trim();
      const val = raw === "" ? null : Number(raw);
      if (raw !== "" && (!Number.isFinite(val) || val <= 0)) {
        e.target.value = String(normMap[mId] ?? "");
        showToast("Normalization baseline N must be greater than zero.");
        return;
      }
      store.mutate((d) => {
        d.project.normalization_factors = d.project.normalization_factors || {};
        if (val !== null) d.project.normalization_factors[mId] = val;
        else delete d.project.normalization_factors[mId];
      });
    });
  });
  panel.querySelectorAll("[data-weight-method]").forEach((el) => {
    el.addEventListener("change", (e) => {
      const mId = el.dataset.weightMethod;
      const raw = e.target.value.trim();
      const val = raw === "" ? null : Number(raw);
      if (raw !== "" && (!Number.isFinite(val) || val < 0)) {
        e.target.value = String(weightMap[mId] ?? "");
        showToast("Weighting factor W cannot be negative.");
        return;
      }
      store.mutate((d) => {
        d.project.weighting_factors = d.project.weighting_factors || {};
        if (val !== null) d.project.weighting_factors[mId] = val;
        else delete d.project.weighting_factors[mId];
      });
    });
  });
  panel.querySelectorAll("[data-group-method]").forEach((el) => {
    el.addEventListener("change", (e) => {
      const mId = el.dataset.groupMethod;
      const cleaned = e.target.value.trim();
      store.mutate((d) => {
        d.project.grouping_labels = d.project.grouping_labels || {};
        if (cleaned) d.project.grouping_labels[mId] = cleaned;
        else delete d.project.grouping_labels[mId];
      });
    });
  });
  panel.querySelector("#btn-equal-weights")?.addEventListener("click", () => {
    store.mutate((d) => {
      d.project.weighting_factors = {};
      methods.forEach((m) => {
        d.project.weighting_factors[m.id] = 1.0;
      });
    });
    showToast(`Applied equal weighting (W = 1) across ${methods.length} impact categories.`);
  });
  panel.querySelector("#btn-clear-norm-weights")?.addEventListener("click", () => {
    store.mutate((d) => {
      d.project.normalization_factors = {};
      d.project.weighting_factors = {};
      d.project.grouping_labels = {};
    });
    showToast("Cleared normalization, grouping, and weighting entries.");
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
      const existingParam = store.diagram.parameters?.[idx];
      if (!existingParam) return;
      if (field === "name") {
        const clean = e.target.value.trim().replace(/[^A-Za-z0-9_]/g, "_");
        if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(clean)) {
          e.target.value = existingParam.name;
          showToast("Parameter name must start with a letter or underscore (e.g. gas_use).");
          return;
        }
        store.mutate((d) => {
          if (d.parameters?.[idx]) d.parameters[idx].name = clean;
        });
      } else if (field === "value") {
        const v = Number(e.target.value);
        if (!Number.isFinite(v)) {
          e.target.value = String(existingParam.value);
          showToast("Parameter value must be numeric.");
          return;
        }
        store.mutate((d) => {
          const p = d.parameters?.[idx];
          if (!p) return;
          p.value = v;
          if (p.min_value == null) p.min_value = v * 0.8;
          if (p.max_value == null) p.max_value = v * 1.2;
        });
      } else if (field === "unit") {
        store.mutate((d) => {
          if (d.parameters?.[idx]) d.parameters[idx].unit = e.target.value.trim() || null;
        });
      }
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
