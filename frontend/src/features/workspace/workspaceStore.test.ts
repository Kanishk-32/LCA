import { beforeEach, describe, expect, it } from "vitest";

import { useWorkspaceStore } from "./workspaceStore";

const EMPTY_LIB = {
  processes: [],
  flows: [],
  blueprints: [],
  templates: [],
  methods: [],
  scopes: [],
  gridRegions: [],
  units: [],
};

function snapshot(overrides: Record<string, unknown> = {}) {
  return {
    diagram: null,
    selection: { type: null, id: null },
    library: EMPTY_LIB,
    apiOnline: true,
    runtimeDefaults: {},
    calculation: null,
    validation: null,
    ...overrides,
  } as Parameters<ReturnType<typeof useWorkspaceStore.getState>["syncSnapshot"]>[0];
}

describe("workspaceStore", () => {
  beforeEach(() => {
    useWorkspaceStore.setState({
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
    });
  });

  it("adopts a snapshot and bumps the sync sequence", () => {
    const store = useWorkspaceStore.getState();
    store.syncSnapshot(snapshot({ apiOnline: false }));
    expect(useWorkspaceStore.getState().apiOnline).toBe(false);
    expect(useWorkspaceStore.getState().syncSeq).toBe(1);
    useWorkspaceStore.getState().syncSnapshot(snapshot());
    expect(useWorkspaceStore.getState().syncSeq).toBe(2);
  });

  it("falls back to an empty selection and library when a snapshot omits them", () => {
    useWorkspaceStore.getState().syncSnapshot(
      snapshot({ selection: undefined, library: undefined }),
    );
    const state = useWorkspaceStore.getState();
    expect(state.selection).toEqual({ type: null, id: null });
    expect(state.library.processes).toEqual([]);
  });

  it("keeps the previous calculation when the snapshot leaves it undefined", () => {
    const calc = { result: { solution: { total_impact: 1 } } };
    useWorkspaceStore.getState().syncSnapshot(snapshot({ calculation: calc }));
    useWorkspaceStore.getState().syncSnapshot(snapshot({ calculation: undefined }));
    expect(useWorkspaceStore.getState().calculation).toEqual(calc);
  });

  it("clears the calculation when the snapshot sets it to null", () => {
    useWorkspaceStore.getState().syncSnapshot(snapshot({ calculation: { a: 1 } }));
    useWorkspaceStore.getState().syncSnapshot(snapshot({ calculation: null }));
    expect(useWorkspaceStore.getState().calculation).toBeNull();
  });

  it("remembers the last library tab and filters", () => {
    const store = useWorkspaceStore.getState();
    store.setLibraryTab("flows");
    store.setFlowFilter("emission");
    store.setStepFilter("inputs");
    store.setLibraryQuery("urea");
    const state = useWorkspaceStore.getState();
    expect(state.libraryTab).toBe("flows");
    expect(state.flowFilter).toBe("emission");
    expect(state.stepFilter).toBe("inputs");
    expect(state.libraryQuery).toBe("urea");
  });

  it("toggles a category open and closed independently of the others", () => {
    const store = useWorkspaceStore.getState();
    store.toggleCategory("processes");
    expect(useWorkspaceStore.getState().collapsedCategories.processes).toBe(true);
    store.toggleCategory("utilities");
    expect(useWorkspaceStore.getState().collapsedCategories).toEqual({
      processes: true,
      utilities: true,
    });
    useWorkspaceStore.getState().toggleCategory("processes");
    expect(useWorkspaceStore.getState().collapsedCategories.processes).toBe(false);
  });
});
