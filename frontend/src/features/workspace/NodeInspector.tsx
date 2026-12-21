import { useEffect, useMemo, useState } from "react";
import { requestJson } from "../../api/client";
import type { ProjectDiagram, ProjectEdge, ProjectNode } from "../../api/types";
import { SyncInput, SyncSelect, SyncTextarea } from "./SyncControls";

type ExtNode = ProjectNode & {
  data_quality?: string;
  allocation_method?: string;
  sub_diagram?: {
    nodes?: unknown[];
    edges?: unknown[];
    provider_meta?: { name?: string; db_id?: string; geography?: string; unit?: string };
  } | null;
};

type InspectorTab = "spec" | "io" | "dq" | "balance";

interface DbHit {
  db_id: string;
  process_id: string;
  name: string;
  geography?: string;
  unit?: string;
}

const NODE_TYPES = [
  "source",
  "process",
  "transport",
  "product",
  "environment",
  "waste",
  "boundary",
];

function fmtCompact(v: unknown): string {
  const num = Number(v);
  if (!Number.isFinite(num)) return "0";
  const abs = Math.abs(num);
  if (abs >= 1e9) return `${(num / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${(num / 1e6).toFixed(2)}M`;
  if (abs >= 1e4) return `${(num / 1e3).toFixed(1)}k`;
  if (abs >= 1000) return num.toLocaleString(undefined, { maximumFractionDigits: 0 });
  return num.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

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

function toKg(amount: number, unit: string): number | null {
  const f = MASS_TO_KG[(unit || "").toLowerCase()];
  return f !== undefined ? amount * f : null;
}

function toMwh(amount: number, unit: string): number | null {
  const f = ENERGY_TO_MWH[(unit || "").toLowerCase()];
  return f !== undefined ? amount * f : null;
}

function kindBadgeStyle(edge: ProjectEdge, direction: "in" | "out"): { label: string; bg: string; color: string } {
  if (edge.kind === "emission") {
    return { label: "Emission", bg: "rgba(244,63,94,0.14)", color: "#e11d48" };
  }
  if (edge.kind === "energy") {
    return { label: "Energy", bg: "rgba(59,130,246,0.14)", color: "#2563eb" };
  }
  if (direction === "out" && edge.avoided) {
    return { label: "Credit", bg: "rgba(16,185,129,0.15)", color: "#059669" };
  }
  if (direction === "out") {
    return { label: "Product", bg: "rgba(22,163,74,0.14)", color: "#15803d" };
  }
  return { label: "Material", bg: "rgba(124,58,237,0.14)", color: "#7c3aed" };
}

export function NodeInspector({
  diagram,
  node,
}: {
  diagram: ProjectDiagram;
  node: ExtNode;
}) {
  const bridge = window.__ECOLENS_WORKSPACE_BRIDGE__;
  const [tab, setTab] = useState<InspectorTab>("spec");
  const [providerQuery, setProviderQuery] = useState(node.name);
  const [providerHits, setProviderHits] = useState<DbHit[] | null>(null);
  const [providerBusy, setProviderBusy] = useState(false);
  const [providerErr, setProviderErr] = useState<string | null>(null);
  const [linkingKey, setLinkingKey] = useState<string | null>(null);
  const [subJsonDraft, setSubJsonDraft] = useState(
    node.sub_diagram ? JSON.stringify(node.sub_diagram, null, 2) : "",
  );

  useEffect(() => {
    setSubJsonDraft(node.sub_diagram ? JSON.stringify(node.sub_diagram, null, 2) : "");
  }, [node.sub_diagram]);

  const incoming = useMemo(
    () =>
      diagram.edges
        .map((e, idx) => ({ e, idx }))
        .filter(({ e }) => e.to === node.id),
    [diagram.edges, node.id],
  );
  const outgoing = useMemo(
    () =>
      diagram.edges
        .map((e, idx) => ({ e, idx }))
        .filter(({ e }) => e.from === node.id && e.kind !== "emission"),
    [diagram.edges, node.id],
  );
  const emissions = useMemo(
    () =>
      diagram.edges
        .map((e, idx) => ({ e, idx }))
        .filter(({ e }) => e.from === node.id && e.kind === "emission"),
    [diagram.edges, node.id],
  );

  const balances = useMemo(() => {
    let massIn = 0;
    let massOut = 0;
    let energyIn = 0;
    let energyOut = 0;
    for (const { e } of incoming) {
      const kg = toKg(Number(e.amount) || 0, e.unit);
      if (kg !== null) massIn += kg;
      const mwh = toMwh(Number(e.amount) || 0, e.unit);
      if (mwh !== null) energyIn += mwh;
    }
    for (const { e } of [...outgoing, ...emissions]) {
      const kg = toKg(Number(e.amount) || 0, e.unit);
      if (kg !== null) massOut += kg;
      const mwh = toMwh(Number(e.amount) || 0, e.unit);
      if (mwh !== null) energyOut += mwh;
    }
    const massDiff = massIn - massOut;
    const massPct = massIn > 0 ? (Math.abs(massDiff) / massIn) * 100 : 0;
    const energyDiff = energyIn - energyOut;
    const energyPct = energyIn > 0 ? (Math.abs(energyDiff) / energyIn) * 100 : 0;
    return { massIn, massOut, massDiff, massPct, energyIn, energyOut, energyDiff, energyPct };
  }, [incoming, outgoing, emissions]);

  const runProviderSearch = async (qOverride?: string) => {
    const q = (qOverride ?? providerQuery).trim();
    setProviderBusy(true);
    setProviderErr(null);
    try {
      const hits = await requestJson<DbHit[]>(
        `/api/databases/processes?q=${encodeURIComponent(q)}&limit=8`,
      );
      setProviderHits(hits);
    } catch (err) {
      setProviderErr(err instanceof Error ? err.message : "Database search failed");
    } finally {
      setProviderBusy(false);
    }
  };

  const renderEdgeTable = (
    rows: Array<{ e: ProjectEdge; idx: number }>,
    direction: "in" | "out",
    emptyLabel: string,
  ) => {
    if (!rows.length) {
      return <div className="py-1.5 text-[0.74rem] text-[var(--text-muted)]">{emptyLabel}</div>;
    }
    return (
      <div className="overflow-hidden rounded-md border border-[var(--border)]">
        <table className="w-full table-fixed border-collapse text-left text-[0.7rem]">
          <thead className="bg-[var(--bg-subtle)] text-[var(--text-muted)]">
            <tr>
              <th className="w-[40%] px-1.5 py-1 font-semibold">Flow</th>
              <th className="w-[21%] px-1 py-1 font-semibold">Type</th>
              <th className="w-[23%] px-1 py-1 text-right font-semibold">Qty</th>
              <th className="w-[16%] px-1 py-1 font-semibold">Unit</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ e, idx }) => {
              const badge = kindBadgeStyle(e, direction);
              return (
                <tr
                  key={idx}
                  className="cursor-pointer border-t border-[var(--border)] hover:bg-[var(--brand-soft)]/50"
                  onClick={() => bridge?.select("edge", idx)}
                  title={`${e.flow}: ${Number(e.amount).toLocaleString()} ${e.unit} (click to edit)`}
                >
                  <td className="truncate px-1.5 py-1 font-medium text-[var(--text-primary)]">
                    {e.flow}
                  </td>
                  <td className="px-1 py-1">
                    <span
                      className="inline-block truncate rounded px-1 py-0.5 text-[0.61rem] font-semibold"
                      style={{ background: badge.bg, color: badge.color }}
                    >
                      {badge.label}
                    </span>
                  </td>
                  <td className="mono truncate px-1 py-1 text-right text-[var(--text-primary)]">
                    {fmtCompact(e.amount)}
                  </td>
                  <td className="mono truncate px-1 py-1 text-[var(--text-secondary)]">{e.unit}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    );
  };

  return (
    <>
      <div
        className="mb-2.5 grid grid-cols-4 gap-0.5 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] p-0.5"
        role="tablist"
        aria-label="Process inspector tabs"
      >
        {(
          [
            ["spec", "Spec"],
            ["io", "I/O"],
            ["dq", "Quality"],
            ["balance", "Balance"],
          ] as Array<[InspectorTab, string]>
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            data-inspector-tab={id}
            className={`cursor-pointer rounded-md px-1 py-1 text-[0.7rem] font-semibold transition-colors ${
              tab === id
                ? "bg-[var(--brand)] text-white shadow-sm"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "spec" && (
        <>
          <div className="field">
            <label htmlFor="prop-node-name">Name</label>
            <SyncInput
              id="prop-node-name"
              className="input"
              type="text"
              value={node.name}
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  const target = d.nodes.find((x) => x.id === node.id);
                  if (target) target.name = val.trim() || target.id;
                })
              }
            />
          </div>

          <div className="field-row">
            <div className="field">
              <label htmlFor="prop-node-type">Type</label>
              <SyncSelect
                id="prop-node-type"
                className="select"
                value={node.type}
                onValueChange={(val) =>
                  bridge?.mutate((d) => {
                    const target = d.nodes.find((x) => x.id === node.id);
                    if (target) target.type = val as ProjectNode["type"];
                  })
                }
              >
                {NODE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </SyncSelect>
            </div>
            <div className="field">
              <label htmlFor="prop-node-stage">Lifecycle stage</label>
              <SyncSelect
                id="prop-node-stage"
                className="select"
                value={node.stage || ""}
                onValueChange={(val) =>
                  bridge?.mutate((d) => {
                    const target = d.nodes.find((x) => x.id === node.id);
                    if (target) target.stage = (val || undefined) as ProjectNode["stage"];
                  })
                }
              >
                <option value="">Auto (from type)</option>
                <option value="cradle">Cradle (upstream)</option>
                <option value="gate">Gate (plant)</option>
                <option value="use">Use phase</option>
                <option value="grave">Grave (EoL)</option>
              </SyncSelect>
            </div>
          </div>

          {node.type === "boundary" && (
            <div className="field-row">
              <div className="field">
                <label htmlFor="prop-node-width">Width (px)</label>
                <SyncInput
                  id="prop-node-width"
                  className="input mono"
                  type="number"
                  min="120"
                  step="20"
                  value={node.width || 420}
                  onValueChange={(raw, el) => {
                    const val = Number(raw);
                    if (Number.isFinite(val) && val >= 120) {
                      bridge?.mutate((d) => {
                        const target = d.nodes.find((x) => x.id === node.id);
                        if (target) target.width = val;
                      });
                    } else {
                      el.value = String(node.width || 420);
                      bridge?.notifyToast("Boundary width must be at least 120 px.");
                    }
                  }}
                />
              </div>
              <div className="field">
                <label htmlFor="prop-node-height">Height (px)</label>
                <SyncInput
                  id="prop-node-height"
                  className="input mono"
                  type="number"
                  min="100"
                  step="20"
                  value={node.height || 260}
                  onValueChange={(raw, el) => {
                    const val = Number(raw);
                    if (Number.isFinite(val) && val >= 100) {
                      bridge?.mutate((d) => {
                        const target = d.nodes.find((x) => x.id === node.id);
                        if (target) target.height = val;
                      });
                    } else {
                      el.value = String(node.height || 260);
                      bridge?.notifyToast("Boundary height must be at least 100 px.");
                    }
                  }}
                />
              </div>
            </div>
          )}

          {(node.type === "process" || Boolean(node.sub_diagram?.nodes?.length)) && (
            <div className="my-2 flex gap-1.5">
              <button
                id="prop-open-subdiagram"
                className="btn btn-sm flex-1"
                type="button"
                onClick={() => bridge?.propertiesHandlers?.onEnterSubDiagram?.(node.id)}
              >
                ⊞{" "}
                {node.sub_diagram?.nodes?.length
                  ? `Edit Nested Sub-Process (${node.sub_diagram.nodes.length})`
                  : "Open Sub-Process Canvas →"}
              </button>
            </div>
          )}

          {["source", "transport", "process"].includes(node.type) && (
            <details
              data-prop-section="db-provider"
              open={node.type === "source" || Boolean(node.sub_diagram?.provider_meta)}
              className="my-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-2"
            >
              <summary className="cursor-pointer text-[0.78rem] font-semibold">
                {node.sub_diagram?.provider_meta
                  ? "Linked Database Provider ✔"
                  : "Link Database Provider (BAFU / openLCA)"}
              </summary>
              <div className="mt-2 grid gap-1.5">
                {node.sub_diagram?.provider_meta && (
                  <div className="grid gap-1 rounded-md border border-[var(--brand)] bg-[var(--brand-soft)] p-2 text-xs">
                    <strong>{node.sub_diagram.provider_meta.name}</strong>
                    <span className="text-[var(--text-secondary)]">
                      {node.sub_diagram.provider_meta.db_id} ·{" "}
                      {node.sub_diagram.provider_meta.geography || "GLO"} · Ref: 1{" "}
                      {node.sub_diagram.provider_meta.unit || "kg"}
                    </span>
                    <div>
                      <button
                        id="prop-db-unlink"
                        className="btn btn-sm btn-ghost"
                        type="button"
                        onClick={() => {
                          bridge?.mutate((d) => {
                            const t = d.nodes.find((x) => x.id === node.id);
                            if (t) {
                              t.sub_diagram = null;
                              t.source = undefined;
                            }
                          });
                          bridge?.notifyToast("Unlinked database provider.");
                        }}
                      >
                        Unlink Provider
                      </button>
                    </div>
                  </div>
                )}
                <div className="flex gap-1">
                  <input
                    id="prop-db-query"
                    className="input px-2 py-1 text-[0.78rem]"
                    type="search"
                    value={providerQuery}
                    onChange={(e) => setProviderQuery(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        void runProviderSearch();
                      }
                    }}
                    placeholder="Search indexed database processes..."
                  />
                  <button
                    id="prop-db-search-btn"
                    className="btn btn-sm btn-primary"
                    type="button"
                    onClick={() => void runProviderSearch()}
                  >
                    Search
                  </button>
                </div>
                <div id="prop-db-results" className="grid max-h-[185px] gap-1 overflow-y-auto">
                  {providerBusy ? (
                    <div className="text-[0.74rem] text-[var(--text-secondary)]">
                      Searching indexed databases...
                    </div>
                  ) : providerErr ? (
                    <div className="text-[0.74rem]" style={{ color: "var(--err)" }}>
                      {providerErr}
                    </div>
                  ) : providerHits === null ? (
                    <div className="text-[0.73rem] text-[var(--text-muted)]">
                      Search real unit processes to attach upstream LCI per reference unit.
                    </div>
                  ) : !providerHits.length ? (
                    <div className="text-[0.74rem] text-[var(--text-muted)]">
                      No matching processes found. Try a shorter keyword.
                    </div>
                  ) : (
                    providerHits.map((h) => {
                      const key = `${h.db_id}::${h.process_id}`;
                      return (
                        <div
                          key={key}
                          className="grid gap-1 rounded-md border border-[var(--border)] bg-[var(--bg-surface)] p-1.5"
                        >
                          <div className="break-words text-[0.76rem] font-semibold leading-snug">
                            {h.name}
                          </div>
                          <div className="flex items-center justify-between gap-1.5 text-[0.7rem] text-[var(--text-secondary)]">
                            <span className="truncate">
                              {h.db_id} · {h.geography || "GLO"} · {h.unit || "unit"}
                            </span>
                            <button
                              type="button"
                              className="btn btn-sm btn-primary shrink-0"
                              style={{ height: "24px", padding: "0 8px", fontSize: "0.72rem" }}
                              disabled={linkingKey === key}
                              onClick={async () => {
                                setLinkingKey(key);
                                try {
                                  const sub = await requestJson<{ edges?: unknown[] }>(
                                    "/api/databases/provider-subdiagram",
                                    {
                                      method: "POST",
                                      body: JSON.stringify({
                                        db_id: h.db_id,
                                        process_id: h.process_id,
                                        amount: 1.0,
                                        upstream_depth: 1,
                                      }),
                                    },
                                  );
                                  bridge?.mutate((d) => {
                                    const target = d.nodes.find((x) => x.id === node.id) as
                                      | ExtNode
                                      | undefined;
                                    if (!target) return;
                                    target.sub_diagram = sub as ExtNode["sub_diagram"];
                                    target.source = `${h.db_id}: ${h.name}`;
                                    target.data_quality = "generic";
                                  });
                                  bridge?.notifyToast(
                                    `Linked "${h.name}" (${sub.edges?.length || 0} database exchanges).`,
                                  );
                                } catch (err) {
                                  bridge?.notifyToast(
                                    err instanceof Error ? err.message : "Failed to link provider.",
                                  );
                                } finally {
                                  setLinkingKey(null);
                                }
                              }}
                            >
                              {linkingKey === key ? "Linking..." : "Link"}
                            </button>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            </details>
          )}

          {node.type === "process" && (
            <details
              data-prop-section="node-subdiag"
              className="my-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-2"
            >
              <summary className="cursor-pointer text-[0.78rem] font-semibold">
                Nested Sub-Process JSON {node.sub_diagram ? "(Active)" : ""}
              </summary>
              <div className="mt-2 grid gap-1.5">
                <textarea
                  id="prop-node-subdiag"
                  className="textarea mono text-[0.72rem]"
                  rows={4}
                  value={subJsonDraft}
                  onChange={(e) => setSubJsonDraft(e.target.value)}
                  placeholder='{"nodes":[...],"edges":[...]}'
                />
                <div className="flex gap-1.5">
                  <button
                    id="prop-node-subdiag-save"
                    className="btn btn-sm flex-1"
                    type="button"
                    onClick={() => {
                      const raw = subJsonDraft.trim();
                      if (!raw) return;
                      try {
                        const parsed = JSON.parse(raw);
                        if (!Array.isArray(parsed.nodes) || !Array.isArray(parsed.edges)) {
                          throw new Error("Sub-diagram JSON must have 'nodes' and 'edges' arrays.");
                        }
                        bridge?.mutate((d) => {
                          const target = d.nodes.find((x) => x.id === node.id);
                          if (target) target.sub_diagram = parsed;
                        });
                        bridge?.notifyToast(
                          `Applied sub-process (${parsed.nodes.length} nested steps).`,
                        );
                      } catch (err) {
                        bridge?.notifyToast(err instanceof Error ? err.message : "Invalid JSON");
                      }
                    }}
                  >
                    Apply Sub-Process JSON
                  </button>
                  {node.sub_diagram && (
                    <button
                      id="prop-node-subdiag-clear"
                      className="btn btn-sm btn-ghost"
                      type="button"
                      onClick={() => {
                        setSubJsonDraft("");
                        bridge?.mutate((d) => {
                          const target = d.nodes.find((x) => x.id === node.id);
                          if (target) target.sub_diagram = null;
                        });
                      }}
                    >
                      Clear
                    </button>
                  )}
                </div>
              </div>
            </details>
          )}

          <div className="my-2.5 flex gap-2">
            {node.type !== "boundary" && (
              <button
                id="prop-node-connect"
                className="btn btn-sm flex-1"
                type="button"
                onClick={() => bridge?.setConnectMode(true, node.id)}
              >
                ⇄ Add Outgoing Flow
              </button>
            )}
            <button
              id="prop-node-delete"
              className="btn btn-sm btn-danger"
              type="button"
              style={node.type === "boundary" ? { flex: 1 } : undefined}
              onClick={() => bridge?.deleteNode(node.id)}
            >
              Delete
            </button>
          </div>
        </>
      )}

      {tab === "io" && (
        <div className="grid gap-3">
          <div>
            <div className="mb-1 flex items-center justify-between">
              <span className="text-[0.74rem] font-bold text-[var(--text-primary)]">
                Inputs ({incoming.length})
              </span>
            </div>
            {renderEdgeTable(incoming, "in", "No incoming flows linked yet.")}
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between">
              <span className="text-[0.74rem] font-bold text-[var(--text-primary)]">
                Outputs ({outgoing.length})
              </span>
              {node.type !== "boundary" && (
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  style={{ height: "22px", fontSize: "0.7rem", padding: "0 6px" }}
                  onClick={() => bridge?.setConnectMode(true, node.id)}
                >
                  + Connect
                </button>
              )}
            </div>
            {renderEdgeTable(outgoing, "out", "No product or intermediate outputs yet.")}
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between">
              <span className="text-[0.74rem] font-bold text-[var(--text-primary)]">
                Emissions to Environment ({emissions.length})
              </span>
            </div>
            {renderEdgeTable(emissions, "out", "No direct emissions linked.")}
          </div>
        </div>
      )}

      {tab === "dq" && (
        <div className="grid gap-2">
          <div className="field-row">
            <div className="field m-0">
              <label htmlFor="prop-node-quality">Data quality</label>
              <SyncSelect
                id="prop-node-quality"
                className="select"
                value={node.data_quality || "generic"}
                onValueChange={(val) =>
                  bridge?.mutate((d) => {
                    const target = d.nodes.find((x) => x.id === node.id) as ExtNode | undefined;
                    if (target) target.data_quality = val;
                  })
                }
              >
                <option value="site_specific">Site-specific (measured)</option>
                <option value="generic">Generic / Literature</option>
              </SyncSelect>
            </div>
            <div className="field m-0">
              <label htmlFor="prop-node-ghg-scope">GHG Protocol scope</label>
              <SyncSelect
                id="prop-node-ghg-scope"
                className="select"
                value={node.ghg_scope || ""}
                onValueChange={(val) =>
                  bridge?.mutate((d) => {
                    const target = d.nodes.find((x) => x.id === node.id);
                    if (target) target.ghg_scope = val || undefined;
                  })
                }
              >
                <option value="">Auto from node type</option>
                <option value="scope_1">Scope 1 — Direct On-Site</option>
                <option value="scope_2">Scope 2 — Purchased Energy</option>
                <option value="scope_3">Scope 3 — Value Chain</option>
              </SyncSelect>
            </div>
          </div>

          <div className="field m-0">
            <label htmlFor="prop-node-alloc">Allocation method</label>
            <SyncSelect
              id="prop-node-alloc"
              className="select"
              value={node.allocation_method || "none"}
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  const target = d.nodes.find((x) => x.id === node.id) as ExtNode | undefined;
                  if (target) target.allocation_method = val || "none";
                })
              }
            >
              <option value="none">None (single product)</option>
              <option value="mass">Mass allocation</option>
              <option value="economic">Economic allocation</option>
              <option value="energy">Energy allocation</option>
              <option value="custom">Custom edge factors</option>
              <option value="avoided_burden">Avoided burden (substitution)</option>
            </SyncSelect>
          </div>

          <div className="field m-0">
            <label htmlFor="prop-node-source">Data source</label>
            <SyncInput
              id="prop-node-source"
              className="input"
              placeholder="e.g. Plant log 2026, OWID/Ember"
              value={node.source || ""}
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  const target = d.nodes.find((x) => x.id === node.id);
                  if (target) target.source = val || undefined;
                })
              }
            />
          </div>

          <div className="field m-0">
            <label htmlFor="prop-node-notes">Notes</label>
            <SyncTextarea
              id="prop-node-notes"
              className="textarea"
              rows={3}
              value={node.notes || ""}
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  const target = d.nodes.find((x) => x.id === node.id);
                  if (target) target.notes = val || undefined;
                })
              }
            />
          </div>
        </div>
      )}

      {tab === "balance" && (
        <div className="grid gap-2.5">
          <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] p-2.5">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-[0.74rem] font-bold">Mass Balance (kg)</span>
              <span
                className="rounded-full px-1.5 py-0.5 text-[0.65rem] font-bold"
                style={{
                  background: balances.massPct <= 5 ? "rgba(22,163,74,0.14)" : "rgba(245,158,11,0.18)",
                  color: balances.massPct <= 5 ? "#16a34a" : "#b45309",
                }}
              >
                {balances.massIn === 0 && balances.massOut === 0
                  ? "No mass flows"
                  : balances.massPct <= 5
                    ? "Within 5%"
                    : `Δ ${balances.massPct.toFixed(1)}%`}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-1 text-[0.73rem]">
              <span className="text-[var(--text-secondary)]">Total input</span>
              <span className="mono text-right font-semibold">{fmtCompact(balances.massIn)} kg</span>
              <span className="text-[var(--text-secondary)]">Total output</span>
              <span className="mono text-right font-semibold">{fmtCompact(balances.massOut)} kg</span>
              <span className="text-[var(--text-secondary)]">Imbalance</span>
              <span className="mono text-right font-semibold">{fmtCompact(balances.massDiff)} kg</span>
            </div>
          </div>

          <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] p-2.5">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-[0.74rem] font-bold">Energy Balance (MWh)</span>
              <span
                className="rounded-full px-1.5 py-0.5 text-[0.65rem] font-bold"
                style={{
                  background: balances.energyIn === 0 && balances.energyOut === 0
                    ? "rgba(100,116,139,0.14)"
                    : balances.energyPct <= 10
                      ? "rgba(22,163,74,0.14)"
                      : "rgba(245,158,11,0.18)",
                  color: balances.energyIn === 0 && balances.energyOut === 0
                    ? "var(--text-muted)"
                    : balances.energyPct <= 10
                      ? "#16a34a"
                      : "#b45309",
                }}
              >
                {balances.energyIn === 0 && balances.energyOut === 0
                  ? "No energy flows"
                  : balances.energyPct <= 10
                    ? "Within 10%"
                    : `Δ ${balances.energyPct.toFixed(1)}%`}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-1 text-[0.73rem]">
              <span className="text-[var(--text-secondary)]">Total input</span>
              <span className="mono text-right font-semibold">{fmtCompact(balances.energyIn)} MWh</span>
              <span className="text-[var(--text-secondary)]">Total output</span>
              <span className="mono text-right font-semibold">{fmtCompact(balances.energyOut)} MWh</span>
              <span className="text-[var(--text-secondary)]">Imbalance</span>
              <span className="mono text-right font-semibold">{fmtCompact(balances.energyDiff)} MWh</span>
            </div>
          </div>
          <div className="text-[0.7rem] text-[var(--text-muted)]">
            Live local balance preview across kg/t/g and kWh/MWh/MJ/GJ. Run Check or Calculate for
            full Pint dimensional verification.
          </div>
        </div>
      )}
    </>
  );
}
