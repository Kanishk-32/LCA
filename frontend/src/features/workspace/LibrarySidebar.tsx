import { Database, Layers, Plus, RefreshCw } from "lucide-react";
import { useEffect, useMemo } from "react";
import {
  type LibraryProcessDef,
  type LibraryTabId,
  useWorkspaceStore,
} from "./workspaceStore";

const TYPE_COLORS: Record<string, string> = {
  source: "var(--material)",
  process: "var(--process)",
  transport: "var(--energy)",
  product: "var(--product)",
  environment: "var(--emission)",
  waste: "var(--credit, #b7e47b)",
  boundary: "var(--text-muted)",
};

const KIND_COLORS: Record<string, string> = {
  material: "var(--material)",
  energy: "var(--energy)",
  emission: "var(--emission)",
};

const DATA_STATUS_LABELS: Record<string, string> = {
  published: "Published source (verbatim)",
  derived: "Derived from literature",
  synthetic: "Synthetic demo",
  structural: "Structural scaffold",
};

function dataStatusLabel(raw?: string, fallback = ""): string {
  return DATA_STATUS_LABELS[String(raw || "").toLowerCase()] || fallback;
}

const STEP_GROUPS: Array<{
  id: string;
  label: string;
  match: (item: LibraryProcessDef) => boolean;
}> = [
  { id: "all", label: "All", match: () => true },
  { id: "inputs", label: "Inputs", match: (item) => item.node_type === "source" },
  { id: "transport", label: "Transport", match: (item) => item.node_type === "transport" },
  {
    id: "process",
    label: "Process",
    match: (item) =>
      item.node_type === "process" && item.default_stage !== "use" && item.default_stage !== "grave",
  },
  {
    id: "lifecycle",
    label: "Use / EoL",
    match: (item) => item.default_stage === "use" || item.default_stage === "grave",
  },
  {
    id: "outputs",
    label: "Outputs",
    match: (item) => ["product", "environment", "waste", "boundary"].includes(item.node_type),
  },
];

const FLOW_KINDS = [
  { id: "all", label: "All" },
  { id: "material", label: "Material" },
  { id: "energy", label: "Energy" },
  { id: "emission", label: "Emission" },
];

export function LibrarySidebar() {
  const library = useWorkspaceStore((s) => s.library);
  const diagram = useWorkspaceStore((s) => s.diagram);
  const selection = useWorkspaceStore((s) => s.selection);
  const apiOnline = useWorkspaceStore((s) => s.apiOnline);
  const libraryTab = useWorkspaceStore((s) => s.libraryTab);
  const stepFilter = useWorkspaceStore((s) => s.stepFilter);
  const flowFilter = useWorkspaceStore((s) => s.flowFilter);
  const queryRaw = useWorkspaceStore((s) => s.libraryQuery);
  const collapsedCategories = useWorkspaceStore((s) => s.collapsedCategories);

  const setLibraryTab = useWorkspaceStore((s) => s.setLibraryTab);
  const setStepFilter = useWorkspaceStore((s) => s.setStepFilter);
  const setFlowFilter = useWorkspaceStore((s) => s.setFlowFilter);
  const setLibraryQuery = useWorkspaceStore((s) => s.setLibraryQuery);
  const toggleCategory = useWorkspaceStore((s) => s.toggleCategory);

  useEffect(() => {
    const searchEl = document.getElementById("library-search") as HTMLInputElement | null;
    if (!searchEl) return;
    setLibraryQuery(searchEl.value || "");
    const onInput = () => setLibraryQuery(searchEl.value || "");
    searchEl.addEventListener("input", onInput);
    searchEl.addEventListener("search", onInput);
    return () => {
      searchEl.removeEventListener("input", onInput);
      searchEl.removeEventListener("search", onInput);
    };
  }, [setLibraryQuery]);

  const query = queryRaw.trim().toLowerCase();
  const bridge = window.__ECOLENS_WORKSPACE_BRIDGE__;
  const handlers = bridge?.libraryHandlers;

  const groupedProcesses = useMemo(() => {
    const chipObj = STEP_GROUPS.find((g) => g.id === stepFilter) || STEP_GROUPS[0];
    const filtered = (library.processes || []).filter((item) => {
      if (!chipObj.match(item)) return false;
      if (!query) return true;
      return (
        item.name.toLowerCase().includes(query) ||
        item.category.toLowerCase().includes(query) ||
        item.node_type.toLowerCase().includes(query) ||
        (item.description || "").toLowerCase().includes(query)
      );
    });
    const map = new Map<string, LibraryProcessDef[]>();
    for (const item of filtered) {
      if (!map.has(item.category)) map.set(item.category, []);
      map.get(item.category)!.push(item);
    }
    return Array.from(map.entries());
  }, [library.processes, stepFilter, query]);

  const filteredFlows = useMemo(() => {
    return (library.flows || []).filter((flow) => {
      if (flowFilter !== "all" && flow.kind !== flowFilter) return false;
      if (!query) return true;
      return (
        flow.name.toLowerCase().includes(query) ||
        flow.id.toLowerCase().includes(query) ||
        flow.kind.toLowerCase().includes(query) ||
        (flow.description || "").toLowerCase().includes(query)
      );
    });
  }, [library.flows, flowFilter, query]);

  const filteredBlueprints = useMemo(() => {
    return (library.blueprints || []).filter(
      (bp) =>
        !query ||
        bp.name.toLowerCase().includes(query) ||
        (bp.description || "").toLowerCase().includes(query),
    );
  }, [library.blueprints, query]);

  const filteredTemplates = useMemo(() => {
    return (library.templates || []).filter(
      (tmpl) =>
        !query ||
        tmpl.name.toLowerCase().includes(query) ||
        (tmpl.description || "").toLowerCase().includes(query),
    );
  }, [library.templates, query]);

  const stepCount = (library.processes || []).length;
  const flowCount = (library.flows || []).length;
  const structCount = (library.blueprints || []).length + (library.templates || []).length + 1;

  const edgeSelected =
    selection.type === "edge" && typeof selection.id === "number"
      ? diagram?.edges?.[selection.id] || null
      : null;
  const nodeSelected =
    selection.type === "node" && typeof selection.id === "string"
      ? diagram?.nodes?.find((n) => n.id === selection.id) || null
      : null;

  return (
    <>
      <div className="library-tabs" role="tablist" aria-label="Library sections">
        {(
          [
            ["steps", `Steps (${stepCount})`],
            ["flows", `Flows (${flowCount})`],
            ["structures", `Layouts (${structCount})`],
          ] as Array<[LibraryTabId, string]>
        ).map(([tabId, label]) => (
          <button
            key={tabId}
            className={`library-tab ${libraryTab === tabId ? "is-active" : ""}`}
            data-lib-tab={tabId}
            type="button"
            role="tab"
            aria-selected={libraryTab === tabId}
            onClick={() => setLibraryTab(tabId)}
          >
            {label}
          </button>
        ))}
      </div>

      {apiOnline === false && (
        <div className="library-offline-banner">
          <div>
            <strong>API Server Offline</strong>
            <div className="mt-0.5 text-[0.72rem] text-[var(--text-secondary)]">
              Start <span className="mono">.venv/bin/python api/index.py</span> for full flows,
              databases &amp; calculations.
            </div>
          </div>
          <button
            className="btn btn-sm btn-primary inline-flex items-center gap-1"
            data-retry-api="true"
            type="button"
            onClick={() => handlers?.onRetryApi?.()}
          >
            <RefreshCw className="h-3 w-3" />
            <span>Retry Connection</span>
          </button>
        </div>
      )}

      {libraryTab === "steps" && (
        <>
          <div className="library-chips" role="tablist" aria-label="Filter step types">
            {STEP_GROUPS.map((g) => (
              <button
                key={g.id}
                className={`library-chip ${stepFilter === g.id ? "is-active" : ""}`}
                data-step-filter={g.id}
                type="button"
                onClick={() => setStepFilter(g.id)}
              >
                {g.label}
              </button>
            ))}
          </div>
          <div className="library-hint">Drag or click any block to add it to your diagram.</div>
          {!groupedProcesses.length ? (
            <p className="library-empty">No building blocks match &quot;{query}&quot;.</p>
          ) : (
            groupedProcesses.map(([category, items]) => {
              const isCollapsed = !query && Boolean(collapsedCategories[category]);
              return (
                <div key={category} className="palette-group">
                  <button
                    className="palette-group-title is-collapsible"
                    data-toggle-cat={category}
                    type="button"
                    aria-expanded={!isCollapsed}
                    onClick={() => toggleCategory(category)}
                  >
                    <span>{category}</span>
                    <span className="palette-cat-meta">
                      {items.length} {isCollapsed ? "▸" : "▾"}
                    </span>
                  </button>
                  {!isCollapsed &&
                    items.map((item) => (
                      <div
                        key={item.id}
                        className="palette-item"
                        draggable
                        data-process-id={item.id}
                        title={item.description || item.name}
                        onDragStart={(event) => {
                          event.dataTransfer.setData("application/json", JSON.stringify(item));
                        }}
                        onClick={() => handlers?.onAddCenterNode?.(item)}
                      >
                        <div className="palette-item-meta">
                          <span
                            className="type-dot"
                            style={{ background: TYPE_COLORS[item.node_type] || "var(--process)" }}
                          />
                          <span className="palette-item-name">{item.name}</span>
                        </div>
                        <div className="palette-item-actions">
                          <span className="palette-unit-tag mono">{item.default_unit || ""}</span>
                          <button
                            className="btn btn-sm btn-ghost"
                            data-quick-add={item.id}
                            type="button"
                            title="Add step to canvas"
                            onClick={(e) => {
                              e.stopPropagation();
                              handlers?.onAddCenterNode?.(item);
                            }}
                          >
                            <Plus className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                </div>
              );
            })
          )}
        </>
      )}

      {libraryTab === "flows" && (
        <>
          <div className="library-chips" role="tablist" aria-label="Filter flow kinds">
            {FLOW_KINDS.map((k) => (
              <button
                key={k.id}
                className={`library-chip ${flowFilter === k.id ? "is-active" : ""}`}
                data-flow-filter={k.id}
                type="button"
                onClick={() => setFlowFilter(k.id)}
              >
                {k.label}
              </button>
            ))}
          </div>
          {edgeSelected ? (
            <div className="library-hint is-highlighted">
              Click any flow to apply to{" "}
              <strong>
                {edgeSelected.from} → {edgeSelected.to}
              </strong>
              .
            </div>
          ) : nodeSelected && !["environment", "waste", "boundary"].includes(nodeSelected.type) ? (
            <div className="library-hint">
              Select an arrow to swap flow, or click <strong>+</strong> to feed into{" "}
              <strong>{nodeSelected.name}</strong>.
            </div>
          ) : (
            <div className="library-hint">
              Click an arrow on canvas to swap its flow, or click <strong>+</strong> to add a
              connected source.
            </div>
          )}

          <div className="palette-group">
            <div className="palette-group-title">
              {filteredFlows.length > 80
                ? `Showing 80 of ${filteredFlows.length} flows (refine search)`
                : `${filteredFlows.length} flow${filteredFlows.length === 1 ? "" : "s"}`}
            </div>
            {!filteredFlows.length ? (
              <p className="library-empty">No flows match &quot;{query}&quot;.</p>
            ) : (
              filteredFlows.slice(0, 80).map((flow) => (
                <div
                  key={flow.id}
                  className="palette-item is-clickable"
                  data-flow-pick={flow.id}
                  title={flow.description || flow.name}
                  onClick={() => handlers?.onApplyOrAddFlow?.(flow, { applyOnly: true })}
                >
                  <div className="palette-item-meta">
                    <span
                      className="type-dot"
                      style={{ background: KIND_COLORS[flow.kind] || "var(--material)" }}
                    />
                    <span className="palette-item-name">{flow.name}</span>
                  </div>
                  <div className="palette-item-actions">
                    <span className="palette-unit-tag mono">{flow.default_unit || ""}</span>
                    {edgeSelected ? (
                      <span className="palette-action-tag">Apply</span>
                    ) : (
                      <button
                        className="btn btn-sm btn-ghost"
                        data-flow-add={flow.id}
                        type="button"
                        title="Add flow source to canvas"
                        onClick={(e) => {
                          e.stopPropagation();
                          handlers?.onApplyOrAddFlow?.(flow, { forceAdd: true });
                        }}
                      >
                        <Plus className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </>
      )}

      {libraryTab === "structures" && (
        <>
          <div className="library-hint">
            Switch structure anytime — press <strong>Undo</strong> (Ctrl/Cmd+Z) to revert.
          </div>
          <div className="palette-group">
            <div className="palette-group-title">Universal Starting Structures</div>
            {(!query || "blank empty custom project start".includes(query)) && (
              <button
                className="palette-item is-structure"
                data-load-blank="true"
                type="button"
                onClick={() => handlers?.onSelectBlank?.()}
              >
                <div className="palette-item-meta">
                  <span className="type-dot" style={{ background: "var(--text-muted)" }} />
                  <div style={{ minWidth: 0 }}>
                    <div className="palette-item-name">Blank Custom Project</div>
                    <div className="palette-item-sub">Minimal Process → Product canvas</div>
                  </div>
                </div>
                <span className="palette-action-tag">Start</span>
              </button>
            )}
            {filteredBlueprints.length ? (
              filteredBlueprints.map((bp) => (
                <button
                  key={bp.id}
                  className="palette-item is-structure"
                  data-load-blueprint={bp.id}
                  type="button"
                  title={bp.description || bp.name}
                  onClick={() => handlers?.onSelectBlueprint?.(bp.id)}
                >
                  <div className="palette-item-meta">
                    <span className="type-dot" style={{ background: "var(--brand)" }} />
                    <div style={{ minWidth: 0 }}>
                      <div className="palette-item-name">
                        {bp.name.replace(/\s+Structure$/i, "")}
                      </div>
                      <div className="palette-item-sub">
                        {bp.diagram?.nodes?.length || 0} steps ·{" "}
                        {bp.diagram?.project?.functional_unit?.unit || "unit"} FU ·{" "}
                        {dataStatusLabel(bp.data_status, "Structure")}
                      </div>
                    </div>
                  </div>
                  <span className="palette-action-tag">Use</span>
                </button>
              ))
            ) : query && !"blank empty custom project start".includes(query) ? (
              <p className="library-empty">No matching structures.</p>
            ) : null}
          </div>

          <div className="palette-group">
            <div className="palette-group-title">Worked Example Studies</div>
            {filteredTemplates.length ? (
              filteredTemplates.map((tmpl) => (
                <button
                  key={tmpl.id}
                  className="palette-item is-structure"
                  data-load-template={tmpl.id}
                  type="button"
                  title={tmpl.description || tmpl.name}
                  onClick={() => handlers?.onSelectTemplate?.(tmpl.id)}
                >
                  <div className="palette-item-meta">
                    <span className="type-dot" style={{ background: "var(--glow-amber)" }} />
                    <div style={{ minWidth: 0 }}>
                      <div className="palette-item-name">{tmpl.name}</div>
                      <div className="palette-item-sub">
                        {tmpl.diagram?.nodes?.length || 0} steps ·{" "}
                        {dataStatusLabel(tmpl.data_status, "Worked example")}
                      </div>
                    </div>
                  </div>
                  <span className="palette-action-tag">Load</span>
                </button>
              ))
            ) : (
              <p className="library-empty">No matching examples.</p>
            )}
          </div>
        </>
      )}

      <div className="mt-3.5 border-t border-[var(--border)] pt-2.5">
        <button
          className="library-db-cta"
          data-open-databases="true"
          type="button"
          onClick={() => handlers?.onOpenDatabases?.()}
        >
          <span className="inline-flex items-center gap-1.5">
            <Database className="h-3.5 w-3.5 text-[var(--accent)]" />
            <span>EcoSpold &amp; openLCA Explorer</span>
          </span>
          <span className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--accent)]">
            <Layers className="h-3 w-3" />
            Browse →
          </span>
        </button>
      </div>
    </>
  );
}
