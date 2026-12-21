import {
  Boxes,
  ChevronRight,
  Database,
  Droplets,
  Factory,
  Layers,
  LayoutTemplate,
  Mountain,
  MoveRight,
  PackageCheck,
  PackageOpen,
  Plus,
  Recycle,
  RefreshCw,
  Trash2,
  Truck,
  Wind,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  type LibraryFlowDef,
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

/** Flow library compartments, the groups listed under "Flow Library". */
type FlowGroupId = "material" | "energy" | "air" | "water" | "soil" | "waste" | "other";

const FLOW_GROUP_DEFS: Array<{
  id: FlowGroupId;
  label: string;
  color: string;
  icon: LucideIcon;
}> = [
  { id: "material", label: "Materials", color: "var(--material)", icon: Boxes },
  { id: "energy", label: "Energy carriers", color: "var(--energy)", icon: Zap },
  { id: "air", label: "Emissions to air", color: "var(--emission)", icon: Wind },
  { id: "water", label: "Emissions to water", color: "#38bdf8", icon: Droplets },
  { id: "soil", label: "Emissions to soil", color: "#c98b4b", icon: Mountain },
  { id: "waste", label: "Waste", color: "#a855f7", icon: Trash2 },
  { id: "other", label: "Other flows", color: "var(--text-muted)", icon: Layers },
];

/**
 * A flow is waste by name. FlowDefinition.kind has no "waste", so waste streams are
 * marked in the name rather than the kind.
 */
function isWasteNamed(flow: LibraryFlowDef): boolean {
  return /\bwaste\b/.test(`${flow.name} ${flow.id}`.toLowerCase());
}

/**
 * Elementary flow types, the legend listed under "Flow Types". A type is what the flow
 * *is* (its `kind`), so filtering by type always agrees with how the flow is applied.
 * Waste is the one name-based carve-out above.
 */
const FLOW_TYPE_DEFS: Array<{
  id: string;
  label: string;
  color: string;
  match: (flow: LibraryFlowDef) => boolean;
}> = [
  {
    id: "material",
    label: "Material flow",
    color: "var(--material)",
    match: (f) => f.kind === "material",
  },
  {
    id: "energy",
    label: "Energy flow",
    color: "var(--energy)",
    match: (f) => f.kind === "energy",
  },
  {
    id: "emission",
    label: "Emission (elementary)",
    color: "var(--emission)",
    match: (f) => f.kind === "emission",
  },
  { id: "waste", label: "Waste flow", color: "#a855f7", match: isWasteNamed },
];

const CATEGORY_ICONS: Array<[RegExp, LucideIcon]> = [
  [/transport|logistic/i, Truck],
  [/input|feedstock|energy/i, PackageOpen],
  [/use|end[- ]of[- ]life|eol|circular/i, Recycle],
  [/output|boundary/i, PackageCheck],
  [/core|operation|production|manufactur/i, Factory],
];

function categoryIcon(category: string): LucideIcon {
  for (const [re, icon] of CATEGORY_ICONS) if (re.test(category)) return icon;
  return Factory;
}

function categoryLabel(category: string): string {
  return category.replace(/^\d+\.\s*/, "");
}

/**
 * Which compartment a library flow belongs to. Emission names carry the receiving
 * medium ("CO2 (to air)"), which is what the Flow Library groups on.
 */
function flowGroupOf(flow: LibraryFlowDef): FlowGroupId {
  if (isWasteNamed(flow) || flow.kind === "waste") return "waste";
  if (flow.kind === "energy") return "energy";
  if (flow.kind === "material") return "material";
  const compartment = `${flow.name} ${flow.id}`.toLowerCase().match(/\bto\s+(air|water|soil)\b/);
  if (compartment) return compartment[1] as FlowGroupId;
  return "other";
}

function flowMatchesType(flow: LibraryFlowDef, typeId: string): boolean {
  if (!typeId || typeId === "all") return true;
  const def = FLOW_TYPE_DEFS.find((t) => t.id === typeId);
  return def ? def.match(flow) : true;
}

function flowMatchesQuery(flow: LibraryFlowDef, query: string): boolean {
  if (!query) return true;
  return `${flow.name} ${flow.id} ${flow.kind} ${flow.description || ""}`
    .toLowerCase()
    .includes(query);
}

function SectionHead({
  title,
  meta,
  icon: Icon,
  open,
  onToggle,
  divided,
}: {
  title: string;
  meta: string;
  icon: LucideIcon;
  open: boolean;
  onToggle: () => void;
  divided?: boolean;
}) {
  return (
    <button
      className={`group flex w-full items-center justify-between gap-2 py-2 text-left ${
        divided ? "border-t border-[var(--border)]" : ""
      }`}
      type="button"
      aria-expanded={open}
      onClick={onToggle}
    >
      <span className="flex min-w-0 items-center gap-1.5">
        <ChevronRight
          className={`h-3 w-3 shrink-0 text-[var(--text-muted)] transition-transform ${
            open ? "rotate-90" : ""
          }`}
        />
        <Icon className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
        <span className="truncate text-[0.72rem] font-bold tracking-[0.05em] text-[var(--text-secondary)] uppercase group-hover:text-[var(--text-primary)]">
          {title}
        </span>
      </span>
      <span className="shrink-0 text-[0.68rem] font-semibold text-[var(--text-muted)]">{meta}</span>
    </button>
  );
}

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

  const [collapsedSections, setCollapsedSections] = useState<Record<string, boolean>>({
    templates: true,
  });
  const [openFlowGroups, setOpenFlowGroups] = useState<Record<string, boolean>>({});
  const [templatesJump, setTemplatesJump] = useState(0);
  const templatesRef = useRef<HTMLDivElement | null>(null);

  const toggleSection = (id: string) =>
    setCollapsedSections((prev) => ({ ...prev, [id]: !prev[id] }));
  const toggleFlowGroup = (id: string) =>
    setOpenFlowGroups((prev) => ({ ...prev, [id]: !prev[id] }));

  // Bring the Templates section into view when the Layouts tab sends the user to it.
  useEffect(() => {
    if (!templatesJump) return;
    templatesRef.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  }, [templatesJump]);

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

  /** A search reveals every section, so matches are never hidden behind a collapsed one. */
  const isSectionOpen = (id: string) => Boolean(query) || !collapsedSections[id];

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

  /** Every flow grouped by compartment, honoring the active flow-type filter + search. */
  const flowGroups = useMemo(() => {
    const buckets = new Map<FlowGroupId, LibraryFlowDef[]>();
    for (const flow of library.flows || []) {
      if (!flowMatchesType(flow, flowFilter)) continue;
      if (!flowMatchesQuery(flow, query)) continue;
      const group = flowGroupOf(flow);
      if (!buckets.has(group)) buckets.set(group, []);
      buckets.get(group)!.push(flow);
    }
    return FLOW_GROUP_DEFS.filter((def) => buckets.has(def.id)).map((def) => ({
      ...def,
      flows: buckets.get(def.id)!,
    }));
  }, [library.flows, flowFilter, query]);

  /** Flows per type, for the Flow Types legend. Waste overlaps the other three by design. */
  const typeCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const def of FLOW_TYPE_DEFS) {
      counts[def.id] = (library.flows || []).filter(def.match).length;
    }
    return counts;
  }, [library.flows]);

  /** Flows matching the search alone, so "All (n)" ignores the type filter but not the query. */
  const searchFlowTotal = useMemo(
    () => (library.flows || []).filter((flow) => flowMatchesQuery(flow, query)).length,
    [library.flows, query],
  );

  const filteredTemplates = useMemo(() => {
    return (library.templates || []).filter(
      (tmpl) =>
        !query ||
        tmpl.name.toLowerCase().includes(query) ||
        (tmpl.description || "").toLowerCase().includes(query),
    );
  }, [library.templates, query]);

  const filteredBlueprints = useMemo(() => {
    return (library.blueprints || []).filter(
      (bp) =>
        !query ||
        bp.name.toLowerCase().includes(query) ||
        (bp.description || "").toLowerCase().includes(query),
    );
  }, [library.blueprints, query]);

  const activeFlowType = FLOW_TYPE_DEFS.find((t) => t.id === flowFilter);
  const flowTotal = (library.flows || []).length;
  const visibleFlowTotal = flowGroups.reduce((sum, group) => sum + group.flows.length, 0);
  const visibleProcessTotal = groupedProcesses.reduce((sum, [, items]) => sum + items.length, 0);

  const edgeSelected =
    selection.type === "edge" && typeof selection.id === "number"
      ? diagram?.edges?.[selection.id] || null
      : null;
  const nodeSelected =
    selection.type === "node" && typeof selection.id === "string"
      ? diagram?.nodes?.find((n) => n.id === selection.id) || null
      : null;

  const flowRow = (flow: LibraryFlowDef) => {
    const def = FLOW_GROUP_DEFS.find((g) => g.id === flowGroupOf(flow));
    const Icon = def?.icon || Layers;
    return (
      <div
        key={flow.id}
        className="palette-item is-clickable"
        data-flow-pick={flow.id}
        title={flow.description || flow.name}
        onClick={() => handlers?.onApplyOrAddFlow?.(flow, { applyOnly: true })}
      >
        <div className="palette-item-meta">
          <Icon className="h-3.5 w-3.5 shrink-0" style={{ color: def?.color }} />
          <span className="palette-item-name">{flow.name}</span>
        </div>
        <div className="palette-item-actions">
          <span className="palette-unit-tag mono">{flow.default_unit || ""}</span>
          {edgeSelected && <span className="palette-action-tag">Apply</span>}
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
        </div>
      </div>
    );
  };

  return (
    <>
      <div className="library-tabs" role="tablist" aria-label="Library sections">
        {(
          [
            ["steps", "Library"],
            ["flows", "Flows"],
            ["structures", "Layouts"],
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
          <SectionHead
            title="Process"
            meta={`${visibleProcessTotal} blocks`}
            icon={Factory}
            open={isSectionOpen("process")}
            onToggle={() => toggleSection("process")}
          />
          {isSectionOpen("process") && (
            <div className="mb-1">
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
              {!groupedProcesses.length ? (
                <p className="library-empty">No building blocks match &quot;{query}&quot;.</p>
              ) : (
                groupedProcesses.map(([category, items]) => {
                  const isCollapsed = !query && Boolean(collapsedCategories[category]);
                  const Icon = categoryIcon(category);
                  return (
                    <div key={category} className="palette-group">
                      <button
                        className="palette-group-title is-collapsible"
                        data-toggle-cat={category}
                        type="button"
                        aria-expanded={!isCollapsed}
                        onClick={() => toggleCategory(category)}
                      >
                        <span className="flex min-w-0 items-center gap-1.5">
                          <Icon className="h-3.5 w-3.5 shrink-0" />
                          <span className="truncate">{categoryLabel(category)}</span>
                        </span>
                        <span className="palette-cat-meta">
                          {items.length}
                          <ChevronRight
                            className={`ml-1 inline h-3 w-3 transition-transform ${
                              isCollapsed ? "" : "rotate-90"
                            }`}
                          />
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
                                style={{
                                  background: TYPE_COLORS[item.node_type] || "var(--process)",
                                }}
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
            </div>
          )}

          <SectionHead
            title="Flow Types"
            meta={`${flowTotal} flows`}
            icon={MoveRight}
            divided
            open={isSectionOpen("flowTypes")}
            onToggle={() => toggleSection("flowTypes")}
          />
          {isSectionOpen("flowTypes") && (
            <div className="mb-2 grid gap-1">
              {FLOW_TYPE_DEFS.map((type) => {
                const count = typeCounts[type.id] || 0;
                const isActive = flowFilter === type.id;
                return (
                  <button
                    key={type.id}
                    className={`flex w-full items-center justify-between gap-2 rounded-[var(--radius-sm)] border px-2 py-1.5 text-left transition-colors ${
                      isActive
                        ? "border-[var(--accent)] bg-[var(--brand-soft)]"
                        : "border-transparent hover:border-[var(--border)] hover:bg-[var(--bg-subtle)]"
                    }`}
                    type="button"
                    aria-pressed={isActive}
                    onClick={() => setFlowFilter(isActive ? "all" : type.id)}
                  >
                    <span className="flex min-w-0 items-center gap-1.5">
                      <MoveRight className="h-3.5 w-3.5 shrink-0" style={{ color: type.color }} />
                      <span className="truncate text-[0.82rem] font-semibold text-[var(--text-primary)]">
                        {type.label}
                      </span>
                    </span>
                    <span className="shrink-0 text-[0.68rem] font-semibold text-[var(--text-muted)]">
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>
          )}

          <SectionHead
            title="Flow Library"
            meta={activeFlowType ? `${visibleFlowTotal} of ${flowTotal}` : `${visibleFlowTotal} flows`}
            icon={Boxes}
            divided
            open={isSectionOpen("flowLibrary")}
            onToggle={() => toggleSection("flowLibrary")}
          />
          {isSectionOpen("flowLibrary") && (
            <div className="mb-1">
              <div className="library-hint">
                Click a flow to apply it to the selected arrow, <strong>+</strong> to add it as a
                source.
              </div>
              {!flowGroups.length ? (
                <p className="library-empty">No flows match &quot;{query}&quot;.</p>
              ) : (
                flowGroups.map((group) => {
                  const isOpen = Boolean(openFlowGroups[group.id]);
                  const Icon = group.icon;
                  return (
                    <div key={group.id} className="palette-group">
                      <button
                        className="palette-group-title is-collapsible"
                        type="button"
                        aria-expanded={isOpen}
                        onClick={() => toggleFlowGroup(group.id)}
                      >
                        <span className="flex min-w-0 items-center gap-1.5">
                          <Icon className="h-3.5 w-3.5 shrink-0" style={{ color: group.color }} />
                          <span className="truncate">{group.label}</span>
                        </span>
                        <span className="palette-cat-meta">
                          {group.flows.length}
                          <ChevronRight
                            className={`ml-1 inline h-3 w-3 transition-transform ${
                              isOpen ? "rotate-90" : ""
                            }`}
                          />
                        </span>
                      </button>
                      {isOpen && (
                        <div className="mt-1">
                          {group.flows.slice(0, 6).map(flowRow)}
                          {group.flows.length > 6 && (
                            <button
                              className="w-full rounded-[var(--radius-sm)] border border-dashed border-[var(--border)] px-2 py-1.5 text-[0.74rem] font-semibold text-[var(--brand)] hover:border-[var(--brand)] hover:bg-[var(--brand-soft)]"
                              type="button"
                              onClick={() => setLibraryTab("flows")}
                            >
                              All {group.flows.length} {group.label.toLowerCase()} →
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          )}

          <div ref={templatesRef}>
            <SectionHead
              title="Templates"
              meta={`${filteredTemplates.length} models`}
              icon={LayoutTemplate}
              divided
              open={isSectionOpen("templates")}
              onToggle={() => toggleSection("templates")}
            />
            {isSectionOpen("templates") && (
              <div className="mb-1">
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
                  <p className="library-empty">No matching templates.</p>
                )}
              </div>
            )}
          </div>
        </>
      )}

      {libraryTab === "flows" && (
        <>
          <div className="library-chips" role="tablist" aria-label="Filter flow types">
            <button
              className={`library-chip ${flowFilter === "all" ? "is-active" : ""}`}
              data-flow-filter="all"
              type="button"
              onClick={() => setFlowFilter("all")}
            >
              All ({searchFlowTotal})
            </button>
            {FLOW_TYPE_DEFS.map((type) => (
              <button
                key={type.id}
                className={`library-chip ${flowFilter === type.id ? "is-active" : ""}`}
                data-flow-filter={type.id}
                type="button"
                onClick={() => setFlowFilter(type.id)}
              >
                {type.label}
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

          {!flowGroups.length ? (
            <p className="library-empty">No flows match &quot;{query}&quot;.</p>
          ) : (
            flowGroups.map((group) => {
              const Icon = group.icon;
              return (
                <div key={group.id} className="palette-group">
                  <div className="palette-group-title flex items-center justify-between gap-2">
                    <span className="flex min-w-0 items-center gap-1.5">
                      <Icon className="h-3.5 w-3.5 shrink-0" style={{ color: group.color }} />
                      <span className="truncate">{group.label}</span>
                    </span>
                    <span className="palette-cat-meta">{group.flows.length}</span>
                  </div>
                  {group.flows.map(flowRow)}
                </div>
              );
            })
          )}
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
            <button
              className="w-full rounded-[var(--radius-sm)] border border-dashed border-[var(--border)] px-2 py-1.5 text-[0.74rem] font-semibold text-[var(--brand)] hover:border-[var(--brand)] hover:bg-[var(--brand-soft)]"
              type="button"
              onClick={() => {
                setCollapsedSections((prev) => ({ ...prev, templates: false }));
                setLibraryTab("steps");
                setTemplatesJump((n) => n + 1);
              }}
            >
              Worked example studies live under Templates →
            </button>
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
