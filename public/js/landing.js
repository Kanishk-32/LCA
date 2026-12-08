import { api } from "./api.js?v=20261206";
import { initCursorFlow } from "./cursor-flow.js?v=20261206";
import { openGlossaryModal } from "./provenance.js?v=20261206";
import { createBlankDiagram, store } from "./state.js?v=20261206";
import { initThemeToggle } from "./theme.js?v=20261206";
import { escapeHtml, isValidDiagramShape, showToast } from "./utils.js?v=20261206";

const FLOW_STAGES = {
  inputs: {
    title: "1. Inputs & Sources:",
    detail:
      "Add materials, components, grid energy, fuels, or logistics—or pull verified datasets from BAFU-2026 & openLCA databases.",
    formula: "Column j → Technosphere A",
  },
  process: {
    title: "2. Operations & Lifecycle Stages:",
    detail:
      "Connect production, services, customer use, or recycling steps with real-time mass balance and automatic unit conversions.",
    formula: "a_ij = flow_ij / ref_product_j",
  },
  product: {
    title: "3. System Boundary & Functional Unit:",
    detail:
      "Define any delivered functional unit (mass, volume, energy, distance, or count) and switch Cradle-to-Gate, Gate-to-Gate, or Cradle-to-Grave views.",
    formula: "Demand Vector f = [FU amount]",
  },
  matrix: {
    title: "4. Audit-Ready Matrix Solve:",
    detail:
      "Compute scaling factors, hotspots, Scope 1/2/3 breakdowns, and uncertainty bands—every single cell traces cleanly to your diagram.",
    formula: "s = A⁻¹f · g = Bs · h = Cg",
  },
};

function initHeroFlowPreview() {
  const tabs = Array.from(document.querySelectorAll("[data-flow-stage].hero-flow-tab"));
  const nodes = Array.from(document.querySelectorAll("[data-flow-stage].hero-flow-node"));
  const descEl = document.getElementById("hero-flow-description");
  const formulaEl = document.getElementById("hero-flow-formula");
  if (!tabs.length || !descEl || !formulaEl) return;

  function setStage(stageKey) {
    const info = FLOW_STAGES[stageKey] || FLOW_STAGES.inputs;
    tabs.forEach((tab) => {
      const active = tab.dataset.flowStage === stageKey;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
    });
    nodes.forEach((node) => {
      const matches = node.dataset.flowStage === stageKey;
      node.classList.toggle("is-dimmed", !matches);
    });

    descEl.innerHTML = "";
    const strong = document.createElement("strong");
    strong.textContent = info.title + " ";
    descEl.append(strong, document.createTextNode(info.detail));
    formulaEl.textContent = info.formula;
  }

  tabs.forEach((tab) => {
    tab.addEventListener("click", () => setStage(tab.dataset.flowStage));
  });
  nodes.forEach((node) => {
    node.addEventListener("click", () => setStage(node.dataset.flowStage));
  });

  setStage("inputs");
}

function initLandingGlossary() {
  const handleOpen = () => openGlossaryModal();
  document.getElementById("btn-landing-glossary")?.addEventListener("click", handleOpen);
  document.getElementById("btn-footer-glossary")?.addEventListener("click", handleOpen);
}

function renderBlueprintCards(grid, statusEl, blueprints) {
  if (!grid) return;
  if (statusEl) {
    statusEl.textContent = `${blueprints.length + 1} starting structures ready`;
  }

  const orderedIds = [
    "cradle_to_gate",
    "cradle_to_grave",
    "gate_to_gate",
    "circular_recycling",
    "service_operations",
  ];
  const sorted = [...blueprints].sort((a, b) => {
    const ia = orderedIds.indexOf(a.id);
    const ib = orderedIds.indexOf(b.id);
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
  });

  const cardsHtml = sorted
    .map((bp) => {
      const fu = bp.diagram.project.functional_unit;
      const scopeLabel = (bp.diagram.project.scope || "all").replace(/_/g, "-");
      return `
        <article class="card card-interactive glass-surface glass-spotlight template-card">
          <div>
            <div class="badge" style="margin-bottom: 10px;">
              ${escapeHtml(scopeLabel)} · ${escapeHtml(bp.diagram.nodes.length)} steps
            </div>
            <h3>${escapeHtml(bp.name.replace(/\s+Structure$/i, ""))}</h3>
            <p>${escapeHtml(bp.description || "Clean generic structure ready for your measured inputs.")}</p>
          </div>
          <div style="display: flex; align-items: center; justify-content: space-between; margin-top: 6px; gap: 8px; flex-wrap: wrap;">
            <span class="mono" style="font-size: 0.76rem; color: var(--text-muted);">
              FU: ${escapeHtml(fu.amount)} ${escapeHtml(fu.unit)}
            </span>
            <button class="btn btn-primary btn-sm" data-open-blueprint="${escapeHtml(bp.id)}" type="button">
              Use Structure →
            </button>
          </div>
        </article>
      `;
    })
    .join("");

  const blankCardHtml = `
    <article class="card card-interactive glass-surface glass-spotlight template-card">
      <div>
        <div class="badge" style="margin-bottom: 10px;">custom · blank start</div>
        <h3>Blank Custom Canvas</h3>
        <p>Start completely clean with a single Main Process and Final Product, then drag any blocks from the Library.</p>
      </div>
      <div style="display: flex; align-items: center; justify-content: space-between; margin-top: 6px; gap: 8px; flex-wrap: wrap;">
        <span class="mono" style="font-size: 0.76rem; color: var(--text-muted);">Minimal canvas</span>
        <button class="btn btn-sm" id="card-new-blank" type="button">Start Blank →</button>
      </div>
    </article>
  `;

  grid.innerHTML = cardsHtml + blankCardHtml;

  grid.querySelectorAll("[data-open-blueprint]").forEach((btn) => {
    btn.addEventListener("click", () => {
      window.location.href = `/app.html?blueprint=${encodeURIComponent(btn.dataset.openBlueprint)}`;
    });
  });
}

async function initLanding() {
  window.__ECOLENS_LANDING_BOOTED__ = true;
  try {
    initThemeToggle();
  } catch {}
  try {
    initCursorFlow();
  } catch {}
  try {
    initHeroFlowPreview();
    initLandingGlossary();
  } catch {}

  const blueprintGrid = document.getElementById("blueprint-grid");
  const blueprintStatus = document.getElementById("blueprint-status");
  const grid = document.getElementById("template-grid");
  const status = document.getElementById("template-status");
  const flowSubtitle = document.getElementById("hero-flow-subtitle");
  const btnTryDemo = document.getElementById("btn-try-demo");
  const btnBlank = document.getElementById("btn-new-blank");
  const btnResume = document.getElementById("btn-resume-saved");
  const btnImport = document.getElementById("btn-import-landing");
  const fileInput = document.getElementById("landing-file-input");

  let primaryBlueprintId = "cradle_to_gate";

  const saved = store.loadSavedDiagram();
  const pillLabel = document.getElementById("landing-project-pill");
  if (saved?.project?.name && pillLabel) {
    pillLabel.textContent = `Saved Project: ${saved.project.name}`;
  }
  if (!saved) {
    btnResume.disabled = true;
    btnResume.title = "No saved diagram found in browser storage";
  } else {
    btnResume.addEventListener("click", () => {
      window.location.href = "/app.html";
    });
  }

  let defaultMethodId = "";
  let defaultUnit = "kg";

  const openBlank = () => {
    const blank = createBlankDiagram(defaultMethodId, defaultUnit);
    store.setDiagram(blank);
    window.location.href = "/app.html";
  };

  btnTryDemo?.addEventListener("click", () => {
    window.location.href = `/app.html?blueprint=${encodeURIComponent(primaryBlueprintId)}`;
  });

  async function fetchLandingPayloads() {
    const calls = [
      api.getBlueprints(),
      api.getTemplates(),
      api.getLibrary("methods"),
      api.getLibrary("units"),
    ];
    let settled = await Promise.allSettled(calls);
    if (settled.every((res) => res.status === "rejected")) {
      await new Promise((resolve) => setTimeout(resolve, 800));
      settled = await Promise.allSettled([
        api.getBlueprints(),
        api.getTemplates(),
        api.getLibrary("methods"),
        api.getLibrary("units"),
      ]);
    }
    const [bpRes, tmplRes, methRes, unitRes] = settled;
    const errors = settled
      .filter((res) => res.status === "rejected")
      .map((res) => res.reason?.message || String(res.reason || "Request failed"));
    if (errors.length === settled.length) {
      throw new Error(errors[0] || "All API requests failed");
    }
    return {
      blueprints: bpRes.status === "fulfilled" ? bpRes.value : [],
      templates: tmplRes.status === "fulfilled" ? tmplRes.value : [],
      methods: methRes.status === "fulfilled" ? methRes.value : [],
      units: unitRes.status === "fulfilled" ? unitRes.value : [],
      partialError: errors.length ? errors[0] : "",
    };
  }

  try {
    const { blueprints, templates, methods, units, partialError } = await fetchLandingPayloads();

    if (methods.length) defaultMethodId = methods[0].id;
    if (units.length) defaultUnit = units[0].symbol;
    if (blueprints.length) {
      const preferredBp = blueprints.find((b) => b.id === "cradle_to_gate") || blueprints[0];
      primaryBlueprintId = preferredBp.id;
    }

    renderBlueprintCards(blueprintGrid, blueprintStatus, blueprints);
    blueprintGrid?.querySelector("#card-new-blank")?.addEventListener("click", openBlank);

    if (flowSubtitle) {
      flowSubtitle.textContent = `${blueprints.length} universal starting structures and ${templates.length} worked examples ready — open any structure to customize.`;
    }

    status.textContent = partialError
      ? `${templates.length} example${templates.length === 1 ? "" : "s"} (${partialError})`
      : `${templates.length} worked example${templates.length === 1 ? "" : "s"}`;
    grid.innerHTML = templates
      .map(
        (tmpl) => `
        <article class="card card-interactive glass-surface glass-spotlight template-card">
          <div>
            <div class="badge" style="margin-bottom: 10px;">
              ${escapeHtml(tmpl.diagram.nodes.length)} steps • ${escapeHtml(tmpl.diagram.edges.length)} flows
            </div>
            <h3>${escapeHtml(tmpl.name)}</h3>
            <p>${escapeHtml(tmpl.description || "Explore this worked example footprint.")}</p>
          </div>
          <div style="display: flex; align-items: center; justify-content: space-between; margin-top: 6px; gap: 8px; flex-wrap: wrap;">
            <span class="mono" style="font-size: 0.76rem; color: var(--text-muted);">
              FU: ${escapeHtml(tmpl.diagram.project.functional_unit.amount)} ${escapeHtml(tmpl.diagram.project.functional_unit.unit)}
            </span>
            <button class="btn btn-sm" data-open-template="${escapeHtml(tmpl.id)}" type="button">
              Open Example →
            </button>
          </div>
        </article>
      `
      )
      .join("");

    grid.querySelectorAll("[data-open-template]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tmplId = btn.dataset.openTemplate;
        window.location.href = `/app.html?template=${encodeURIComponent(tmplId)}`;
      });
    });
  } catch (err) {
    const isLocalHost = ["localhost", "127.0.0.1", "::1"].includes(window.location.hostname);
    const detail = err?.message || "Unknown API error";
    const hint = isLocalHost
      ? `Start the Python API server (<span class="mono">.venv/bin/python api/index.py</span>) and reload this page.`
      : `Verify <span class="mono">/api/health</span> responds OK and check the deployment Runtime Logs in your Vercel dashboard.`;
    renderBlueprintCards(blueprintGrid, blueprintStatus, []);
    blueprintGrid?.querySelector("#card-new-blank")?.addEventListener("click", openBlank);
    if (blueprintStatus) blueprintStatus.textContent = "API error";
    status.textContent = "API error";
    grid.innerHTML = `
      <div class="card glass-surface">
        <strong>Could not load structures or examples from API.</strong>
        <p style="margin-top: 6px; color: var(--text-secondary);">
          ${hint}
        </p>
        <p class="mono" style="margin-top: 8px; font-size: 0.78rem; color: var(--text-muted);">
          Detail: ${escapeHtml(detail)}
        </p>
      </div>
    `;
  }

  btnBlank.addEventListener("click", openBlank);

  btnImport.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      if (!isValidDiagramShape(parsed)) {
        showToast("Invalid EcoLens diagram JSON structure.");
        fileInput.value = "";
        return;
      }
      store.setDiagram(parsed);
      window.location.href = "/app.html";
    } catch {
      showToast("Invalid JSON file.");
    } finally {
      fileInput.value = "";
    }
  });
}

initLanding();
