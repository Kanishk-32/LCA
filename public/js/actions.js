import { api } from "./api.js?v=20261206";
import { runChecksNow } from "./checks.js?v=20261206";
import { openDatabasesModal } from "./databases.js?v=20261209b";
import { createBlankDiagram, store } from "./state.js?v=20261206";
import { buildOfflineLibrary } from "./offline-library.js?v=20261206";
import { showToast } from "./utils.js?v=20261206";

let quickAddStep = 0;

export function createWorkspaceActions(canvas) {
  async function runCheckAction() {
    const report = await runChecksNow();
    if (report?.valid) showToast("All required checks passed.");
    else if (report) showToast("Validation found issues — check the bottom bar.");
  }

  async function runCalculateAction() {
    try {
      const diag = store.getActiveDiagramForApi();
      const response = await api.calculate(diag);
      store.setValidation(response.validation);
      store.setCalculation(response);
      store.resultsTab = "hotspots";
      store.setViewMode("results");
    } catch (err) {
      if (err.payload?.detail?.validation) {
        store.setValidation(err.payload.detail.validation);
      }
      showToast(err.message);
    }
  }

  async function loadInitialDiagram() {
    const params = new URLSearchParams(window.location.search);
    if (params.get("blank") === "1") {
      loadBlankDiagram();
      return;
    }
    const blueprintId = params.get("blueprint");
    const templateId = params.get("template");

    if (blueprintId) {
      try {
        const bp = await api.getBlueprint(blueprintId);
        store.setDiagram(bp.diagram);
        return;
      } catch {
        showToast(`Blueprint '${blueprintId}' could not be loaded.`);
      }
    }

    if (templateId) {
      try {
        const tmpl = await api.getTemplate(templateId);
        store.setDiagram(tmpl.diagram);
        return;
      } catch {
        showToast(`Template '${templateId}' could not be loaded.`);
      }
    }

    const saved = store.loadSavedDiagram();
    if (saved) {
      store.setDiagram(saved);
      return;
    }

    const defaultBp =
      store.library.blueprints?.find((b) => b.id === "cradle_to_gate") ||
      store.library.blueprints?.[0];
    if (defaultBp) {
      store.setDiagram(defaultBp.diagram);
      return;
    }

    const defaultMethod = store.runtimeDefaults?.default_method || "gwp100_ar6";
    const defaultUnit = store.runtimeDefaults?.default_unit || "kg";
    store.setDiagram(
      store.applyRuntimeDefaultsToBlank(createBlankDiagram(defaultMethod, defaultUnit))
    );
  }

  function loadBlankDiagram() {
    const defaultMethod = store.runtimeDefaults?.default_method || "gwp100_ar6";
    const defaultUnit = store.runtimeDefaults?.default_unit || "kg";
    store.subStack = [];
    store.baseline = null;
    try {
      window.localStorage.removeItem("ecolens_baseline_project_v1");
    } catch {
      // Ignore storage access restriction.
    }
    store.setCalculation(null);
    store.setValidation(null);
    store.select(null, null);
    store.setViewMode("editor");
    store.setDiagram(
      store.applyRuntimeDefaultsToBlank(createBlankDiagram(defaultMethod, defaultUnit)),
      { recordHistory: true }
    );
    canvas.fitToDiagram();
    showToast("Blank canvas ready.");
  }

  async function loadBlueprintById(id) {
    try {
      const bp = await api.getBlueprint(id);
      store.setViewMode("editor");
      store.setDiagram(bp.diagram, { recordHistory: true });
      canvas.fitToDiagram();
      showToast(`Loaded "${bp.name}"`);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function loadTemplateById(id) {
    try {
      const tmpl = await api.getTemplate(id);
      store.setViewMode("editor");
      store.setDiagram(tmpl.diagram, { recordHistory: true });
      canvas.fitToDiagram();
      showToast(`Loaded "${tmpl.name}"`);
    } catch (err) {
      showToast(err.message);
    }
  }

  function addItemToCenter(item) {
    const vp = document.getElementById("canvas-viewport");
    const rect = vp.getBoundingClientRect();
    const pt = canvas.screenToWorld(rect.left + rect.width / 2, rect.top + rect.height / 2);
    const offset = (quickAddStep % 5) * 26;
    quickAddStep += 1;
    store.addNode({
      type: item.node_type,
      name: item.name,
      x: Math.max(40, pt.x - 90 + offset),
      y: Math.max(40, pt.y - 38 + offset),
      ...(item.node_type === "boundary" ? { width: 420, height: 260 } : {}),
      stage: item.default_stage || null,
      data_quality: "generic",
    });
  }

  function applyOrAddFlow(flow, { applyOnly = false, forceAdd = false } = {}) {
    if (!store.diagram || !flow) return;
    if (!forceAdd && store.selection?.type === "edge") {
      const idx = store.selection.id;
      store.mutate((d) => {
        const target = d.edges[idx];
        if (!target) return;
        target.flow = flow.id;
        target.kind = flow.kind;
        target.unit = flow.default_unit || target.unit;
      });
      showToast(`Applied flow "${flow.name}" (${flow.default_unit}).`);
      return;
    }

    if (applyOnly) {
      showToast(`Select an arrow on canvas to swap its flow, or click + to add "${flow.name}".`);
      return;
    }

    let selectedNode =
      store.selection?.type === "node"
        ? store.diagram.nodes.find((n) => n.id === store.selection.id)
        : store.diagram.nodes.find((n) => n.type === "process");

    if (flow.kind === "emission") {
      if (!selectedNode || ["environment", "waste", "boundary", "product"].includes(selectedNode.type)) {
        const procId = store.addNode({
          type: "process",
          name: "Process step",
          x: 320,
          y: 160,
          stage: "gate",
          data_quality: "generic",
        });
        selectedNode = store.diagram.nodes.find((n) => n.id === procId);
      }
      let envNode = store.diagram.nodes.find((n) => n.type === "environment");
      if (!envNode) {
        const envId = store.addNode({
          type: "environment",
          name: "Environment",
          x: (selectedNode?.x ?? 320) + 120,
          y: (selectedNode?.y ?? 160) + 180,
          stage: "gate",
          data_quality: "generic",
        });
        envNode = store.diagram.nodes.find((n) => n.id === envId);
      }
      if (selectedNode && envNode && selectedNode.id !== envNode.id) {
        store.addEdge({
          from: selectedNode.id,
          to: envNode.id,
          flow: flow.id,
          kind: "emission",
          amount: 0,
          unit: flow.default_unit || "kg",
          source: "user entry",
        });
        showToast(`Added emission "${flow.name}" from ${selectedNode.name}.`);
        return;
      }
    }

    const baseX = Math.max(40, (selectedNode?.x ?? 320) - 250);
    const baseY = Math.max(40, (selectedNode?.y ?? 160) + (quickAddStep % 4) * 32);
    quickAddStep += 1;
    const sourceId = store.addNode({
      type: "source",
      name: flow.name,
      x: baseX,
      y: baseY,
      stage: "cradle",
      data_quality: "generic",
    });
    if (selectedNode && !["source", "environment", "waste", "boundary"].includes(selectedNode.type)) {
      store.addEdge({
        from: sourceId,
        to: selectedNode.id,
        flow: flow.id,
        kind: flow.kind || "material",
        amount: 0,
        unit: flow.default_unit || "kg",
        source: "user entry",
      });
      showToast(`Added "${flow.name}" feeding ${selectedNode.name}.`);
    } else {
      showToast(`Added "${flow.name}" source box.`);
    }
  }

  function enterSubDiagram(nodeId) {
    if (store.enterSubDiagram(nodeId)) {
      store.setViewMode("editor");
      canvas.fitToDiagram();
      showToast("Opened sub-process canvas — click Back & Save when done.");
    }
  }

  function openDatabasesDialog() {
    openDatabasesModal({
      onImportDiagram: (diagram) => {
        store.setDiagram(diagram, { recordHistory: true });
        store.setViewMode("editor");
        canvas.fitToDiagram();
        showToast(`Imported "${diagram.project.name}" to canvas.`);
      },
    });
  }

  async function loadLibraryFromApi({ notifySuccess = false } = {}) {
    try {
      const [processes, flows, units, methods, scopes, gridRegions, blueprints, templates, runtimeConfig] = await Promise.all([
        api.getLibrary("processes"),
        api.getLibrary("flows"),
        api.getLibrary("units"),
        api.getLibrary("methods"),
        api.getLibrary("scopes"),
        api.getLibrary("grid_regions"),
        api.getBlueprints().catch(() => []),
        api.getTemplates().catch(() => []),
        api.getConfig().catch(() => null),
      ]);
      store.apiOnline = true;
      if (runtimeConfig) store.setRuntimeDefaults(runtimeConfig);
      store.setLibrary({ processes, flows, units, methods, scopes, gridRegions, blueprints, templates });
      if (notifySuccess) showToast("Connected to EcoLens API.");
      return true;
    } catch {
      store.apiOnline = false;
      store.setLibrary(buildOfflineLibrary());
      showToast("API offline — start .venv/bin/python api/index.py to calculate & browse databases.");
      return false;
    }
  }

  return {
    runCheckAction,
    runCalculateAction,
    loadInitialDiagram,
    loadBlankDiagram,
    loadBlueprintById,
    loadTemplateById,
    addItemToCenter,
    applyOrAddFlow,
    enterSubDiagram,
    openDatabasesDialog,
    loadLibraryFromApi,
  };
}
