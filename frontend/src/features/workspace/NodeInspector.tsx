import { useEffect, useState } from "react";
import { requestJson } from "../../api/client";
import type { ProjectDiagram, ProjectNode } from "../../api/types";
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

function fmtNum(v: unknown): string {
  const num = Number(v);
  if (!Number.isFinite(num)) return "0";
  return Math.abs(num) >= 1000
    ? num.toLocaleString(undefined, { maximumFractionDigits: 1 })
    : num.toLocaleString(undefined, { maximumFractionDigits: 3 });
}

export function NodeInspector({
  diagram,
  node,
}: {
  diagram: ProjectDiagram;
  node: ExtNode;
}) {
  const bridge = window.__ECOLENS_WORKSPACE_BRIDGE__;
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

  const incoming = diagram.edges
    .map((e, idx) => ({ e, idx }))
    .filter(({ e }) => e.to === node.id);
  const outgoing = diagram.edges
    .map((e, idx) => ({ e, idx }))
    .filter(({ e }) => e.from === node.id);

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

  return (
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

      <details
        data-prop-section="node-advanced"
        className="my-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-2"
      >
        <summary className="cursor-pointer text-[0.78rem] font-semibold">
          Advanced Step Options
        </summary>
        <div className="mt-2 grid gap-1.5">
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
              placeholder="e.g. Meter 2026, BAFU"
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
              rows={2}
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
      </details>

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
                    bridge?.notifyToast(`Applied sub-process (${parsed.nodes.length} nested steps).`);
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

      <div className="palette-group">
        <div className="palette-group-title">Incoming ({incoming.length})</div>
        {incoming.length ? (
          incoming.map(({ e, idx }) => (
            <button
              key={idx}
              className="palette-item w-full cursor-pointer"
              type="button"
              onClick={() => bridge?.select("edge", idx)}
            >
              <span className="palette-item-name">{e.flow}</span>
              <span className="mono text-[0.76rem]">
                {fmtNum(e.amount)} {e.unit}
              </span>
            </button>
          ))
        ) : (
          <div className="text-[0.78rem] text-[var(--text-muted)]">None</div>
        )}
      </div>

      <div className="palette-group">
        <div className="palette-group-title">Outgoing ({outgoing.length})</div>
        {outgoing.length ? (
          outgoing.map(({ e, idx }) => (
            <button
              key={idx}
              className="palette-item w-full cursor-pointer"
              type="button"
              onClick={() => bridge?.select("edge", idx)}
            >
              <span className="palette-item-name">{e.flow}</span>
              <span className="mono text-[0.76rem]">
                {fmtNum(e.amount)} {e.unit}
              </span>
            </button>
          ))
        ) : (
          <div className="text-[0.78rem] text-[var(--text-muted)]">None</div>
        )}
      </div>
    </>
  );
}
