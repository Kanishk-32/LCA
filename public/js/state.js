import { uniqueId } from "./utils.js?v=20261206";

const STORAGE_KEY = "ecolens_active_project_v1";
const BASELINE_KEY = "ecolens_baseline_project_v1";
const MAX_HISTORY = 50;

function deepClone(obj) {
  return JSON.parse(JSON.stringify(obj));
}

export function createBlankDiagram(defaultMethodId = "", defaultUnit = "kg") {
  return {
    project: {
      name: "New Product Footprint",
      functional_unit: { node: "product_1", amount: 1, unit: defaultUnit },
      method: defaultMethodId,
      description: "",
    },
    nodes: [
      { id: "process_1", type: "process", name: "Main process", x: 300, y: 160, data_quality: "site_specific" },
      { id: "product_1", type: "product", name: "Final product", x: 600, y: 160, data_quality: "site_specific" },
      { id: "env", type: "environment", name: "Environment", x: 300, y: 360, data_quality: "generic" },
    ],
    edges: [
      {
        from: "process_1",
        to: "product_1",
        flow: "product",
        kind: "material",
        amount: 1,
        unit: defaultUnit,
        source: "user entry",
      },
    ],
  };
}

class ProjectStore {
  constructor() {
    this.diagram = null;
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
    if (this.diagram) {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(this.diagram));
    }
  }

  loadSavedDiagram() {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw);
      if (
        !parsed ||
        typeof parsed !== "object" ||
        !parsed.project?.functional_unit?.node ||
        !Array.isArray(parsed.nodes) ||
        !Array.isArray(parsed.edges)
      ) {
        return null;
      }
      return parsed;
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
    if (!this.diagram) return;
    this.baseline = deepClone(this.diagram);
    window.localStorage.setItem(BASELINE_KEY, JSON.stringify(this.baseline));
    this.emit("baseline");
  }

  setLibrary(library) {
    this.library = library;
    this.emit("library");
  }

  setDiagram(diagram, { recordHistory = false, resetResults = true } = {}) {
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
    this.persist();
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
