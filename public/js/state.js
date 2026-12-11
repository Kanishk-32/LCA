import { isValidDiagramShape, uniqueId } from "./utils.js?v=20261206";

const STORAGE_KEY = "ecolens_active_project_v1";
const BASELINE_KEY = "ecolens_baseline_project_v1";
const MAX_HISTORY = 50;

function deepClone(obj) {
  return JSON.parse(JSON.stringify(obj));
}

export function createBlankDiagram(defaultMethodId = "gwp100_ar6", defaultUnit = "kg") {
  const cleanMethod = defaultMethodId || "gwp100_ar6";
  return {
    project: {
      name: "New Product Footprint",
      functional_unit: { node: "product_1", amount: 1, unit: defaultUnit },
      method: cleanMethod,
      description: "",
    },
    nodes: [
      { id: "process_1", type: "process", name: "Main process", x: 300, y: 160, data_quality: "generic" },
      { id: "product_1", type: "product", name: "Final product", x: 600, y: 160, data_quality: "generic" },
      { id: "env", type: "environment", name: "Environment", x: 300, y: 360, data_quality: "generic" },
    ],
    edges: [
      {
        from: "process_1",
        to: "product_1",
        flow: "finished_product",
        kind: "material",
        amount: 0,
        unit: defaultUnit,
        source: "unset — enter a measured amount",
      },
    ],
  };
}

class ProjectStore {
  constructor() {
    this.diagram = null;
    this.subStack = [];
    this.apiOnline = true;
    this.baseline = this.loadBaselineFromStorage();
    this.library = {
      processes: [],
      flows: [],
      units: [],
      methods: [],
      scopes: [],
      gridRegions: [],
      blueprints: [],
      templates: [],
    };
    // Last-resort fallbacks only; /api/config hydrates these on boot via
    // store.setRuntimeDefaults(). Keep them in sync with src/ecolens/config.py.
    this.runtimeDefaults = {
      default_method: "gwp100_ar6",
      default_scope: "cradle_to_gate",
      default_unit: "kg",
      mass_balance_tolerance_pct: 5,
      energy_balance_tolerance_pct: 10,
      dqi_score: 2,
      uncertainty_sd_pct: 10,
      infra_facilities: 1,
      infra_annual_production: 100000,
      infra_lifetime_years: 25,
      mc_iterations: 250,
      mc_min_iterations: 10,
      mc_max_iterations: 2000,
      sensitivity_steps: 7,
      sensitivity_swing_pct: 20,
      search_limit: 40,
      max_search_limit: 200,
      max_upload_mb: 95,
    };
    this.selection = { type: null, id: null };
    this.validation = null;
    this.calculation = null;
    this.comparison = null;
    this.connectFromNodeId = null;
    this.connectMode = false;
    this.viewMode = "editor"; // "editor" | "results"
    this.resultsTab = "hotspots"; // "hotspots" | "sankey" | "compare" | "report"
    this.heatmapEnabled = false;
    this.showEmissions = true;
    this.labelMode = "clean"; // "clean" | "full" | "minimal"
    this.undoStack = [];
    this.redoStack = [];
    this.listeners = new Set();
  }

  subscribe(listener) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  emit(reason = "update") {
    for (const listener of this.listeners) {
      listener(this, reason);
    }
  }

  persist() {
    if (!this.diagram) return;
    const rootSnapshot = this.getRootDiagramForSolve();
    if (rootSnapshot) {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(rootSnapshot));
    }
  }

  isInSubDiagram() {
    return this.subStack.length > 0;
  }

  _packSubDiagram(diag) {
    const cleanNodes = deepClone(diag.nodes || []);
    const cleanEdges = deepClone(diag.edges || []);
    const packed = { nodes: cleanNodes, edges: cleanEdges };
    if (diag._entryNode && cleanNodes.some((n) => n.id === diag._entryNode)) {
      packed.entry_node = diag._entryNode;
    }
    const candidateExit = diag.project?.functional_unit?.node || diag._exitNode;
    if (candidateExit && cleanNodes.some((n) => n.id === candidateExit)) {
      packed.exit_node = candidateExit;
    }
    if (Array.isArray(diag.parameters) && diag.parameters.length) {
      packed.parameters = deepClone(diag.parameters);
    }
    if (diag._providerMeta) packed.provider_meta = deepClone(diag._providerMeta);
    return packed;
  }

  getActiveDiagramForApi() {
    return this.getRootDiagramForSolve() || this.diagram;
  }

  getRootDiagramForSolve() {
    if (!this.diagram) return null;
    let current = deepClone(this.diagram);
    for (let i = this.subStack.length - 1; i >= 0; i -= 1) {
      const frame = this.subStack[i];
      const parentCopy = deepClone(frame.parentDiagram);
      const target = parentCopy.nodes.find((n) => n.id === frame.parentNodeId);
      if (target) {
        target.sub_diagram = this._packSubDiagram(current);
      }
      current = parentCopy;
    }
    return current;
  }

  enterSubDiagram(nodeId) {
    if (!this.diagram) return false;
    const node = this.diagram.nodes.find((n) => n.id === nodeId);
    if (!node || !["process", "source", "transport"].includes(node.type)) return false;

    const existing = node.sub_diagram;
    const unit =
      node.reference_unit ||
      existing?.provider_meta?.unit ||
      this.diagram.project.functional_unit?.unit ||
      "kg";
    const subNodes = existing?.nodes?.length
      ? deepClone(existing.nodes)
      : [
          {
            id: "sub_prep",
            type: "process",
            name: "Prep / pre-step",
            x: 120,
            y: 140,
            stage: node.stage || "gate",
            data_quality: "generic",
          },
          {
            id: "sub_main",
            type: "process",
            name: `${node.name} core`,
            x: 420,
            y: 140,
            stage: node.stage || "gate",
            data_quality: "generic",
          },
          {
            id: "sub_env",
            type: "environment",
            name: "Environment",
            x: 420,
            y: 330,
            stage: "gate",
            data_quality: "generic",
          },
        ];
    const subEdges =
      existing && Array.isArray(existing.edges)
        ? deepClone(existing.edges)
        : [
            {
              from: "sub_prep",
              to: "sub_main",
              flow: "intermediate_material",
              kind: "material",
              amount: 0,
              unit,
              source: "unset — enter a measured amount",
            },
          ];

    const fallbackExit =
      existing?.exit_node || subNodes.find((n) => n.type === "process")?.id || subNodes[0].id;

    this.subStack.push({
      parentDiagram: deepClone(this.diagram),
      parentNodeId: node.id,
      parentNodeName: node.name,
      parentUndoStack: this.undoStack,
      parentRedoStack: this.redoStack,
    });

    this.undoStack = [];
    this.redoStack = [];
    this.selection = { type: null, id: null };
    this.diagram = {
      project: {
        name: `${node.name} (Sub-Process)`,
        functional_unit: { node: fallbackExit, amount: node.reference_amount || 1, unit },
        method: this.diagram.project.method,
        scope: null,
        description: existing?.provider_meta?.name
          ? `Linked database process: ${existing.provider_meta.name}`
          : `Nested sub-process inside ${node.name}`,
      },
      nodes: subNodes,
      edges: subEdges,
      parameters: deepClone(this.diagram.parameters || []),
      _entryNode: existing?.entry_node || null,
      _exitNode: existing?.exit_node || null,
      _providerMeta: existing?.provider_meta ? deepClone(existing.provider_meta) : null,
    };
    this.persist();
    this.emit("diagram");
    return true;
  }

  exitSubDiagram() {
    if (!this.subStack.length || !this.diagram) return false;
    const frame = this.subStack.pop();
    const prevParent = deepClone(frame.parentDiagram);
    const parent = deepClone(frame.parentDiagram);
    const target = parent.nodes.find((n) => n.id === frame.parentNodeId);
    if (target) {
      target.sub_diagram = this._packSubDiagram(this.diagram);
    }
    if (Array.isArray(this.diagram.parameters)) {
      const existingNames = new Set((parent.parameters || []).map((p) => p.name));
      parent.parameters = [
        ...(parent.parameters || []),
        ...deepClone(this.diagram.parameters.filter((p) => !existingNames.has(p.name))),
      ];
    }
    this.undoStack = frame.parentUndoStack || [];
    this.undoStack.push(prevParent);
    if (this.undoStack.length > MAX_HISTORY) this.undoStack.shift();
    this.redoStack = [];
    this.selection = { type: "node", id: frame.parentNodeId };
    this.diagram = parent;
    this.calculation = null;
    this.persist();
    this.emit("diagram");
    return true;
  }

  loadSavedDiagram() {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw);
      return isValidDiagramShape(parsed) ? parsed : null;
    } catch {
      return null;
    }
  }

  loadBaselineFromStorage() {
    const raw = window.localStorage.getItem(BASELINE_KEY);
    if (!raw) return null;
    try {
      return JSON.parse(raw);
    } catch {
      return null;
    }
  }

  saveAsBaseline() {
    const active = this.getActiveDiagramForApi();
    if (!active) return;
    this.setBaseline(active);
  }

  setBaseline(diagram, { silent = false } = {}) {
    this.baseline = diagram ? deepClone(diagram) : null;
    if (this.baseline) {
      window.localStorage.setItem(BASELINE_KEY, JSON.stringify(this.baseline));
    } else {
      window.localStorage.removeItem(BASELINE_KEY);
    }
    if (!silent) this.emit("baseline");
  }

  setLibrary(library) {
    this.library = library;
    this.emit("library");
  }

  setRuntimeDefaults(defaults) {
    if (!defaults || typeof defaults !== "object") return;
    this.runtimeDefaults = { ...this.runtimeDefaults, ...defaults };
    this.emit("config");
  }

  applyRuntimeDefaultsToBlank(diagram) {
    if (!diagram || !diagram.project) return diagram;
    const defaults = this.runtimeDefaults;
    diagram.project.method = defaults.default_method || diagram.project.method;
    diagram.project.scope = defaults.default_scope || diagram.project.scope;
    if (diagram.project.functional_unit) {
      diagram.project.functional_unit.unit =
        defaults.default_unit || diagram.project.functional_unit.unit;
    }
    diagram.project.mass_balance_tolerance_pct =
      defaults.mass_balance_tolerance_pct ?? diagram.project.mass_balance_tolerance_pct;
    diagram.project.energy_balance_tolerance_pct =
      defaults.energy_balance_tolerance_pct ?? diagram.project.energy_balance_tolerance_pct;
    return diagram;
  }

  setDiagram(diagram, { recordHistory = false, resetResults = true, clearSubStack = true, persist = true } = {}) {
    if (clearSubStack) {
      this.subStack = [];
    }
    if (recordHistory && this.diagram) {
      this.undoStack.push(deepClone(this.diagram));
      if (this.undoStack.length > MAX_HISTORY) this.undoStack.shift();
      this.redoStack = [];
    }
    this.diagram = deepClone(diagram);
    if (resetResults) {
      this.calculation = null;
      this.comparison = null;
    }
    if (persist) this.persist();
    this.emit("diagram");
  }

  mutate(mutator, { recordHistory = true, reason = "diagram" } = {}) {
    if (!this.diagram) return;
    if (recordHistory) {
      this.undoStack.push(deepClone(this.diagram));
      if (this.undoStack.length > MAX_HISTORY) this.undoStack.shift();
      this.redoStack = [];
    }
    mutator(this.diagram);
    this.calculation = null;
    this.persist();
    this.emit(reason);
  }

  undo() {
    if (!this.undoStack.length || !this.diagram) return false;
    this.redoStack.push(deepClone(this.diagram));
    this.diagram = this.undoStack.pop();
    this.selection = { type: null, id: null };
    this.calculation = null;
    this.persist();
    this.emit("diagram");
    return true;
  }

  redo() {
    if (!this.redoStack.length || !this.diagram) return false;
    this.undoStack.push(deepClone(this.diagram));
    this.diagram = this.redoStack.pop();
    this.selection = { type: null, id: null };
    this.calculation = null;
    this.persist();
    this.emit("diagram");
    return true;
  }

  select(type, id) {
    this.selection = { type, id };
    this.emit("selection");
  }

  clearSelection() {
    this.selection = { type: null, id: null };
    this.emit("selection");
  }

  setConnectMode(enabled, fromNodeId = null) {
    this.connectMode = enabled;
    this.connectFromNodeId = fromNodeId;
    this.emit("connect");
  }

  setValidation(report) {
    this.validation = report;
    this.emit("validation");
  }

  setCalculation(response) {
    this.calculation = response;
    this.emit("calculation");
  }

  setViewMode(mode) {
    this.viewMode = mode;
    this.emit("view");
  }

  setResultsTab(tab) {
    this.resultsTab = tab;
    this.emit("view");
  }

  toggleHeatmap() {
    this.heatmapEnabled = !this.heatmapEnabled;
    this.emit("view");
  }

  toggleEmissions() {
    this.showEmissions = !this.showEmissions;
    this.emit("view");
  }

  cycleLabelMode() {
    const order = ["clean", "full", "minimal"];
    const next = order[(order.indexOf(this.labelMode) + 1) % order.length];
    this.labelMode = next;
    this.emit("view");
  }

  addNode({ type, name, x, y, width = null, height = null, stage = null, data_quality = "generic" }) {
    let createdId = null;
    this.mutate((draft) => {
      const existing = new Set(draft.nodes.map((n) => n.id));
      createdId = uniqueId(name || type, existing);
      draft.nodes.push({
        id: createdId,
        type,
        name,
        x: Math.round(x),
        y: Math.round(y),
        ...(width ? { width } : {}),
        ...(height ? { height } : {}),
        ...(stage ? { stage } : {}),
        data_quality,
      });
    });
    if (createdId) this.select("node", createdId);
    return createdId;
  }

  duplicateNode(nodeId) {
    let createdId = null;
    this.mutate((draft) => {
      const src = draft.nodes.find((n) => n.id === nodeId);
      if (!src) return;
      const existing = new Set(draft.nodes.map((n) => n.id));
      createdId = uniqueId(`${src.id}_copy`, existing);
      draft.nodes.push({
        ...deepClone(src),
        id: createdId,
        name: `${src.name} (copy)`,
        x: src.x + 36,
        y: src.y + 36,
      });
    });
    if (createdId) this.select("node", createdId);
  }

  deleteNode(nodeId) {
    this.mutate((draft) => {
      draft.nodes = draft.nodes.filter((n) => n.id !== nodeId);
      draft.edges = draft.edges.filter((e) => e.from !== nodeId && e.to !== nodeId);
      if (draft.project?.functional_unit?.node === nodeId) {
        const fallback =
          draft.nodes.find((n) => n.type === "product") ||
          draft.nodes.find((n) => n.type === "process");
        if (fallback) {
          draft.project.functional_unit.node = fallback.id;
        }
      }
    });
    if (this.selection.type === "node" && this.selection.id === nodeId) {
      this.clearSelection();
    }
  }

  addEdge({ from, to, flow, kind, amount, unit, source = "user entry" }) {
    let newIndex = -1;
    this.mutate((draft) => {
      draft.edges.push({ from, to, flow, kind, amount, unit, source });
      newIndex = draft.edges.length - 1;
    });
    if (newIndex >= 0) this.select("edge", newIndex);
    return newIndex;
  }

  deleteEdge(index) {
    this.mutate((draft) => {
      draft.edges.splice(index, 1);
    });
    if (this.selection.type === "edge") this.clearSelection();
  }
}

export const store = new ProjectStore();
