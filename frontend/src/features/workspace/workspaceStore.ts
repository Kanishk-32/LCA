import { create } from "zustand";
import type { ProjectDiagram } from "../../api/types";

export interface LibraryProcessDef {
  id: string;
  name: string;
  category: string;
  node_type: string;
  default_unit?: string;
  default_stage?: string;
  description?: string;
}

export interface LibraryFlowDef {
  id: string;
  name: string;
  kind: string;
  default_unit?: string;
  description?: string;
}

export interface LibraryBlueprintDef {
  id: string;
  name: string;
  description?: string;
  data_status?: string;
  diagram: ProjectDiagram;
}

export interface LibraryTemplateDef {
  id: string;
  name: string;
  description?: string;
  data_status?: string;
  diagram: ProjectDiagram;
}

export interface LibraryMethodDef {
  id: string;
  name: string;
  unit: string;
}

export interface LibraryScopeDef {
  id: string;
  name: string;
}

export interface LibraryGridRegionDef {
  region: string;
  co2_per_mwh: number;
}

export interface LibraryUnitDef {
  symbol: string;
  name: string;
}

export interface WorkspaceLibraryData {
  processes: LibraryProcessDef[];
  flows: LibraryFlowDef[];
  blueprints: LibraryBlueprintDef[];
  templates: LibraryTemplateDef[];
  methods: LibraryMethodDef[];
  scopes: LibraryScopeDef[];
  gridRegions: LibraryGridRegionDef[];
  units: LibraryUnitDef[];
}

export interface WorkspaceSelection {
  type: "node" | "edge" | "edge_group" | null;
  id: string | number | null;
}

export interface WorkspaceSnapshot {
  diagram: ProjectDiagram | null;
  selection: WorkspaceSelection;
  library: WorkspaceLibraryData;
  apiOnline: boolean;
  runtimeDefaults: Record<string, unknown>;
  calculation?: Record<string, unknown> | null;
  validation?: Record<string, unknown> | null;
}

export interface LibraryHandlersBridge {
  onAddCenterNode?: (item: LibraryProcessDef) => void;
  onApplyOrAddFlow?: (flow: LibraryFlowDef, opts: { applyOnly?: boolean; forceAdd?: boolean }) => void;
  onSelectBlank?: () => void;
  onSelectBlueprint?: (id: string) => void;
  onSelectTemplate?: (id: string) => void;
  onOpenDatabases?: () => void;
  onRetryApi?: () => void;
}

export interface PropertiesHandlersBridge {
  onEnterSubDiagram?: (nodeId: string) => void;
}

export interface WorkspaceBridge {
  mutate: (fn: (draft: ProjectDiagram) => void) => void;
  select: (type: WorkspaceSelection["type"], id: WorkspaceSelection["id"]) => void;
  setConnectMode: (enabled: boolean, fromNodeId: string | null) => void;
  deleteNode: (nodeId: string) => void;
  deleteEdge: (edgeIndex: number) => void;
  notifyToast: (message: string) => void;
  libraryHandlers: LibraryHandlersBridge;
  propertiesHandlers: PropertiesHandlersBridge;
}

export type LibraryTabId = "steps" | "flows" | "structures";

interface WorkspaceStoreState {
  diagram: ProjectDiagram | null;
  selection: WorkspaceSelection;
  library: WorkspaceLibraryData;
  apiOnline: boolean;
  runtimeDefaults: Record<string, unknown>;
  calculation: Record<string, unknown> | null;
  validation: Record<string, unknown> | null;
  syncSeq: number;

  libraryTab: LibraryTabId;
  stepFilter: string;
  flowFilter: string;
  libraryQuery: string;
  collapsedCategories: Record<string, boolean>;

  syncSnapshot: (snap: WorkspaceSnapshot) => void;
  setLibraryTab: (tab: LibraryTabId) => void;
  setStepFilter: (filter: string) => void;
  setFlowFilter: (filter: string) => void;
  setLibraryQuery: (query: string) => void;
  toggleCategory: (cat: string) => void;
}

const EMPTY_LIB: WorkspaceLibraryData = {
  processes: [],
  flows: [],
  blueprints: [],
  templates: [],
  methods: [],
  scopes: [],
  gridRegions: [],
  units: [],
};

export const useWorkspaceStore = create<WorkspaceStoreState>((set) => ({
  diagram: null,
  selection: { type: null, id: null },
  library: EMPTY_LIB,
  apiOnline: true,
  runtimeDefaults: {},
  calculation: null,
  validation: null,
  syncSeq: 0,

  libraryTab: "steps",
  stepFilter: "all",
  flowFilter: "all",
  libraryQuery: "",
  collapsedCategories: {},

  syncSnapshot(snap) {
    set((prev) => ({
      diagram: snap.diagram,
      selection: snap.selection || { type: null, id: null },
      library: snap.library || EMPTY_LIB,
      apiOnline: snap.apiOnline,
      runtimeDefaults: snap.runtimeDefaults || {},
      calculation: snap.calculation !== undefined ? snap.calculation : prev.calculation,
      validation: snap.validation !== undefined ? snap.validation : prev.validation,
      syncSeq: prev.syncSeq + 1,
    }));
  },
  setLibraryTab(tab) {
    set({ libraryTab: tab });
  },
  setStepFilter(stepFilter) {
    set({ stepFilter });
  },
  setFlowFilter(flowFilter) {
    set({ flowFilter });
  },
  setLibraryQuery(libraryQuery) {
    set({ libraryQuery });
  },
  toggleCategory(cat) {
    set((prev) => ({
      collapsedCategories: {
        ...prev.collapsedCategories,
        [cat]: !prev.collapsedCategories[cat],
      },
    }));
  },
}));

declare global {
  interface Window {
    __ECOLENS_WORKSPACE_BRIDGE__?: WorkspaceBridge;
    __ECOLENS_SIDEBARS_CTRL__?: {
      sync: (snap: WorkspaceSnapshot) => void;
      setLibraryTab: (tab: LibraryTabId) => void;
      getLibraryTab: () => LibraryTabId;
    };
    __ECOLENS_PENDING_SIDEBARS__?: WorkspaceSnapshot;
  }
}
