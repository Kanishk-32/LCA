import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  FileSpreadsheet,
  Flame,
  GitBranch,
  Layers,
  Recycle,
  Scale,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Badge, Button, Card } from "../../design-system";
import { diagramScreeningSummary, projectDataStatusInfo } from "../../lib/dataStatus";
import { HotspotRechart, MultiCategoryRechart, ScopeRechart } from "./ResultsCharts";
import type {
  BoxContribution,
  ResultsSyncPayload,
  ResultsTabId,
} from "./resultsTypes";

const RESULTS_TABS: Array<{ id: ResultsTabId; label: string; icon: typeof BarChart3 }> = [
  { id: "hotspots", label: "Hotspots & Impact", icon: BarChart3 },
  { id: "sankey", label: "Flow Sankey", icon: GitBranch },
  { id: "explain", label: "Equations & Matrix", icon: Scale },
  { id: "level2", label: "Monte Carlo & Sensitivity", icon: SlidersHorizontal },
  { id: "compare", label: "Compare", icon: Layers },
  { id: "report", label: "Report & Export", icon: FileSpreadsheet },
];

function fmtNum(val: unknown): string {
  const num = Number(val);
  if (!Number.isFinite(num)) return "0";
  const abs = Math.abs(num);
  if (abs === 0) return "0";
  if (abs >= 1000) return num.toLocaleString(undefined, { maximumFractionDigits: 1 });
  if (abs >= 1) return num.toLocaleString(undefined, { maximumFractionDigits: 3 });
  return num.toPrecision(3);
}

function scopeSuffix(box: BoxContribution): string {
  if (box.ghg_scope === "scope_2") return " • Scope 2";
  if (box.ghg_scope === "scope_3") return " • Scope 3";
  if (box.ghg_scope === "scope_1") return " • Scope 1";
  return "";
}

export function ResultsOverlay() {
  const reduced = Boolean(useReducedMotion());
  const [state, setState] = useState<ResultsSyncPayload | null>(null);
  const [syncSeq, setSyncSeq] = useState(0);
  const [chartMode, setChartMode] = useState<"bar" | "waterfall">("bar");
  const [flowQuery, setFlowQuery] = useState("");
  const legacyHostRef = useRef<HTMLDivElement | null>(null);

  useLayoutEffect(() => {
    window.__ECOLENS_RESULTS_CTRL__ = {
      sync(payload: ResultsSyncPayload) {
        setState(payload);
        setSyncSeq((n) => n + 1);
      },
    };
    const pending = (window as unknown as { __ECOLENS_PENDING_RESULTS__?: ResultsSyncPayload })
      .__ECOLENS_PENDING_RESULTS__;
    if (pending) {
      delete (window as unknown as { __ECOLENS_PENDING_RESULTS__?: unknown })
        .__ECOLENS_PENDING_RESULTS__;
      setState(pending);
      setSyncSeq((n) => n + 1);
    }
    return () => {
      delete window.__ECOLENS_RESULTS_CTRL__;
    };
  }, []);

  const bridge = window.__ECOLENS_RESULTS_BRIDGE__;
  const showResults = state?.viewMode === "results";
  const activeTab: ResultsTabId = state?.resultsTab || "hotspots";
  const calc = state?.calculation || null;
  const activeDiag = state?.diagram || null;

  const isLegacySubTab =
    activeTab === "sankey" ||
    activeTab === "explain" ||
    activeTab === "level2" ||
    activeTab === "compare" ||
    activeTab === "report";
  const showEmptyCalcState = !calc && (activeTab === "hotspots" || activeTab === "sankey");

  useEffect(() => {
    if (!showResults || showEmptyCalcState || !isLegacySubTab) return;
    const host = legacyHostRef.current;
    if (!host || !bridge) return;
    bridge.renderLegacySubTab(activeTab, host);
  }, [showResults, showEmptyCalcState, isLegacySubTab, activeTab, syncSeq, bridge]);

  const filteredFlows = useMemo(() => {
    const flows = calc?.result?.contributions?.by_flow || [];
    const q = flowQuery.trim().toLowerCase();
    if (!q) return flows;
    return flows.filter(
      (f) =>
        f.flow.toLowerCase().includes(q) ||
        f.source_node.toLowerCase().includes(q) ||
        f.target_node.toLowerCase().includes(q),
    );
  }, [calc, flowQuery]);

  if (!showResults) {
    return null;
  }

  const res = calc?.result;
  const sol = res?.solution;
  const fuAmt =
    res?.functional_unit_amount ?? activeDiag?.project?.functional_unit?.amount ?? 1;
  const fuUnit =
    res?.functional_unit_unit ?? activeDiag?.project?.functional_unit?.unit ?? "unit";
  const perUnit = res?.impact_per_unit ?? (sol && fuAmt > 0 ? sol.total_impact / fuAmt : 0);
  const sitePct = Number(res?.site_specific_share_pct ?? 0);
  const boxes = res?.contributions?.by_box || [];
  const topBox = boxes[0];
  const unchar = sol?.uncharacterized_flows || [];
  const calcWarnings = res?.warnings || [];
  const creditedSteps = sol?.credited_steps || [];
  const scopes = res?.climate_scopes || res?.scope_breakdown;
  const categories = res?.category_impacts || [];
  const nw = res?.normalization_weighting;
  const projectStatus = projectDataStatusInfo(activeDiag);
  const screening = diagramScreeningSummary(activeDiag);
  const maxBoxAbs = Math.max(1e-9, ...boxes.map((b) => Math.abs(b.impact)));

  return (
    <motion.div
      className="results-enter mx-auto flex w-full max-w-6xl flex-col gap-5 pb-12"
      initial={reduced ? false : { opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
    >
      {/* Top Executive Header */}
      <Card elevated className="relative overflow-hidden">
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-[260px] flex-1 space-y-2">
              {calc && sol ? (
                <>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="lime">{sol.method_name}</Badge>
                    <Badge tone="neutral">
                      FU: {fuAmt} {fuUnit}
                    </Badge>
                    {projectStatus ? (
                      <span title={projectStatus.detail}>
                        <Badge tone={projectStatus.tone}>{projectStatus.label}</Badge>
                      </span>
                    ) : null}
                    {activeDiag?.project?.name ? (
                      <span className="text-xs font-medium text-[var(--text-secondary)]">
                        {activeDiag.project.name}
                      </span>
                    ) : null}
                  </div>
                  <h2 className="m-0 flex flex-wrap items-baseline gap-2.5 text-2xl font-bold tracking-tight text-[var(--text-primary)] sm:text-3xl">
                    <span>Total Result: {fmtNum(sol.total_impact)}</span>
                    <span className="text-base font-medium text-[var(--text-secondary)]">
                      {sol.impact_unit}
                    </span>
                  </h2>
                  {calc.data_notice ? (
                    <p className="m-0 text-xs leading-relaxed text-[var(--text-secondary)]">
                      {calc.data_notice}
                    </p>
                  ) : null}
                  {screening.screening > 0 ? (
                    <div
                      id="screening-grade-banner"
                      className="inline-flex flex-wrap items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-medium"
                      style={{
                        border: "1px solid rgba(217, 119, 6, 0.42)",
                        background: "rgba(217, 119, 6, 0.11)",
                        color: "var(--warn)",
                      }}
                      title="Values marked as assumptions or placeholders: usable for screening and option comparison, not for a certified or published claim."
                    >
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      <span>
                        Screening-grade result: {screening.screening} of {screening.total} exchange
                        {screening.total === 1 ? "" : "s"} rest on assumptions
                        {screening.flows.length
                          ? ` (${screening.flows.slice(0, 4).join(", ")}${
                              screening.flows.length > 4 ? ", ..." : ""
                            })`
                          : ""}
                        .
                      </span>
                    </div>
                  ) : null}
                  {creditedSteps.length > 0 ? (
                    <div
                      className="inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-medium"
                      style={{
                        border: "1px solid rgba(16, 185, 129, 0.38)",
                        background: "rgba(16, 185, 129, 0.12)",
                        color: "var(--ok)",
                      }}
                    >
                      <Recycle className="h-3.5 w-3.5 shrink-0" />
                      <span>
                        Substitution / recycling credits active (negative scaling):{" "}
                        {creditedSteps.join(", ")}
                      </span>
                    </div>
                  ) : null}
                  {calcWarnings.length > 0 ? (
                    <div
                      className="mt-1 space-y-1 rounded-xl px-3.5 py-2.5 text-xs font-medium"
                      style={{
                        border: "1px solid rgba(217, 119, 6, 0.42)",
                        background: "rgba(217, 119, 6, 0.11)",
                        color: "var(--warn)",
                      }}
                    >
                      {calcWarnings.map((w, idx) => (
                        <div key={`${idx}-${w.slice(0, 20)}`} className="flex items-start gap-2">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                          <span>{w.startsWith("⚠") ? w : `⚠ ${w}`}</span>
                        </div>
                      ))}
                    </div>
                  ) : unchar.length > 0 ? (
                    <div className="text-xs text-[var(--text-muted)]">
                      Uncharacterized in {sol.method_id}: {unchar.slice(0, 6).join(", ")}
                      {unchar.length > 6 ? ` (+${unchar.length - 6} more)` : ""}
                    </div>
                  ) : null}
                </>
              ) : (
                <>
                  <Badge tone="neutral">Analysis Workspace</Badge>
                  <h2 className="m-0 text-2xl font-bold text-[var(--text-primary)]">
                    Analysis &amp; Reports
                  </h2>
                  <p className="m-0 text-sm text-[var(--text-secondary)]">
                    Run Calculate or open Compare / Equations / Report to inspect your system.
                  </p>
                </>
              )}
            </div>

            <div className="no-print flex flex-wrap items-center gap-2">
              {calc ? (
                <Button
                  id="btn-view-heatmap"
                  size="sm"
                  variant="secondary"
                  onClick={() => bridge?.toggleHeatmap()}
                >
                  <Flame className="h-3.5 w-3.5 text-amber-400" />
                  <span>View Heat-Colored Diagram</span>
                </Button>
              ) : null}
              <Button
                id="btn-back-to-canvas"
                size="sm"
                variant="secondary"
                onClick={() => bridge?.backToCanvas()}
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                <span>Back to Flow Canvas</span>
              </Button>
            </div>
          </div>

          {calc && sol ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)] p-3.5">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Total Footprint
                </div>
                <div className="mt-1 font-mono text-lg font-bold text-[var(--text-primary)]">
                  {fmtNum(sol.total_impact)}{" "}
                  <span className="text-xs font-normal text-[var(--text-secondary)]">
                    {sol.impact_unit}
                  </span>
                </div>
              </div>
              <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)] p-3.5">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Intensity per {fuUnit}
                </div>
                <div className="mt-1 font-mono text-lg font-bold text-[var(--text-primary)]">
                  {fmtNum(perUnit)}{" "}
                  <span className="text-xs font-normal text-[var(--text-secondary)]">
                    {sol.impact_unit}
                  </span>
                </div>
              </div>
              <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)] p-3.5">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Top Hotspot
                </div>
                <div className="mt-1 truncate text-sm font-semibold text-[var(--text-primary)]">
                  {topBox
                    ? `${topBox.node_name} (${Number(topBox.share_pct ?? 0).toFixed(1)}%)`
                    : "—"}
                </div>
              </div>
              <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)] p-3.5">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Site-Specific Share
                </div>
                <div className="mt-1 font-mono text-lg font-bold text-[var(--accent)]">
                  {sitePct.toFixed(0)}%
                </div>
              </div>
            </div>
          ) : null}
        </div>
      </Card>

      {/* Navigation Tabs */}
      <div className="results-tabs no-print flex flex-wrap gap-1.5 rounded-2xl border border-[var(--border)] bg-[var(--bg-surface)] p-1.5">
        {RESULTS_TABS.map((t) => {
          const Icon = t.icon;
          const isActive = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              data-res-tab={t.id}
              aria-pressed={isActive}
              onClick={() => bridge?.setResultsTab(t.id)}
              className={`relative inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-transparent bg-transparent px-3.5 py-2 text-xs font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                isActive
                  ? "text-[var(--text-primary)]"
                  : "text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
              }`}
            >
              {isActive && (
                <motion.span
                  layoutId="results-tab-indicator"
                  className="absolute inset-0 rounded-xl border border-[var(--border-strong)] bg-[var(--brand-soft)]"
                  transition={{ duration: reduced ? 0 : 0.2, ease: [0.22, 1, 0.36, 1] }}
                />
              )}
              <Icon className="relative h-3.5 w-3.5" />
              <span className="relative">{t.label}</span>
            </button>
          );
        })}
      </div>

      {/* Main Tab Body */}
      <div id="results-tab-body" className="grid gap-4">
        {showEmptyCalcState ? (
          <Card className="flex flex-col items-start gap-3 p-6">
            <div className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
              <Activity className="h-4 w-4 text-[var(--accent)]" />
              <span>No calculation results yet.</span>
            </div>
            <p className="m-0 text-sm text-[var(--text-secondary)]">
              Run Calculate to solve the technosphere matrix, compute Scope 1/2/3 shares, and
              visualize flow hotspots.
            </p>
            <Button
              id="btn-calc-from-empty"
              size="sm"
              variant="primary"
              onClick={() => bridge?.runCalculate()}
            >
              Calculate Now
            </Button>
          </Card>
        ) : isLegacySubTab ? (
          <div ref={legacyHostRef} className="grid gap-4" />
        ) : calc && sol ? (
          <>
            {/* Multi-Category LCIA Profile */}
            {(categories.length > 1 || nw?.active) && (
              <Card className="grid gap-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="panel-title">Multi-Category Impact Profile</div>
                    <p className="m-0 mt-0.5 text-xs text-[var(--text-secondary)]">
                      Normalized and unweighted LCIA category footprints across {categories.length}{" "}
                      indicators
                    </p>
                  </div>
                  {nw?.active && nw.total_weighted_score != null ? (
                    <Badge tone="lime">TNEB: {fmtNum(nw.total_weighted_score)}</Badge>
                  ) : null}
                </div>

                <MultiCategoryRechart categories={categories} />

                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                  {categories.map((cat) => (
                    <div
                      key={`${cat.method_name}-${cat.category}`}
                      className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)] p-3"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold capitalize text-[var(--text-primary)]">
                          {cat.category.replace(/_/g, " ")}
                        </span>
                        {cat.group_label ? (
                          <span className="rounded-full border border-[var(--border)] px-2 py-0.5 text-[10px] text-[var(--text-secondary)]">
                            {cat.group_label}
                          </span>
                        ) : null}
                      </div>
                      <div className="mt-1.5 font-mono text-sm font-bold text-[var(--text-primary)]">
                        {fmtNum(cat.total_impact)}{" "}
                        <span className="text-xs font-normal text-[var(--text-secondary)]">
                          {cat.impact_unit}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                        {cat.method_name}
                      </div>
                      {cat.normalized_impact != null ? (
                        <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
                          NEB: <strong className="mono">{fmtNum(cat.normalized_impact)}</strong>
                          {cat.weighted_score != null
                            ? ` · Wt(${fmtNum(cat.weight_factor)}): ${fmtNum(cat.weighted_score)}`
                            : ""}
                        </div>
                      ) : cat.weighted_score != null ? (
                        <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
                          Weighted ({fmtNum(cat.weight_factor)}):{" "}
                          <strong className="mono">{fmtNum(cat.weighted_score)}</strong>
                        </div>
                      ) : null}
                    </div>
                  ))}
                </div>
              </Card>
            )}

            {/* GHG Scope 1 / 2 / 3 Breakdown */}
            {scopes && (
              <Card className="grid gap-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="panel-title">
                    Scope 1 / Scope 2 / Scope 3 Breakdown ({scopes.impact_unit})
                  </div>
                  <div className="mono text-xs text-[var(--text-secondary)]">
                    Operational (Scope 1 + 2):{" "}
                    <strong className="text-[var(--text-primary)]">
                      {fmtNum(scopes.scope_1_2_impact)} {scopes.impact_unit}
                    </strong>{" "}
                    ({Number(scopes.scope_1_2_share_pct ?? 0).toFixed(1)}%)
                  </div>
                </div>

                <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-[var(--bg-muted)]">
                  <div
                    style={{
                      width: `${Math.max(0, Math.min(100, Number(scopes.scope_1_share_pct ?? 0)))}%`,
                      background: "#1e7550",
                    }}
                  />
                  <div
                    style={{
                      width: `${Math.max(0, Math.min(100, Number(scopes.scope_2_share_pct ?? 0)))}%`,
                      background: "#b7e47b",
                    }}
                  />
                  <div
                    style={{
                      width: `${Math.max(0, Math.min(100, Number(scopes.scope_3_share_pct ?? 0)))}%`,
                      background: "#5bb2d6",
                    }}
                  />
                </div>

                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)] p-3.5">
                    <div className="text-xs font-semibold text-[var(--material)]">
                      Scope 1 • Direct On-Site
                    </div>
                    <div className="mt-1 font-mono text-base font-bold text-[var(--text-primary)]">
                      {fmtNum(scopes.scope_1_impact)}{" "}
                      <span className="text-xs font-normal text-[var(--text-secondary)]">
                        {scopes.impact_unit}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-[var(--text-muted)]">
                      {Number(scopes.scope_1_share_pct ?? 0).toFixed(1)}% of total footprint
                    </div>
                  </div>
                  <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)] p-3.5">
                    <div className="text-xs font-semibold text-[var(--accent)]">
                      Scope 2 • Purchased Energy
                    </div>
                    <div className="mt-1 font-mono text-base font-bold text-[var(--text-primary)]">
                      {fmtNum(scopes.scope_2_impact)}{" "}
                      <span className="text-xs font-normal text-[var(--text-secondary)]">
                        {scopes.impact_unit}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-[var(--text-muted)]">
                      {Number(scopes.scope_2_share_pct ?? 0).toFixed(1)}% of total footprint
                    </div>
                  </div>
                  <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)] p-3.5">
                    <div className="text-xs font-semibold text-sky-400">
                      Scope 3 • Value Chain
                    </div>
                    <div className="mt-1 font-mono text-base font-bold text-[var(--text-primary)]">
                      {fmtNum(scopes.scope_3_impact)}{" "}
                      <span className="text-xs font-normal text-[var(--text-secondary)]">
                        {scopes.impact_unit}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-[var(--text-muted)]">
                      {Number(scopes.scope_3_share_pct ?? 0).toFixed(1)}% • Up:{" "}
                      {fmtNum(scopes.scope_3_upstream_impact)} / Down:{" "}
                      {fmtNum(scopes.scope_3_downstream_impact)}
                    </div>
                  </div>
                </div>

                <ScopeRechart scopes={scopes} />

                {scopes.categories?.length ? (
                  <div className="grid gap-1.5 border-t border-[var(--border)] pt-3">
                    {scopes.categories.map((cat) => (
                      <div
                        key={cat.label}
                        className="flex items-center justify-between text-xs text-[var(--text-secondary)]"
                      >
                        <span>{cat.label}</span>
                        <span className="mono font-medium text-[var(--text-primary)]">
                          {fmtNum(cat.impact)} {scopes.impact_unit} •{" "}
                          {Number(cat.share_pct ?? 0).toFixed(1)}%
                        </span>
                      </div>
                    ))}
                  </div>
                ) : null}
              </Card>
            )}

            {/* Process Hotspot Explorer */}
            <Card className="grid gap-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="panel-title">Process Hotspot Explorer</div>
                  <p className="m-0 mt-0.5 text-xs text-[var(--text-secondary)]">
                    Click any bar or process row to isolate and inspect it on the flow canvas.
                  </p>
                </div>
                <div className="inline-flex rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)] p-0.5">
                  <button
                    type="button"
                    onClick={() => setChartMode("bar")}
                    className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                      chartMode === "bar"
                        ? "bg-[var(--brand-soft)] text-[var(--text-primary)]"
                        : "text-[var(--text-secondary)]"
                    }`}
                  >
                    Impact Ranking
                  </button>
                  <button
                    type="button"
                    onClick={() => setChartMode("waterfall")}
                    className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                      chartMode === "waterfall"
                        ? "bg-[var(--brand-soft)] text-[var(--text-primary)]"
                        : "text-[var(--text-secondary)]"
                    }`}
                  >
                    Cumulative Waterfall
                  </button>
                </div>
              </div>

              {boxes.length ? (
                <>
                  <HotspotRechart
                    boxes={boxes}
                    impactUnit={sol.impact_unit}
                    mode={chartMode}
                    onFocusNode={(nid) => bridge?.focusNode(nid)}
                  />
                  <div className="grid gap-1.5">
                    {boxes.map((box) => {
                      const shareNum = Number(box.share_pct ?? 0);
                      const creditTag = box.impact < 0 ? " • Credit" : "";
                      const widthPct = Math.min(100, (Math.abs(box.impact) / maxBoxAbs) * 100);
                      const barColor =
                        box.impact < 0
                          ? "linear-gradient(90deg, #10b981, #059669)"
                          : shareNum >= 40
                            ? "linear-gradient(90deg, #e3a84f, #e15a4f)"
                            : shareNum >= 15
                              ? "linear-gradient(90deg, #b7e47b, #e3a84f)"
                              : "linear-gradient(90deg, #1e7550, #34a875)";
                      return (
                        <button
                          key={box.node_id}
                          type="button"
                          className="hotspot-row"
                          data-hotspot-node={box.node_id}
                          title={box.scope_detail || "Click to inspect step on canvas"}
                          onClick={() => bridge?.focusNode(box.node_id)}
                        >
                          <div className="hotspot-row-head">
                            <span>
                              <strong>{box.node_name}</strong>{" "}
                              <span className="text-xs text-[var(--text-muted)]">
                                ({box.node_type}
                                {scopeSuffix(box)}
                                {creditTag})
                              </span>
                            </span>
                            <span className="mono">
                              {fmtNum(box.impact)} {sol.impact_unit} • {shareNum.toFixed(1)}%
                            </span>
                          </div>
                          <div className="hotspot-track">
                            <div
                              className="hotspot-fill"
                              style={{ width: `${widthPct}%`, background: barColor }}
                            />
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </>
              ) : (
                <p className="m-0 text-sm text-[var(--text-muted)]">
                  No process contributions available.
                </p>
              )}
            </Card>

            {/* Scaled Flow Contributions */}
            <Card className="grid gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="panel-title">Scaled Flow Contributions</div>
                <label className="relative flex items-center">
                  <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-[var(--text-muted)]" />
                  <input
                    type="search"
                    value={flowQuery}
                    onChange={(e) => setFlowQuery(e.target.value)}
                    placeholder="Filter flows or steps..."
                    className="input h-8 rounded-lg pl-8 pr-3 text-xs"
                  />
                </label>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-[var(--text-muted)]">
                      <th className="px-2 py-2 font-semibold">Flow</th>
                      <th className="px-2 py-2 font-semibold">From → To</th>
                      <th className="px-2 py-2 font-semibold">Scaled Amount</th>
                      <th className="px-2 py-2 font-semibold">Impact</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredFlows.map((f, idx) => (
                      <tr
                        key={`${f.flow}-${f.source_node}-${f.target_node}-${idx}`}
                        className="border-b border-[var(--bg-muted)] hover:bg-[var(--bg-subtle)]"
                      >
                        <td className="px-2 py-2 font-semibold text-[var(--text-primary)]">
                          {f.flow}
                        </td>
                        <td className="px-2 py-2 text-[var(--text-secondary)]">
                          {f.source_node} → {f.target_node}
                        </td>
                        <td className="mono px-2 py-2 text-[var(--text-primary)]">
                          {fmtNum(f.scaled_amount)} {f.unit}
                        </td>
                        <td className="mono px-2 py-2 text-[var(--text-primary)]">
                          {fmtNum(f.impact)} {sol.impact_unit}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            {/* Verification / Provenance Stamp */}
            {calc.stamp && bridge ? (
              <div
                className="flex items-start gap-2"
                dangerouslySetInnerHTML={{
                  __html: bridge.renderStampHtml(calc.stamp),
                }}
              />
            ) : calc.stamp ? (
              <Card className="flex items-center gap-2 p-3 text-xs text-[var(--text-secondary)]">
                <CheckCircle2 className="h-4 w-4 text-[var(--accent)]" />
                <span>Calculation provenance recorded cleanly.</span>
              </Card>
            ) : null}
          </>
        ) : null}
      </div>
    </motion.div>
  );
}
