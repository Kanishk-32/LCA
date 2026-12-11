import { api } from "../api.js?v=20261206";
import { store } from "../state.js?v=20261206";
import { escapeHtml, formatNumber, showToast } from "../utils.js?v=20261206";

export function renderEdgeJumpList(title, items) {
  return `
    <div class="palette-group">
      <div class="palette-group-title">${escapeHtml(title)}</div>
      ${
        items.length
          ? items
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
}

export function renderEdgeProperties(panel, titleEl, clearBtn, edgeIndex, fallbackRenderProject) {
  const edge = store.diagram.edges[edgeIndex];
  if (!edge) {
    if (fallbackRenderProject) fallbackRenderProject(panel, titleEl, clearBtn);
    return;
  }

  titleEl.textContent = "Flow Properties";
  clearBtn.classList.remove("hidden");

  const flows = store.library.flows || [];
  const units = store.library.units || [];
  const hasKnownFlow = flows.some((f) => f.id === edge.flow);
  // Values hydrated from /api/config; inline numbers are last-resort fallbacks.
  const defaults = store.runtimeDefaults || {};
  const dqiDefault = Number(defaults.dqi_score ?? 2);
  const sdDefault = Number(defaults.uncertainty_sd_pct ?? 10);
  const infraFacilitiesDefault = Number(defaults.infra_facilities ?? 1);
  const infraAnnualDefault = Number(defaults.infra_annual_production ?? 100000);
  const infraLifetimeDefault = Number(defaults.infra_lifetime_years ?? 25);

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
        <input id="prop-edge-amount" class="input mono" type="number" step="any" min="0" value="${escapeHtml(edge.amount)}" />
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

    <div class="field field-checkbox">
      <input id="prop-edge-avoided" type="checkbox" ${edge.avoided ? "checked" : ""} />
      <label for="prop-edge-avoided">Avoided / substitution credit (negative scaling)</label>
    </div>

    <div class="field">
      <label for="prop-edge-source">Data source</label>
      <input id="prop-edge-source" class="input" type="text" placeholder="e.g. Utility bill, IPCC AR6" value="${escapeHtml(edge.source || "")}" />
    </div>

    <details data-prop-section="edge-provenance" style="margin: 8px 0; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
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

    <details data-prop-section="edge-formula" style="margin: 8px 0 10px; border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; background: var(--bg-subtle);">
      <summary style="cursor: pointer; font-size: 0.78rem; font-weight: 650;">Formula, Allocation &amp; Uncertainty</summary>
      <div style="display: grid; gap: 8px; margin-top: 8px;">
        <div class="field" style="margin:0;">
          <label for="prop-edge-formula">Amount formula (uses Project Parameters)</label>
          <input id="prop-edge-formula" class="input mono" type="text" placeholder="e.g. 1.25 * param_1" value="${escapeHtml(edge.formula || "")}" />
        </div>
        <div class="field-row">
          <div class="field" style="margin:0;">
            <label for="prop-edge-alloc">Alloc factor (0–1)</label>
            <input id="prop-edge-alloc" class="input mono" type="number" step="0.01" min="0" max="1" value="${escapeHtml(edge.allocation_factor ?? "")}" />
          </div>
          <div class="field" style="margin:0;">
            <label for="prop-edge-price">Price / unit (econ)</label>
            <input id="prop-edge-price" class="input mono" type="number" step="any" min="0" value="${escapeHtml(edge.economic_value ?? "")}" />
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
            <input id="prop-edge-sd" class="input mono" type="number" step="1" min="0" max="200" value="${escapeHtml(edge.uncertainty?.sd_pct ?? sdDefault)}" />
          </div>
        </div>
        <div style="border-top:1px dashed var(--border);padding-top:6px;">
          <div style="font-size:0.72rem;color:var(--text-secondary);margin-bottom:4px;">Pedigree DQI (1=best, 5=poor; reads pedigree_matrix.csv)</div>
          <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:4px;margin-bottom:6px;">
            <input id="dqi-rel" class="input mono" type="number" min="1" max="5" value="${dqiDefault}" title="Reliability (1-5)" style="padding:3px 4px;font-size:0.74rem;" />
            <input id="dqi-comp" class="input mono" type="number" min="1" max="5" value="${dqiDefault}" title="Completeness (1-5)" style="padding:3px 4px;font-size:0.74rem;" />
            <input id="dqi-temp" class="input mono" type="number" min="1" max="5" value="${dqiDefault}" title="Temporal (1-5)" style="padding:3px 4px;font-size:0.74rem;" />
            <input id="dqi-geo" class="input mono" type="number" min="1" max="5" value="${dqiDefault}" title="Geographical (1-5)" style="padding:3px 4px;font-size:0.74rem;" />
            <input id="dqi-tech" class="input mono" type="number" min="1" max="5" value="${dqiDefault}" title="Technological (1-5)" style="padding:3px 4px;font-size:0.74rem;" />
          </div>
          <button id="btn-apply-dqi" class="btn btn-sm" type="button" style="width:100%;">Compute SD% from DQI Pedigree</button>
        </div>
        <div style="border-top:1px dashed var(--border);padding-top:6px;">
          <div style="font-size:0.72rem;color:var(--text-secondary);margin-bottom:4px;">Capital Amortization: f = facilities / (annual &times; years)</div>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:4px;margin-bottom:6px;">
            <input id="infra-facilities" class="input mono" type="number" min="0.0001" step="any" value="${infraFacilitiesDefault}" title="Number of facilities" placeholder="Fac." style="padding:3px 4px;font-size:0.74rem;" />
            <input id="infra-annual" class="input mono" type="number" min="0.0001" step="any" value="${infraAnnualDefault}" title="Annual production output" placeholder="Annual" style="padding:3px 4px;font-size:0.74rem;" />
            <input id="infra-years" class="input mono" type="number" min="0.1" step="any" value="${infraLifetimeDefault}" title="Facility lifetime (years)" placeholder="Years" style="padding:3px 4px;font-size:0.74rem;" />
          </div>
          <button id="btn-apply-infra" class="btn btn-sm" type="button" style="width:100%;">Apply Amortized Flow Share</button>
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
    if (!cleaned) {
      e.target.value = edge.flow;
      return;
    }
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
    } else {
      e.target.value = String(edge.amount);
      showToast("Flow amount must be zero or positive.");
    }
  });

  panel.querySelector("#prop-edge-unit").addEventListener("change", (e) => {
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].unit = e.target.value;
    });
  });

  panel.querySelector("#prop-edge-avoided")?.addEventListener("change", (e) => {
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].avoided = Boolean(e.target.checked);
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
      reliability: Number(panel.querySelector("#dqi-rel")?.value) || dqiDefault,
      completeness: Number(panel.querySelector("#dqi-comp")?.value) || dqiDefault,
      temporal: Number(panel.querySelector("#dqi-temp")?.value) || dqiDefault,
      geographical: Number(panel.querySelector("#dqi-geo")?.value) || dqiDefault,
      technological: Number(panel.querySelector("#dqi-tech")?.value) || dqiDefault,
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

  panel.querySelector("#btn-apply-infra")?.addEventListener("click", async () => {
    const facilities = Number(panel.querySelector("#infra-facilities")?.value);
    const annual_production = Number(panel.querySelector("#infra-annual")?.value);
    const lifetime_years = Number(panel.querySelector("#infra-years")?.value);
    if (!(facilities > 0 && annual_production > 0 && lifetime_years > 0)) {
      showToast("Facilities, annual output, and lifetime must be positive.");
      return;
    }
    try {
      const resp = await api.amortizeInfrastructure({
        facilities,
        annual_production,
        lifetime_years,
        production_unit: edge.unit || "unit",
      });
      store.mutate((d) => {
        if (d.edges[edgeIndex]) {
          d.edges[edgeIndex].amount = resp.amortized_per_unit;
          d.edges[edgeIndex].source = `Amortized capital (${facilities} / (${annual_production} × ${lifetime_years} yr))`;
        }
      });
      showToast(`Applied amortized share: ${resp.amortized_per_unit.toExponential(3)} per ${edge.unit || "unit"}`);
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
    if (raw !== "" && (!Number.isFinite(v) || v < 0 || v > 1)) {
      e.target.value = String(edge.allocation_factor ?? "");
      showToast("Allocation factor must be between 0 and 1.");
      return;
    }
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].allocation_factor = v;
    });
  });
  panel.querySelector("#prop-edge-price")?.addEventListener("change", (e) => {
    const raw = e.target.value.trim();
    const v = raw === "" ? null : Number(raw);
    if (raw !== "" && (!Number.isFinite(v) || v < 0)) {
      e.target.value = String(edge.economic_value ?? "");
      showToast("Price per unit cannot be negative.");
      return;
    }
    store.mutate((d) => {
      if (d.edges[edgeIndex]) d.edges[edgeIndex].economic_value = v;
    });
  });

  const syncUnc = (fromSd = false) => {
    let dist = panel.querySelector("#prop-edge-dist")?.value || "";
    const sd = Number(panel.querySelector("#prop-edge-sd")?.value);
    if (fromSd && !dist && Number.isFinite(sd)) {
      dist = "lognormal";
    }
    store.mutate((d) => {
      const target = d.edges[edgeIndex];
      if (!target) return;
      if (!dist) target.uncertainty = null;
      else target.uncertainty = { distribution: dist, sd_pct: Number.isFinite(sd) && sd >= 0 ? sd : 10 };
    });
  };
  panel.querySelector("#prop-edge-dist")?.addEventListener("change", () => syncUnc(false));
  panel.querySelector("#prop-edge-sd")?.addEventListener("change", () => syncUnc(true));

  panel.querySelector("#prop-edge-delete").addEventListener("click", () => {
    store.deleteEdge(edgeIndex);
  });
}

export function renderEdgeGroupProperties(panel, titleEl, clearBtn, groupKey, fallbackRenderProject) {
  const [fromId, toId] = String(groupKey).split("->");
  const matches = store.diagram.edges
    .map((e, idx) => ({ e, idx }))
    .filter(({ e }) => e.from === fromId && e.to === toId);

  if (!matches.length) {
    if (fallbackRenderProject) fallbackRenderProject(panel, titleEl, clearBtn);
    return;
  }

  const allEmissions = matches.every(({ e }) => e.kind === "emission");
  titleEl.textContent = `${allEmissions ? "Emissions" : "Flows"} (${matches.length})`;
  clearBtn.classList.remove("hidden");

  panel.innerHTML = `
    <div style="font-size: 0.78rem; color: var(--text-muted); margin-bottom: 10px;">
      <strong>${escapeHtml(fromId)}</strong> → <strong>${escapeHtml(toId)}</strong>
    </div>
    ${renderEdgeJumpList(`${allEmissions ? "Emissions" : "Links"} (${matches.length})`, matches)}
  `;

  panel.querySelectorAll("[data-jump-edge]").forEach((btn) => {
    btn.addEventListener("click", () => store.select("edge", Number(btn.dataset.jumpEdge)));
  });
}
