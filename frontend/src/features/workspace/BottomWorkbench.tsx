import { ChevronDown, ChevronUp } from "lucide-react";
import { useMemo, useState } from "react";
import { useWorkspaceStore } from "./workspaceStore";

type WorkbenchTab = "overview" | "balances" | "dq" | "impacts" | "contrib";

const MASS_TO_KG: Record<string, number> = {
  kg: 1,
  g: 0.001,
  mg: 1e-6,
  t: 1000,
  ton: 1000,
  tonne: 1000,
};

const ENERGY_TO_MWH: Record<string, number> = {
  mwh: 1,
  kwh: 0.001,
  mj: 1 / 3600,
  gj: 1 / 3.6,
};

const DONUT_COLORS = ["#3b82f6", "#06b6d4", "#22c55e", "#f59e0b", "#94a3b8"];

function fmtCompact(v: number, digits = 1): string {
  if (!Number.isFinite(v)) return "0";
  const abs = Math.abs(v);
  if (abs >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
  if (abs >= 1e4) return `${(v / 1e3).toFixed(1)}k`;
  return abs >= 1000
    ? v.toLocaleString(undefined, { maximumFractionDigits: digits })
    : v.toLocaleString(undefined, { maximumFractionDigits: Math.max(2, digits) });
}

function fmtNum(v: number, digits = 1): string {
  if (!Number.isFinite(v)) return "0";
  return Math.abs(v) >= 1000
    ? v.toLocaleString(undefined, { maximumFractionDigits: digits })
    : v.toLocaleString(undefined, { maximumFractionDigits: Math.max(2, digits) });
}

interface CalcResultLike {
  result?: {
    solution?: { total_impact?: number; impact_unit?: string };
    impact_per_unit?: number;
    functional_unit_amount?: number;
    functional_unit_unit?: string;
    contributions?: {
      by_box?: Array<{
        node_id: string;
        node_name: string;
        impact: number;
        share_pct: number;
      }>;
    };
    category_impacts?: Array<{
      method_name: string;
      category: string;
      total_impact: number;
      impact_unit: string;
    }>;
  };
}

export function BottomWorkbench() {
  const diagram = useWorkspaceStore((s) => s.diagram);
  const calculation = useWorkspaceStore((s) => s.calculation) as CalcResultLike | null;
  const validation = useWorkspaceStore((s) => s.validation) as { valid?: boolean; issues?: Array<{ severity?: string }> } | null;
  const library = useWorkspaceStore((s) => s.library);

  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<WorkbenchTab>("overview");

  const stats = useMemo(() => {
    if (!diagram) {
      return {
        processCount: 0,
        flowCount: 0,
        massIn: 0,
        massOut: 0,
        energyIn: 0,
        energyOut: 0,
        siteSpecific: 0,
        generic: 0,
        withSource: 0,
        processRows: [] as Array<{ id: string; name: string; massIn: number; massOut: number; energyIn: number; energyOut: number }>,
      };
    }
    const procs = diagram.nodes.filter((n) => n.type === "process" || n.type === "transport");
    const nodeById = new Map(diagram.nodes.map((n) => [n.id, n]));
    let massIn = 0;
    let massOut = 0;
    let energyIn = 0;
    let energyOut = 0;
    let withSource = 0;

    for (const e of diagram.edges) {
      if (e.source) withSource += 1;
      // Exclude non-consumed cooling water loops from foreground mass preview (matches backend balance.py)
      if (/cooling_water/i.test(e.flow)) continue;
      const src = nodeById.get(e.from);
      const dst = nodeById.get(e.to);
      const amt = Number(e.amount) || 0;
      const mFactor = MASS_TO_KG[(e.unit || "").toLowerCase()];
      const eFactor = ENERGY_TO_MWH[(e.unit || "").toLowerCase()];
      if (src?.type === "source") {
        if (mFactor !== undefined) massIn += amt * mFactor;
        if (eFactor !== undefined) energyIn += amt * eFactor;
      }
      if (dst?.type === "product" || dst?.type === "environment" || dst?.type === "waste") {
        if (mFactor !== undefined) massOut += amt * mFactor;
        if (eFactor !== undefined) energyOut += amt * eFactor;
      }
    }

    const siteSpecific = diagram.nodes.filter(
      (n) => n.type !== "boundary" && (n as { data_quality?: string }).data_quality === "site_specific",
    ).length;
    const generic = diagram.nodes.filter(
      (n) => n.type !== "boundary" && (n as { data_quality?: string }).data_quality !== "site_specific",
    ).length;

    const processRows = procs.map((p) => {
      let pMi = 0;
      let pMo = 0;
      let pEi = 0;
      let pEo = 0;
      for (const e of diagram.edges) {
        const amt = Number(e.amount) || 0;
        const mf = MASS_TO_KG[(e.unit || "").toLowerCase()];
        const ef = ENERGY_TO_MWH[(e.unit || "").toLowerCase()];
        if (e.to === p.id) {
          if (mf !== undefined) pMi += amt * mf;
          if (ef !== undefined) pEi += amt * ef;
        }
        if (e.from === p.id) {
          if (mf !== undefined) pMo += amt * mf;
          if (ef !== undefined) pEo += amt * ef;
        }
      }
      return { id: p.id, name: p.name, massIn: pMi, massOut: pMo, energyIn: pEi, energyOut: pEo };
    });

    return {
      processCount: procs.length,
      flowCount: diagram.edges.length,
      massIn,
      massOut,
      energyIn,
      energyOut,
      siteSpecific,
      generic,
      withSource,
      processRows,
    };
  }, [diagram]);

  const donut = useMemo(() => {
    const boxes = calculation?.result?.contributions?.by_box || [];
    const positives = [...boxes]
      .filter((b) => Number(b.impact) > 0)
      .sort((a, b) => b.impact - a.impact);
    const total = positives.reduce((acc, b) => acc + b.impact, 0);
    if (!positives.length || total <= 0) return { slices: [] as Array<{ label: string; pct: number; color: string; dash: string; offset: number }>, total: 0 };

    const top4 = positives.slice(0, 4);
    const otherImpact = positives.slice(4).reduce((acc, b) => acc + b.impact, 0);
    const items = otherImpact > 0
      ? [...top4.map((b) => ({ label: b.node_name, impact: b.impact })), { label: "Others", impact: otherImpact }]
      : top4.map((b) => ({ label: b.node_name, impact: b.impact }));

    const C = 2 * Math.PI * 36;
    let accOffset = 0;
    const slices = items.map((item, idx) => {
      const frac = item.impact / total;
      const len = frac * C;
      const slice = {
        label: item.label,
        pct: frac * 100,
        color: DONUT_COLORS[idx % DONUT_COLORS.length],
        dash: `${len.toFixed(2)} ${(C - len).toFixed(2)}`,
        offset: -accOffset,
      };
      accOffset += len;
      return slice;
    });
    return { slices, total };
  }, [calculation]);

  if (!diagram) return null;

  const fu = diagram.project.functional_unit;
  const fuNode = diagram.nodes.find((n) => n.id === fu?.node);
  const methodLabel =
    library.methods.find((m) => m.id === diagram.project.method)?.name || diagram.project.method;
  const scopeLabel =
    library.scopes.find((s) => s.id === diagram.project.scope)?.name || diagram.project.scope || "All stages";
  const massImb = stats.massIn - stats.massOut;
  const massPct = stats.massIn > 0 ? (Math.abs(massImb) / stats.massIn) * 100 : 0;
  const res = calculation?.result;
  const impactUnit = res?.solution?.impact_unit || "kg CO2e";
  const perUnit = res?.impact_per_unit ?? (fu?.amount ? (res?.solution?.total_impact || 0) / fu.amount : 0);

  const selectTab = (next: WorkbenchTab) => {
    if (open && tab === next) {
      setOpen(false);
    } else {
      setTab(next);
      setOpen(true);
    }
  };

  return (
    <div className={`canvas-workbench ${open ? "is-open" : ""}`} aria-label="Model workbench">
      <div className="workbench-tabbar">
        <div className="workbench-tabs" role="tablist">
          {(
            [
              ["overview", "Process Overview"],
              ["balances", "Mass & Energy Balance"],
              ["dq", "Data Quality"],
              ["impacts", "Impact Results"],
              ["contrib", "Contribution Analysis"],
            ] as Array<[WorkbenchTab, string]>
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={open && tab === id}
              className={`workbench-tab ${open && tab === id ? "is-active" : ""}`}
              onClick={() => selectTab(id)}
            >
              {label}
            </button>
          ))}
        </div>
        <button
          type="button"
          className="workbench-toggle-btn"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          title={open ? "Collapse workbench" : "Expand workbench"}
        >
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronUp className="h-3.5 w-3.5" />}
        </button>
      </div>

      {open && (
        <div className="workbench-body">
          {tab === "overview" && (
            <div className="workbench-overview-grid">
              <div className="workbench-card">
                <div className="workbench-card-title">Model Summary</div>
                <div className="workbench-kv">
                  <span>Total processes</span><strong className="mono">{stats.processCount}</strong>
                  <span>Total flows</span><strong className="mono">{stats.flowCount}</strong>
                  <span>Functional unit</span><strong className="truncate">{fuNode?.name || fu?.node}</strong>
                  <span>Amount</span><strong className="mono">{fmtNum(fu?.amount || 0)} {fu?.unit}</strong>
                  <span>System boundary</span><strong>{scopeLabel}</strong>
                  <span>Impact method</span><strong className="truncate">{methodLabel}</strong>
                  <span>Model status</span>
                  <strong>
                    <span
                      className="workbench-pill"
                      style={{
                        background: validation?.valid === false ? "rgba(244,63,94,0.14)" : "rgba(22,163,74,0.14)",
                        color: validation?.valid === false ? "#e11d48" : "#15803d",
                      }}
                    >
                      {validation?.valid === false ? "Needs review" : "Balanced"}
                    </span>
                  </strong>
                </div>
              </div>

              <div className="workbench-card">
                <div className="workbench-card-title flex items-center justify-between">
                  <span>Overall Balances</span>
                  <span
                    className="workbench-pill"
                    style={{
                      background: massPct <= 5 ? "rgba(22,163,74,0.14)" : "rgba(245,158,11,0.18)",
                      color: massPct <= 5 ? "#15803d" : "#b45309",
                    }}
                  >
                    {massPct <= 5 ? "✓ Within range" : `Δ ${massPct.toFixed(1)}%`}
                  </span>
                </div>
                <div className="workbench-subhead">Mass Balance (excl. cooling water)</div>
                <div className="workbench-kv">
                  <span>Input</span><strong className="mono">{fmtCompact(stats.massIn)} kg</strong>
                  <span>Output</span><strong className="mono">{fmtCompact(stats.massOut)} kg</strong>
                  <span>Delta</span><strong className="mono">{fmtCompact(massImb)} kg ({massPct.toFixed(1)}%)</strong>
                </div>
                <div className="workbench-subhead mt-1.5">Utility Energy</div>
                <div className="workbench-kv">
                  <span>Input</span><strong className="mono">{fmtCompact(stats.energyIn)} MWh</strong>
                  <span>Exported</span><strong className="mono">{fmtCompact(stats.energyOut)} MWh</strong>
                </div>
              </div>

              <div className="workbench-card">
                <div className="workbench-card-title">Total Impact ({scopeLabel})</div>
                {res ? (
                  <>
                    <div className="workbench-kpi-headline">
                      {fmtNum(perUnit, 2)} {impactUnit}/{fu?.unit}
                    </div>
                    <div className="workbench-donut-row">
                      <svg viewBox="0 0 96 96" className="h-[74px] w-[74px] shrink-0">
                        <circle cx="48" cy="48" r="36" fill="none" stroke="var(--border)" strokeWidth="14" />
                        {donut.slices.map((s) => (
                          <circle
                            key={s.label}
                            cx="48"
                            cy="48"
                            r="36"
                            fill="none"
                            stroke={s.color}
                            strokeWidth="14"
                            strokeDasharray={s.dash}
                            strokeDashoffset={s.offset}
                            transform="rotate(-90 48 48)"
                          />
                        ))}
                        <text x="48" y="47" textAnchor="middle" fill="var(--text-primary)" fontSize="11" fontWeight="700">
                          {fmtNum(perUnit, 1)}
                        </text>
                        <text x="48" y="59" textAnchor="middle" fill="var(--text-muted)" fontSize="7.2">
                          per {fu?.unit}
                        </text>
                      </svg>
                      <div className="grid min-w-0 flex-1 gap-1 text-[0.65rem]">
                        {donut.slices.map((s) => (
                          <div key={s.label} className="flex min-w-0 items-center justify-between gap-1.5">
                            <span className="flex min-w-0 items-center gap-1">
                              <span className="h-2 w-2 shrink-0 rounded-sm" style={{ background: s.color }} />
                              <span className="truncate text-[var(--text-secondary)]">{s.label}</span>
                            </span>
                            <span className="mono shrink-0 font-semibold text-[var(--text-primary)]">{s.pct.toFixed(1)}%</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </>
                ) : (
                  <div className="py-4 text-[0.75rem] text-[var(--text-muted)]">
                    Click <strong>Calculate</strong> to populate the live footprint breakdown and donut chart.
                  </div>
                )}
              </div>
            </div>
          )}

          {tab === "balances" && (
            <div className="overflow-x-auto rounded-lg border border-[var(--border)]">
              <table className="w-full border-collapse text-left text-[0.72rem]">
                <thead className="bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                  <tr>
                    <th className="px-2.5 py-1.5 font-semibold">Process</th>
                    <th className="px-2 py-1.5 text-right font-semibold">Mass In (kg)</th>
                    <th className="px-2 py-1.5 text-right font-semibold">Mass Out (kg)</th>
                    <th className="px-2 py-1.5 text-right font-semibold">Energy In (MWh)</th>
                    <th className="px-2 py-1.5 text-right font-semibold">Energy Out (MWh)</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.processRows.map((row) => (
                    <tr key={row.id} className="border-t border-[var(--border)]">
                      <td className="px-2.5 py-1.5 font-medium">{row.name}</td>
                      <td className="mono px-2 py-1.5 text-right">{fmtNum(row.massIn)}</td>
                      <td className="mono px-2 py-1.5 text-right">{fmtNum(row.massOut)}</td>
                      <td className="mono px-2 py-1.5 text-right">{fmtNum(row.energyIn, 2)}</td>
                      <td className="mono px-2 py-1.5 text-right">{fmtNum(row.energyOut, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {tab === "dq" && (
            <div className="workbench-overview-grid">
              <div className="workbench-card">
                <div className="workbench-card-title">Node Data Quality Coverage</div>
                <div className="workbench-kv">
                  <span>Site-specific nodes</span><strong className="mono">{stats.siteSpecific}</strong>
                  <span>Generic / literature nodes</span><strong className="mono">{stats.generic}</strong>
                  <span>Flows with source tag</span><strong className="mono">{stats.withSource} / {stats.flowCount}</strong>
                  <span>Data status</span><strong>{String((diagram.project as { data_status?: string }).data_status || "unknown")}</strong>
                </div>
              </div>
              <div className="workbench-card col-span-2">
                <div className="workbench-card-title">Provenance Notes</div>
                <p className="m-0 text-[0.73rem] leading-relaxed text-[var(--text-secondary)]">
                  {(diagram.project as { assumptions_limitations?: string }).assumptions_limitations ||
                    "Add assumptions and source citations in Project Settings → Notes / ISO 14040 metadata."}
                </p>
              </div>
            </div>
          )}

          {tab === "impacts" && (
            res?.category_impacts?.length ? (
              <div className="overflow-x-auto rounded-lg border border-[var(--border)]">
                <table className="w-full border-collapse text-left text-[0.72rem]">
                  <thead className="bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                    <tr>
                      <th className="px-2.5 py-1.5 font-semibold">Method</th>
                      <th className="px-2 py-1.5 font-semibold">Category</th>
                      <th className="px-2 py-1.5 text-right font-semibold">Total Impact</th>
                      <th className="px-2.5 py-1.5 font-semibold">Unit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {res.category_impacts.slice(0, 12).map((ci) => (
                      <tr key={`${ci.method_name}-${ci.category}`} className="border-t border-[var(--border)]">
                        <td className="px-2.5 py-1 font-medium">{ci.method_name}</td>
                        <td className="px-2 py-1 text-[var(--text-secondary)]">{ci.category}</td>
                        <td className="mono px-2 py-1 text-right">{fmtNum(ci.total_impact, 4)}</td>
                        <td className="mono px-2.5 py-1 text-[var(--text-muted)]">{ci.impact_unit}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="py-4 text-[0.75rem] text-[var(--text-muted)]">
                Run <strong>Calculate</strong> to populate multi-category LCIA results.
              </div>
            )
          )}

          {tab === "contrib" && (
            res?.contributions?.by_box?.length ? (
              <div className="grid gap-1.5">
                {[...res.contributions.by_box]
                  .sort((a, b) => Math.abs(b.impact) - Math.abs(a.impact))
                  .slice(0, 8)
                  .map((b) => (
                    <div key={b.node_id} className="grid grid-cols-[minmax(0,180px)_1fr_110px] items-center gap-2 text-[0.72rem]">
                      <span className="truncate font-medium">{b.node_name}</span>
                      <div className="h-2.5 overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                        <div
                          className="h-full rounded-full"
                          style={{
                            width: `${Math.min(100, Math.abs(b.share_pct))}%`,
                            background: b.impact >= 0 ? "var(--brand)" : "#22c55e",
                          }}
                        />
                      </div>
                      <span className="mono text-right text-[var(--text-secondary)]">
                        {b.share_pct.toFixed(1)}% ({fmtNum(b.impact, 1)})
                      </span>
                    </div>
                  ))}
              </div>
            ) : (
              <div className="py-4 text-[0.75rem] text-[var(--text-muted)]">
                Run <strong>Calculate</strong> to inspect hotspot contribution bars.
              </div>
            )
          )}
        </div>
      )}
    </div>
  );
}
