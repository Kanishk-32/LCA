import { store } from "../state.js";
import { escapeHtml } from "../utils.js";

const TYPE_COLORS = {
  source: "var(--material)",
  process: "var(--process)",
  transport: "var(--energy)",
  product: "var(--product)",
  environment: "var(--emission)",
  waste: "#9333ea",
  boundary: "var(--text-muted)",
};

export function renderLibraryPanel(onAddCenterNode, onSelectTemplate) {
  const container = document.getElementById("library-panel");
  const searchInput = document.getElementById("library-search");
  if (!container) return;

  const query = (searchInput?.value || "").trim().toLowerCase();
  const processes = (store.library.processes || []).filter(
    (item) =>
      !query ||
      item.name.toLowerCase().includes(query) ||
      item.category.toLowerCase().includes(query) ||
      item.node_type.toLowerCase().includes(query)
  );

  const grouped = new Map();
  for (const item of processes) {
    if (!grouped.has(item.category)) grouped.set(item.category, []);
    grouped.get(item.category).push(item);
  }

  const templates = (store.library.templates || []).filter(
    (tmpl) => !query || tmpl.name.toLowerCase().includes(query)
  );

  const sections = [];
  for (const [category, items] of grouped.entries()) {
    sections.push(`
      <div class="palette-group">
        <div class="palette-group-title">${escapeHtml(category)}</div>
        ${items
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
            <button class="btn btn-sm btn-ghost" data-quick-add="${escapeHtml(item.id)}" type="button" title="Add to canvas">+</button>
          </div>
        `
          )
          .join("")}
      </div>
    `);
  }

  if (templates.length) {
    sections.push(`
      <div class="palette-group">
        <div class="palette-group-title">Templates</div>
        ${templates
          .map(
            (tmpl) => `
          <button
            class="palette-item"
            style="width: 100%; text-align: left; cursor: pointer;"
            data-load-template="${escapeHtml(tmpl.id)}"
            type="button"
          >
            <span class="palette-item-name">${escapeHtml(tmpl.name)}</span>
            <span style="font-size: 0.72rem; color: var(--brand);">Load</span>
          </button>
        `
          )
          .join("")}
      </div>
    `);
  }

  container.innerHTML = sections.join("") || `<p style="font-size: 0.84rem; color: var(--text-muted);">No matching items.</p>`;

  const byId = new Map((store.library.processes || []).map((p) => [p.id, p]));

  container.querySelectorAll("[data-process-id]").forEach((el) => {
    const item = byId.get(el.dataset.processId);
    if (!item) return;

    el.addEventListener("dragstart", (event) => {
      event.dataTransfer.setData("application/json", JSON.stringify(item));
    });
  });

  container.querySelectorAll("[data-quick-add]").forEach((btn) => {
    btn.addEventListener("click", (event) => {
      event.stopPropagation();
      const item = byId.get(btn.dataset.quickAdd);
      if (item && onAddCenterNode) onAddCenterNode(item);
    });
  });

  container.querySelectorAll("[data-load-template]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (onSelectTemplate) onSelectTemplate(btn.dataset.loadTemplate);
    });
  });
}
