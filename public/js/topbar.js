import { toggleAgentPanel } from "./agent/agent-panel.js?v=20261214";
import { api } from "./api.js?v=20261206";
import { autoLayoutDiagram } from "./editor/layout.js?v=20261221";
import { setLibraryTab } from "./editor/library-panel.js?v=20261206";
import { openGlossaryModal } from "./provenance.js?v=20261206";
import { store } from "./state.js?v=20261206";
import { hasOpenModal } from "./ui/modal.js?v=20261206";
import { arrayBufferToBase64, downloadTextFile, escapeHtml, formatNumber, isValidDiagramShape, showToast, slugifyId } from "./utils.js?v=20261206";
import { openWizardModal } from "./wizard.js?v=20261206";

export function syncTopbar() {
  if (!store.diagram) return;
  const titleInput = document.getElementById("project-name-input");
  const fuPill = document.getElementById("fu-pill");
  const scopeSelect = document.getElementById("scope-select");
  const undoBtn = document.getElementById("btn-undo");
  const redoBtn = document.getElementById("btn-redo");
  const connectBtn = document.getElementById("btn-connect-mode");
  const viewBtn = document.getElementById("btn-view-toggle");
  const heatmapBtn = document.getElementById("btn-heatmap-toggle");
  const emissionsBtn = document.getElementById("btn-toggle-emissions");
  const labelsBtn = document.getElementById("btn-labels-mode");
  const totalPill = document.getElementById("total-result-pill");

  if (titleInput && document.activeElement !== titleInput) {
    titleInput.value = store.diagram.project.name;
  }
  if (fuPill) {
    const fu = store.diagram.project.functional_unit;
    const targetNode = store.diagram.nodes.find((n) => n.id === fu.node);
    if (!store.diagram.nodes.length) {
      fuPill.textContent = `FU: ${formatNumber(fu.amount)} ${fu.unit} (blank canvas)`;
    } else {
      fuPill.textContent = `FU: ${formatNumber(fu.amount)} ${fu.unit} ${targetNode ? targetNode.name : fu.node}`;
    }
  }
  if (scopeSelect) {
    const scopes = store.library.scopes || [];
    const activeScope = store.diagram.project.scope || "";
    scopeSelect.innerHTML = [
      `<option value="">Scope: All stages</option>`,
      ...scopes.map(
        (s) =>
          `<option value="${escapeHtml(s.id)}" ${s.id === activeScope ? "selected" : ""} title="${escapeHtml(s.description || "")}">Scope: ${escapeHtml(s.name)}</option>`
      ),
    ].join("");
  }
  if (undoBtn) undoBtn.disabled = store.undoStack.length === 0;
  if (redoBtn) redoBtn.disabled = store.redoStack.length === 0;
  if (connectBtn) connectBtn.classList.toggle("is-active", store.connectMode);

  if (totalPill) {
    const res = store.calculation?.result;
    if (res) {
      const sol = res.solution;
      const fuAmt = res.functional_unit_amount ?? store.diagram.project.functional_unit.amount;
      const fuUnit = res.functional_unit_unit || store.diagram.project.functional_unit.unit;
      const perUnit = res.impact_per_unit ?? (fuAmt > 0 ? sol.total_impact / fuAmt : 0);
      totalPill.classList.remove("hidden");
      totalPill.textContent =
        fuAmt !== 1
          ? `Total: ${formatNumber(sol.total_impact)} ${sol.impact_unit} (${formatNumber(perUnit)}/${fuUnit})`
          : `Total: ${formatNumber(sol.total_impact)} ${sol.impact_unit}`;
    } else {
      totalPill.classList.add("hidden");
    }
  }

  if (viewBtn) {
    const hasResults = Boolean(store.calculation) || store.viewMode === "results";
    viewBtn.classList.toggle("hidden", !hasResults);
    viewBtn.textContent = store.viewMode === "results" ? "← Flow" : "Results";
  }

  if (heatmapBtn) {
    heatmapBtn.classList.toggle("hidden", !store.calculation);
    heatmapBtn.classList.toggle("is-active", store.heatmapEnabled);
  }
  if (emissionsBtn) {
    emissionsBtn.classList.toggle("is-active", store.showEmissions);
    emissionsBtn.textContent = store.showEmissions ? "Emis." : "Emis: Off";
    emissionsBtn.title = store.showEmissions ? "Hide emission arrows on canvas" : "Show emission arrows on canvas";
  }
  if (labelsBtn) {
    const labelMap = { clean: "Clean", full: "Full", minimal: "Min" };
    labelsBtn.textContent = labelMap[store.labelMode] || "Clean";
    labelsBtn.title = `Edge labels: ${labelMap[store.labelMode] || "Clean"} (click to cycle)`;
  }

  const modeSankeyBtn = document.getElementById("btn-mode-sankey");
  const modeProcessBtn = document.getElementById("btn-mode-process");
  const inSankey = store.viewMode === "results" && store.resultsTab === "sankey";
  modeSankeyBtn?.classList.toggle("is-active", inSankey);
  modeSankeyBtn?.setAttribute("aria-selected", String(inSankey));
  modeProcessBtn?.classList.toggle("is-active", !inSankey);
  modeProcessBtn?.setAttribute("aria-selected", String(!inSankey));

  const subBar = document.getElementById("subdiagram-breadcrumb");
  const subText = document.getElementById("subdiagram-path-text");
  if (subBar && subText) {
    const inSub = store.isInSubDiagram();
    subBar.classList.toggle("hidden", !inSub);
    if (inSub) {
      const names = [...store.subStack.map((f) => f.parentNodeName), "Nested Canvas"];
      subText.textContent = names.join(" ▸ ");
    }
  }
}

export function bindTopbarAndShortcuts(canvas, actions, onLibraryFilter) {
  document.getElementById("project-name-input")?.addEventListener("change", (e) => {
    store.mutate((d) => {
      d.project.name = e.target.value.trim() || "Untitled";
    });
  });

  document.getElementById("fu-pill")?.addEventListener("click", () => {
    store.setViewMode("editor");
    store.clearSelection();
  });

  document.getElementById("btn-exit-subdiagram")?.addEventListener("click", () => {
    if (store.exitSubDiagram()) {
      canvas.fitToDiagram();
      showToast("Saved sub-process to parent node.");
    }
  });

  document.getElementById("scope-select")?.addEventListener("change", (e) => {
    store.mutate((d) => {
      d.project.scope = e.target.value || null;
    });
  });

  document.getElementById("btn-clear-selection")?.addEventListener("click", () => {
    store.clearSelection();
  });

  document.getElementById("btn-undo")?.addEventListener("click", () => store.undo());
  document.getElementById("btn-redo")?.addEventListener("click", () => store.redo());
  document.getElementById("btn-connect-mode")?.addEventListener("click", () => {
    store.setConnectMode(!store.connectMode, null);
  });

  document.getElementById("btn-auto-layout")?.addEventListener("click", () => {
    store.mutate((draft) => autoLayoutDiagram(draft));
    canvas.fitToDiagram();
  });

  document.getElementById("btn-heatmap-toggle")?.addEventListener("click", () => {
    store.toggleHeatmap();
  });

  document.getElementById("btn-toggle-emissions")?.addEventListener("click", () => {
    store.toggleEmissions();
  });

  document.getElementById("btn-mode-process")?.addEventListener("click", () => {
    store.setViewMode("editor");
  });

  document.getElementById("btn-mode-sankey")?.addEventListener("click", async () => {
    store.resultsTab = "sankey";
    if (store.calculation) {
      store.setViewMode("results");
    } else if (typeof actions.runCalculateAction === "function") {
      await actions.runCalculateAction();
      if (store.calculation) {
        store.resultsTab = "sankey";
        store.setViewMode("results");
      }
    }
  });

  document.getElementById("total-result-pill")?.addEventListener("click", () => {
    if (store.calculation) {
      store.resultsTab = "hotspots";
      store.setViewMode("results");
    }
  });

  document.getElementById("btn-labels-mode")?.addEventListener("click", () => {
    store.cycleLabelMode();
  });

  const gridEl = document.getElementById("workspace-grid");
  if (gridEl && window.innerWidth <= 900) {
    gridEl.classList.add("hide-left", "hide-right");
  }
  document.getElementById("btn-toggle-left")?.addEventListener("click", () => {
    const hiding = gridEl?.classList.toggle("hide-left");
    if (window.innerWidth <= 900 && hiding === false) {
      gridEl?.classList.add("hide-right");
    }
  });
  document.getElementById("btn-toggle-right")?.addEventListener("click", () => {
    const hiding = gridEl?.classList.toggle("hide-right");
    if (window.innerWidth <= 900 && hiding === false) {
      gridEl?.classList.add("hide-left");
    }
  });

  document.getElementById("btn-databases")?.addEventListener("click", actions.openDatabasesDialog);
  document.getElementById("menu-glossary")?.addEventListener("click", openGlossaryModal);

  document.getElementById("btn-wizard")?.addEventListener("click", () => {
    openWizardModal({
      onRunCheck: actions.runCheckAction,
      onRunCalculate: actions.runCalculateAction,
    });
  });

  document.getElementById("btn-check")?.addEventListener("click", actions.runCheckAction);
  document.getElementById("btn-calculate")?.addEventListener("click", actions.runCalculateAction);
  document.getElementById("btn-compare")?.addEventListener("click", () => {
    store.resultsTab = "compare";
    store.setViewMode("results");
  });

  document.getElementById("btn-view-toggle")?.addEventListener("click", () => {
    store.setViewMode(store.viewMode === "results" ? "editor" : "results");
  });

  const moreBtn = document.getElementById("btn-more-menu");
  const moreMenu = document.getElementById("more-menu");
  const closeMoreMenu = () => {
    moreMenu?.classList.add("hidden");
    moreBtn?.setAttribute("aria-expanded", "false");
  };
  moreBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    const isHidden = moreMenu.classList.toggle("hidden");
    moreBtn.setAttribute("aria-expanded", String(!isHidden));
  });
  window.addEventListener("click", closeMoreMenu);

  document.getElementById("menu-export-json")?.addEventListener("click", () => {
    const active = store.getActiveDiagramForApi();
    const filename = `${slugifyId(active.project.name, "ecolens_project")}.json`;
    downloadTextFile(filename, JSON.stringify(active, null, 2));
    showToast(`Exported ${filename}`);
  });

  const fileInput = document.getElementById("workspace-file-input");
  document.getElementById("menu-import-json")?.addEventListener("click", () => fileInput.click());
  fileInput?.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      if (!isValidDiagramShape(parsed)) {
        showToast("Invalid EcoLens diagram JSON structure.");
        return;
      }
      store.setDiagram(parsed, { recordHistory: true });
      canvas.fitToDiagram();
      showToast("Project imported.");
    } catch {
      showToast("Invalid project JSON.");
    } finally {
      fileInput.value = "";
    }
  });

  const tabularInput = document.getElementById("tabular-file-input");
  document.getElementById("menu-import-tabular")?.addEventListener("click", () => tabularInput?.click());
  tabularInput?.addEventListener("change", async () => {
    const file = tabularInput.files?.[0];
    if (!file) return;
    try {
      const b64 = arrayBufferToBase64(await file.arrayBuffer());
      const res = await api.importActivityTable({
        filename: file.name,
        content_base64: b64,
        diagram: store.getActiveDiagramForApi() || null,
      });
      store.setDiagram(res.diagram, { recordHistory: true });
      canvas.fitToDiagram();
      showToast(`Imported ${res.rows_parsed} rows (${res.updated_edges} updated, ${res.added_edges} added).`);
    } catch (err) {
      showToast(err.message || "Failed to import CSV/Excel activity data.");
    } finally {
      tabularInput.value = "";
    }
  });

  const parameterInput = document.getElementById("parameter-file-input");
  document
    .getElementById("menu-import-parameters")
    ?.addEventListener("click", () => parameterInput?.click());
  parameterInput?.addEventListener("change", async () => {
    const file = parameterInput.files?.[0];
    if (!file) return;
    try {
      const b64 = arrayBufferToBase64(await file.arrayBuffer());
      const res = await api.importParameters({
        filename: file.name,
        content_base64: b64,
        diagram: store.getActiveDiagramForApi(),
      });
      store.setDiagram(res.diagram, { recordHistory: true });
      const warningText = res.warnings?.length ? ` ${res.warnings.length} warning(s).` : "";
      showToast(
        `Imported ${res.parameters_read} parameters (${res.parameters_updated} updated, ${res.parameters_added} added).${warningText}`
      );
      res.warnings?.forEach((warning) => console.warn(warning));
    } catch (err) {
      showToast(err.message || "Failed to import parameters.");
    } finally {
      parameterInput.value = "";
    }
  });

  document.getElementById("menu-save-baseline")?.addEventListener("click", () => {
    store.saveAsBaseline();
    showToast("Saved current diagram as baseline.");
  });

  document.getElementById("menu-blueprints")?.addEventListener("click", () => {
    gridEl?.classList.remove("hide-left");
    setLibraryTab("structures");
  });

  document.getElementById("menu-new-blank")?.addEventListener("click", actions.loadBlankDiagram);

  document.getElementById("library-search")?.addEventListener("input", onLibraryFilter);

  window.addEventListener("keydown", (event) => {
    const active = document.activeElement;
    const tag = active?.tagName;
    const isTyping =
      tag === "INPUT" ||
      tag === "TEXTAREA" ||
      tag === "SELECT" ||
      active?.getAttribute?.("contenteditable") === "true";

    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      toggleAgentPanel();
      return;
    }

    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "z") {
      if (isTyping || hasOpenModal()) return;
      event.preventDefault();
      if (event.shiftKey) store.redo();
      else store.undo();
      return;
    }

    if (event.key === "Escape") {
      if (moreMenu && !moreMenu.classList.contains("hidden")) {
        closeMoreMenu();
        return;
      }
      if (hasOpenModal()) return;
      if (store.connectMode) store.setConnectMode(false, null);
      else store.clearSelection();
      return;
    }

    if ((event.key === "Delete" || event.key === "Backspace") && !isTyping && !hasOpenModal() && store.viewMode === "editor") {
      if (store.selection.type === "node") store.deleteNode(store.selection.id);
      else if (store.selection.type === "edge") store.deleteEdge(store.selection.id);
    }
  });
}
