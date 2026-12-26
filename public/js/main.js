import { createWorkspaceActions } from "./actions.js?v=20261206";
import { initAgentPanel, toggleAgentPanel } from "./agent/agent-panel.js?v=20261214";
import { initChecksToggle, renderChecksDock, runChecksNow, scheduleLiveCheck } from "./checks.js?v=20261206";
import { initCursorFlow } from "./cursor-flow.js?v=20261206";
import { FlowCanvas } from "./editor/canvas.js?v=20261226";
import { getLibraryTab, renderLibraryPanel } from "./editor/library-panel.js?v=20261206";
import { renderPropertiesPanel } from "./editor/properties.js?v=20261221";
import { buildOfflineLibrary, createInitialDiagram } from "./offline-library.js?v=20261209b";
import { renderResultsView } from "./results/results-view.js?v=20261206";
import { store } from "./state.js?v=20261206";
import { initThemeToggle } from "./theme.js?v=20261206";
import { bindTopbarAndShortcuts, syncTopbar } from "./topbar.js?v=20261226";
import { escapeHtml } from "./utils.js?v=20261206";

const canvas = new FlowCanvas();
const actions = createWorkspaceActions(canvas);

const libraryHandlers = {
  onAddCenterNode: actions.addItemToCenter,
  onSelectBlank: actions.loadBlankDiagram,
  onSelectBlueprint: actions.loadBlueprintById,
  onSelectTemplate: actions.loadTemplateById,
  onApplyOrAddFlow: actions.applyOrAddFlow,
  onOpenDatabases: actions.openDatabasesDialog,
  onRetryApi: async () => {
    const ok = await actions.loadLibraryFromApi({ notifySuccess: true });
    if (ok) runChecksNow();
  },
};

function renderChecksBar() {
  renderChecksDock({
    onFocusNode: (nodeId) => {
      store.setViewMode("editor");
      canvas.focusNode(nodeId);
    },
    onFocusEdge: (edgeIdx) => {
      store.setViewMode("editor");
      store.select("edge", edgeIdx);
    },
  });
}

let userEditedSinceBoot = false;
let isBooting = true;

function renderAll(reason) {
  syncTopbar();

  if (reason === "selection") {
    canvas.syncSelection();
    renderPropertiesPanel({ onEnterSubDiagram: actions.enterSubDiagram });
    if (getLibraryTab() === "flows") renderLibraryPanel(libraryHandlers);
    return;
  }

  if (reason === "connect") {
    canvas.updateHint();
    return;
  }

  if (reason === "validation") {
    canvas.syncValidation();
    renderChecksBar();
    renderPropertiesPanel({ onEnterSubDiagram: actions.enterSubDiagram });
    return;
  }

  if (reason === "calculation") {
    if (store.heatmapEnabled) canvas.render(actions.enterSubDiagram);
    renderPropertiesPanel({ onEnterSubDiagram: actions.enterSubDiagram });
    if (store.viewMode === "results") renderResultsView(canvas, actions.runCalculateAction);
    return;
  }

  if (reason === "baseline") {
    return;
  }

  if (reason === "config") {
    renderPropertiesPanel({ onEnterSubDiagram: actions.enterSubDiagram });
    return;
  }

  if (reason === "view") {
    canvas.render(actions.enterSubDiagram);
    if (store.viewMode === "results") renderResultsView(canvas, actions.runCalculateAction);
    else document.getElementById("results-overlay")?.classList.add("hidden");
    return;
  }

  if (reason === "library") {
    renderLibraryPanel(libraryHandlers);
    renderPropertiesPanel({ onEnterSubDiagram: actions.enterSubDiagram });
    return;
  }

  // Full diagram update
  if (!isBooting) userEditedSinceBoot = true;
  canvas.render(actions.enterSubDiagram);
  renderPropertiesPanel({ onEnterSubDiagram: actions.enterSubDiagram });
  renderChecksBar();
  if (store.viewMode === "results") {
    renderResultsView(canvas, actions.runCalculateAction);
  }
  scheduleLiveCheck();
}

async function initApp() {
  window.__ECOLENS_BOOTED__ = true;
  try {
    initThemeToggle(() => {
      canvas.render();
      renderResultsView(canvas, actions.runCalculateAction);
    });
  } catch (err) {
    console.warn("Theme toggle init error:", err);
  }
  try {
    initCursorFlow();
  } catch (err) {
    console.warn("Cursor flow init error:", err);
  }
  try {
    initChecksToggle();
    bindTopbarAndShortcuts(canvas, actions, () => renderLibraryPanel(libraryHandlers));
  } catch (err) {
    console.warn("Topbar bind error:", err);
  }

  store.subscribe((_, reason) => renderAll(reason));

  // Render synchronously from offline scaffold so panels are never blank.
  store.setLibrary(buildOfflineLibrary());
  const bootParams = new URLSearchParams(window.location.search);
  const startBlank = bootParams.get("blank") === "1";
  const saved = startBlank ? null : store.loadSavedDiagram();
  store.setDiagram(saved || createInitialDiagram(), { persist: Boolean(saved) || startBlank });
  userEditedSinceBoot = false;
  isBooting = false;
  renderLibraryPanel(libraryHandlers);
  canvas.fitToDiagram(false);

  const ok = await actions.loadLibraryFromApi();
  if (ok) {
    const params = new URLSearchParams(window.location.search);
    if (!userEditedSinceBoot && (startBlank || params.get("blueprint") || params.get("template") || !saved)) {
      await actions.loadInitialDiagram();
      canvas.fitToDiagram(false);
    }
    await runChecksNow();
  }

  const agentCtrl = initAgentPanel(canvas, actions, async () => {
    await runChecksNow();
  });
  document.getElementById("btn-agent-toggle")?.addEventListener("click", () => agentCtrl?.toggle());

  const params = new URLSearchParams(window.location.search);
  const agentPrompt = params.get("prompt");
  const agentMode = params.get("data_mode") === "no_database" ? "no_database" : "hybrid";
  if (params.get("agent") === "1") {
    if (agentPrompt && agentPrompt.trim()) {
      agentCtrl?.startPrompt(agentPrompt.trim(), agentMode);
    } else {
      toggleAgentPanel(true);
    }
  }
  window.__ECOLENS_READY__ = true;
}

initApp().catch((err) => {
  console.error("EcoLens startup error:", err);
  const libEl = document.getElementById("library-panel");
  if (libEl && !libEl.innerHTML.trim()) {
    libEl.innerHTML = `<div class="library-offline-banner"><strong>Startup Error</strong><div style="font-size:0.74rem;">${escapeHtml(err?.message || String(err))}</div></div>`;
  }
});
