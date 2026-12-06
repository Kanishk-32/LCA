import { api } from "./api.js";
import { initCursorFlow } from "./cursor-flow.js";
import { openGlossaryModal } from "./provenance.js";
import { createBlankDiagram, store } from "./state.js";
import { initThemeToggle } from "./theme.js";
import { escapeHtml, showToast } from "./utils.js";

const FLOW_STAGES = {
  inputs: {
    title: "1. Inputs & Sources:",
    detail:
      "Drop raw materials, grid electricity, fuels, or transport steps onto the canvas—or import verified datasets straight from BAFU-2026 & openLCA.",
    formula: "Column j → Technosphere A",
  },
  process: {
    title: "2. Unit Process & Formulas:",
    detail:
      "Connect ports with real-time mass balance and unit conversion checks. Attach spreadsheet parameters, custom formulas, co-product allocation, and pedigree DQI.",
    formula: "a_ij = flow_ij / ref_product_j",
  },
  product: {
    title: "3. System Boundary & Functional Unit:",
    detail:
      "Group foreground vs. background processes, tag Scope 1 / 2 / 3 emissions, and define the exact delivered product reference flow (f).",
    formula: "Demand Vector f = [FU amount]",
  },
  matrix: {
    title: "4. Audit-Ready Matrix Solve:",
    detail:
      "Compute scaling factors, total elementary flows, characterized impacts, and Monte Carlo uncertainty ranges—every cell inspects back to your diagram.",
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

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.getElementById("glossary-modal-backdrop")?.remove();
    }
  });
}

async function initLanding() {
  initThemeToggle();
  initCursorFlow();
  initHeroFlowPreview();
  initLandingGlossary();

  const grid = document.getElementById("template-grid");
  const status = document.getElementById("template-status");
  const flowSubtitle = document.getElementById("hero-flow-subtitle");
  const btnTryDemo = document.getElementById("btn-try-demo");
  const btnBlank = document.getElementById("btn-new-blank");
  const btnResume = document.getElementById("btn-resume-saved");
  const btnImport = document.getElementById("btn-import-landing");
  const fileInput = document.getElementById("landing-file-input");

  let firstTemplateId = "";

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

  try {
    const [templates, methods, units] = await Promise.all([
      api.getTemplates(),
      api.getLibrary("methods"),
      api.getLibrary("units"),
    ]);

    if (methods.length) defaultMethodId = methods[0].id;
    if (units.length) defaultUnit = units[0].symbol;
    if (templates.length) {
      const preferred = templates.find((t) => t.id === "bakery") || templates[0];
      firstTemplateId = preferred.id;
      if (flowSubtitle) {
        flowSubtitle.textContent = `Interactive pipeline backed by ${templates.length} starter template${
          templates.length === 1 ? "" : "s"
        } — e.g. ${preferred.name} (${preferred.diagram.nodes.length} steps, ${preferred.diagram.edges.length} flows).`;
      }
    }

    btnTryDemo?.addEventListener("click", () => {
      if (firstTemplateId) {
        window.location.href = `/app.html?template=${encodeURIComponent(firstTemplateId)}`;
      } else {
        window.location.href = "/app.html";
      }
    });

    status.textContent = `${templates.length} starter template${templates.length === 1 ? "" : "s"}`;
    grid.innerHTML = templates
      .map(
        (tmpl) => `
        <article class="card card-interactive glass-surface glass-spotlight template-card">
          <div>
            <div class="badge" style="margin-bottom: 10px;">
              ${escapeHtml(tmpl.diagram.nodes.length)} steps • ${escapeHtml(tmpl.diagram.edges.length)} flows
            </div>
            <h3>${escapeHtml(tmpl.name)}</h3>
            <p>${escapeHtml(tmpl.description || "Open and customize this starter footprint.")}</p>
          </div>
          <div style="display: flex; align-items: center; justify-content: space-between; margin-top: 6px; gap: 8px; flex-wrap: wrap;">
            <span class="mono" style="font-size: 0.76rem; color: var(--text-muted);">
              FU: ${escapeHtml(tmpl.diagram.project.functional_unit.amount)} ${escapeHtml(tmpl.diagram.project.functional_unit.unit)}
            </span>
            <button class="btn btn-primary btn-sm" data-open-template="${escapeHtml(tmpl.id)}" type="button">
              Open Template →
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
    status.textContent = "API offline";
    grid.innerHTML = `
      <div class="card glass-surface">
        <strong>Could not load templates from API.</strong>
        <p style="margin-top: 6px; color: var(--text-secondary);">
          Start the Python API server (<span class="mono">uvicorn api.index:app --reload --port 8000</span>)
          and reload this page.
        </p>
      </div>
    `;
  }

  btnBlank.addEventListener("click", () => {
    const blank = createBlankDiagram(defaultMethodId, defaultUnit);
    store.setDiagram(blank);
    window.location.href = "/app.html";
  });

  btnImport.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      store.setDiagram(parsed);
      window.location.href = "/app.html";
    } catch {
      showToast("Invalid JSON file.");
    }
  });
}

initLanding();
