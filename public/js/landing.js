import { api } from "./api.js";
import { createBlankDiagram, store } from "./state.js";
import { escapeHtml, showToast } from "./utils.js";

async function initLanding() {
  const grid = document.getElementById("template-grid");
  const status = document.getElementById("template-status");
  const btnTryDemo = document.getElementById("btn-try-demo");
  const btnBlank = document.getElementById("btn-new-blank");
  const btnResume = document.getElementById("btn-resume-saved");
  const btnImport = document.getElementById("btn-import-landing");
  const fileInput = document.getElementById("landing-file-input");

  let firstTemplateId = "";

  const saved = store.loadSavedDiagram();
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
        <article class="card card-interactive template-card">
          <div>
            <div class="badge" style="margin-bottom: 10px;">
              ${escapeHtml(tmpl.diagram.nodes.length)} steps • ${escapeHtml(tmpl.diagram.edges.length)} flows
            </div>
            <h3>${escapeHtml(tmpl.name)}</h3>
            <p>${escapeHtml(tmpl.description || "Open and customize this starter footprint.")}</p>
          </div>
          <div style="display: flex; align-items: center; justify-content: space-between; margin-top: 6px;">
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
      <div class="card">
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
