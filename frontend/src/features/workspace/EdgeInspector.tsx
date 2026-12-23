import { useEffect, useRef } from "react";
import { requestJson } from "../../api/client";
import type { ProjectDiagram, ProjectEdge } from "../../api/types";
import { Badge } from "../../design-system";
import { edgeDataStatusInfo } from "../../lib/dataStatus";
import { SyncCheckbox, SyncInput, SyncSelect, SyncTextarea } from "./SyncControls";
import { type WorkspaceLibraryData, useWorkspaceStore } from "./workspaceStore";

type ExtEdge = ProjectEdge & {
  license?: string | null;
  notes?: string | null;
  formula?: string | null;
  allocation_factor?: number | null;
  economic_value?: number | null;
  uncertainty?: { distribution?: string; sd_pct?: number } | null;
};

function fmtNum(v: unknown): string {
  const num = Number(v);
  if (!Number.isFinite(num)) return "0";
  return Math.abs(num) >= 1000
    ? num.toLocaleString(undefined, { maximumFractionDigits: 1 })
    : num.toLocaleString(undefined, { maximumFractionDigits: 3 });
}

export function EdgeInspector({
  diagram,
  edgeIndex,
  library,
}: {
  diagram: ProjectDiagram;
  edgeIndex: number;
  library: WorkspaceLibraryData;
}) {
  const bridge = window.__ECOLENS_WORKSPACE_BRIDGE__;
  const runtimeDefaults = useWorkspaceStore((s) => s.runtimeDefaults);
  const edge = diagram.edges[edgeIndex] as ExtEdge | undefined;
  const distRef = useRef<HTMLSelectElement | null>(null);
  const sdRef = useRef<HTMLInputElement | null>(null);
  const dqiRelRef = useRef<HTMLInputElement | null>(null);
  const dqiCompRef = useRef<HTMLInputElement | null>(null);
  const dqiTempRef = useRef<HTMLInputElement | null>(null);
  const dqiGeoRef = useRef<HTMLInputElement | null>(null);
  const dqiTechRef = useRef<HTMLInputElement | null>(null);
  const infraFacRef = useRef<HTMLInputElement | null>(null);
  const infraAnnRef = useRef<HTMLInputElement | null>(null);
  const infraYearsRef = useRef<HTMLInputElement | null>(null);

  const sdDefault = Number(runtimeDefaults?.uncertainty_sd_pct ?? 10);
  useEffect(() => {
    if (distRef.current) distRef.current.value = edge?.uncertainty?.distribution || "";
    if (sdRef.current) sdRef.current.value = String(edge?.uncertainty?.sd_pct ?? sdDefault);
  }, [edge?.uncertainty?.distribution, edge?.uncertainty?.sd_pct, sdDefault]);

  if (!edge) return null;

  const status = edgeDataStatusInfo(edge);
  const hasKnownFlow = library.flows.some((f) => f.id === edge.flow);
  const dqiDefault = Number(runtimeDefaults?.dqi_score ?? 2);
  const infraFacilitiesDefault = Number(runtimeDefaults?.infra_facilities ?? 1);
  const infraAnnualDefault = Number(runtimeDefaults?.infra_annual_production ?? 100000);
  const infraLifetimeDefault = Number(runtimeDefaults?.infra_lifetime_years ?? 25);

  const syncUnc = (fromSd = false) => {
    let dist = distRef.current?.value || "";
    const sd = Number(sdRef.current?.value ?? sdDefault);
    if (fromSd && !dist && Number.isFinite(sd)) {
      dist = "lognormal";
    }
    bridge?.mutate((d) => {
      const target = d.edges[edgeIndex] as ExtEdge | undefined;
      if (!target) return;
      if (!dist) target.uncertainty = null;
      else {
        target.uncertainty = {
          distribution: dist,
          sd_pct: Number.isFinite(sd) && sd >= 0 ? sd : 10,
        };
      }
    });
  };

  return (
    <>
      <div className="mb-2.5 text-[0.78rem] text-[var(--text-muted)]">
        <strong>{edge.from}</strong> → <strong>{edge.to}</strong>
      </div>

      <div className="field">
        <label htmlFor="prop-edge-flow-select">Library flow</label>
        <SyncSelect
          id="prop-edge-flow-select"
          className="select"
          value={hasKnownFlow ? edge.flow : "__custom__"}
          onValueChange={(val) => {
            if (val === "__custom__") return;
            const def = library.flows.find((f) => f.id === val);
            bridge?.mutate((d) => {
              const target = d.edges[edgeIndex];
              if (!target) return;
              target.flow = val;
              if (def) {
                target.kind = def.kind as ProjectEdge["kind"];
                target.unit = def.default_unit || target.unit;
              }
            });
          }}
        >
          {library.flows.map((f) => (
            <option key={f.id} value={f.id}>
              {f.name} ({f.kind})
            </option>
          ))}
          <option value="__custom__">Custom flow ID…</option>
        </SyncSelect>
      </div>

      <div className="field">
        <label htmlFor="prop-edge-flow-id">Flow ID</label>
        <SyncInput
          id="prop-edge-flow-id"
          className="input mono"
          value={edge.flow}
          onValueChange={(raw, el) => {
            const cleaned = raw.trim();
            if (!cleaned) {
              el.value = edge.flow;
              return;
            }
            bridge?.mutate((d) => {
              if (d.edges[edgeIndex]) d.edges[edgeIndex].flow = cleaned;
            });
          }}
        />
      </div>

      <div className="field">
        <label htmlFor="prop-edge-kind">Kind</label>
        <SyncSelect
          id="prop-edge-kind"
          className="select"
          value={edge.kind}
          onValueChange={(val) =>
            bridge?.mutate((d) => {
              if (d.edges[edgeIndex]) d.edges[edgeIndex].kind = val as ProjectEdge["kind"];
            })
          }
        >
          <option value="material">Material</option>
          <option value="energy">Energy</option>
          <option value="emission">Emission</option>
        </SyncSelect>
      </div>

      <div className="field-row">
        <div className="field">
          <label htmlFor="prop-edge-amount">Amount</label>
          <SyncInput
            id="prop-edge-amount"
            className="input mono"
            type="number"
            step="any"
            min="0"
            value={edge.amount}
            onValueChange={(raw, el) => {
              const val = Number(raw);
              if (Number.isFinite(val) && val >= 0) {
                bridge?.mutate((d) => {
                  if (d.edges[edgeIndex]) d.edges[edgeIndex].amount = val;
                });
              } else {
                el.value = String(edge.amount);
                bridge?.notifyToast("Flow amount must be zero or positive.");
              }
            }}
          />
        </div>
        <div className="field">
          <label htmlFor="prop-edge-unit">Unit</label>
          <SyncSelect
            id="prop-edge-unit"
            className="select"
            value={edge.unit}
            onValueChange={(val) =>
              bridge?.mutate((d) => {
                if (d.edges[edgeIndex]) d.edges[edgeIndex].unit = val;
              })
            }
          >
            {library.units.map((u) => (
              <option key={u.symbol} value={u.symbol}>
                {u.symbol}
              </option>
            ))}
            {!library.units.some((u) => u.symbol === edge.unit) && (
              <option value={edge.unit}>{edge.unit}</option>
            )}
          </SyncSelect>
        </div>
      </div>

      <div className="field field-checkbox">
        <SyncCheckbox
          id="prop-edge-avoided"
          checked={Boolean(edge.avoided)}
          onCheckedChange={(checked) =>
            bridge?.mutate((d) => {
              if (d.edges[edgeIndex]) d.edges[edgeIndex].avoided = checked;
            })
          }
        />
        <label htmlFor="prop-edge-avoided">Avoided / substitution credit (negative scaling)</label>
      </div>

      <div className="field">
        <div className="flex items-center justify-between gap-2">
          <label htmlFor="prop-edge-source">Data source</label>
          {status ? (
            <Badge tone={status.tone} className="shrink-0" >
              <span title={status.detail}>{status.label}</span>
            </Badge>
          ) : null}
        </div>
        <SyncInput
          id="prop-edge-source"
          className="input"
          placeholder="e.g. Utility bill, IPCC AR6"
          value={edge.source || ""}
          onValueChange={(val) =>
            bridge?.mutate((d) => {
              if (d.edges[edgeIndex]) d.edges[edgeIndex].source = val || undefined;
            })
          }
        />
        {status?.screening ? (
          <p className="m-0 text-[0.7rem] leading-snug text-[var(--text-muted)]">
            {status.detail} Mark it cited before any published or comparative claim.
          </p>
        ) : null}
      </div>

      <details
        data-prop-section="edge-provenance"
        className="my-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-2"
      >
        <summary className="cursor-pointer text-[0.78rem] font-semibold">
          Provenance &amp; Notes
        </summary>
        <div className="mt-2 grid gap-2">
          <div className="field-row">
            <div className="field m-0">
              <label htmlFor="prop-edge-datatype">Data type</label>
              <SyncSelect
                id="prop-edge-datatype"
                className="select"
                value={edge.data_type || ""}
                onValueChange={(val) =>
                  bridge?.mutate((d) => {
                    if (d.edges[edgeIndex]) d.edges[edgeIndex].data_type = val || undefined;
                  })
                }
              >
                <option value="">Unspecified</option>
                <option value="measured">Measured</option>
                <option value="calculated">Calculated</option>
                <option value="estimated">Estimated</option>
                <option value="generic">Generic DB</option>
              </SyncSelect>
            </div>
            <div className="field m-0">
              <label htmlFor="prop-edge-license">License</label>
              <SyncInput
                id="prop-edge-license"
                className="input"
                placeholder="e.g. Open starter, BAFU"
                value={edge.license || ""}
                onValueChange={(val) =>
                  bridge?.mutate((d) => {
                    const target = d.edges[edgeIndex] as ExtEdge | undefined;
                    if (target) target.license = val.trim() || null;
                  })
                }
              />
            </div>
          </div>
          <div className="field m-0">
            <label htmlFor="prop-edge-notes">Notes</label>
            <SyncTextarea
              id="prop-edge-notes"
              className="textarea"
              rows={2}
              value={edge.notes || ""}
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  const target = d.edges[edgeIndex] as ExtEdge | undefined;
                  if (target) target.notes = val || null;
                })
              }
            />
          </div>
        </div>
      </details>

      <details
        data-prop-section="edge-formula"
        className="my-2.5 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-2"
      >
        <summary className="cursor-pointer text-[0.78rem] font-semibold">
          Formula, Allocation &amp; Uncertainty
        </summary>
        <div className="mt-2 grid gap-2">
          <div className="field m-0">
            <label htmlFor="prop-edge-formula">Amount formula (uses Project Parameters)</label>
            <SyncInput
              id="prop-edge-formula"
              className="input mono"
              placeholder="e.g. 1.25 * param_1"
              value={edge.formula || ""}
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  const target = d.edges[edgeIndex] as ExtEdge | undefined;
                  if (target) target.formula = val.trim() || null;
                })
              }
            />
          </div>
          <div className="field-row">
            <div className="field m-0">
              <label htmlFor="prop-edge-alloc">Alloc factor (0–1)</label>
              <SyncInput
                id="prop-edge-alloc"
                className="input mono"
                type="number"
                step="0.01"
                min="0"
                max="1"
                value={edge.allocation_factor ?? ""}
                onValueChange={(raw, el) => {
                  const trimmed = raw.trim();
                  const v = trimmed === "" ? null : Number(trimmed);
                  if (trimmed !== "" && (v === null || !Number.isFinite(v) || v < 0 || v > 1)) {
                    el.value = String(edge.allocation_factor ?? "");
                    bridge?.notifyToast("Allocation factor must be between 0 and 1.");
                    return;
                  }
                  bridge?.mutate((d) => {
                    const target = d.edges[edgeIndex] as ExtEdge | undefined;
                    if (target) target.allocation_factor = v;
                  });
                }}
              />
            </div>
            <div className="field m-0">
              <label htmlFor="prop-edge-price">Price / unit (econ)</label>
              <SyncInput
                id="prop-edge-price"
                className="input mono"
                type="number"
                step="any"
                min="0"
                value={edge.economic_value ?? ""}
                onValueChange={(raw, el) => {
                  const trimmed = raw.trim();
                  const v = trimmed === "" ? null : Number(trimmed);
                  if (trimmed !== "" && (v === null || !Number.isFinite(v) || v < 0)) {
                    el.value = String(edge.economic_value ?? "");
                    bridge?.notifyToast("Price per unit cannot be negative.");
                    return;
                  }
                  bridge?.mutate((d) => {
                    const target = d.edges[edgeIndex] as ExtEdge | undefined;
                    if (target) target.economic_value = v;
                  });
                }}
              />
            </div>
          </div>

          <div className="field-row">
            <div className="field m-0">
              <label htmlFor="prop-edge-dist">Uncertainty</label>
              <select
                ref={distRef}
                id="prop-edge-dist"
                className="select"
                defaultValue={edge.uncertainty?.distribution || ""}
                onChange={() => syncUnc(false)}
              >
                <option value="">Default (10% SD)</option>
                <option value="lognormal">Lognormal</option>
                <option value="normal">Normal</option>
                <option value="uniform">Uniform</option>
                <option value="triangular">Triangular</option>
              </select>
            </div>
            <div className="field m-0">
              <label htmlFor="prop-edge-sd">SD %</label>
              <input
                ref={sdRef}
                id="prop-edge-sd"
                className="input mono"
                type="number"
                step="1"
                min="0"
                max="200"
                defaultValue={edge.uncertainty?.sd_pct ?? sdDefault}
                onChange={() => syncUnc(true)}
              />
            </div>
          </div>

          <div className="border-t border-dashed border-[var(--border)] pt-1.5">
            <div className="mb-1 text-[0.72rem] text-[var(--text-secondary)]">
              Pedigree DQI (1=best, 5=poor; reads pedigree_matrix.csv)
            </div>
            <div className="mb-1.5 grid grid-cols-5 gap-1">
              {[dqiRelRef, dqiCompRef, dqiTempRef, dqiGeoRef, dqiTechRef].map((r, i) => (
                <input
                  key={i}
                  ref={r}
                  className="input mono px-1 py-0.5 text-[0.74rem]"
                  type="number"
                  min="1"
                  max="5"
                  defaultValue={dqiDefault}
                />
              ))}
            </div>
            <button
              id="btn-apply-dqi"
              className="btn btn-sm w-full"
              type="button"
              onClick={async () => {
                const score = {
                  reliability: Number(dqiRelRef.current?.value) || dqiDefault,
                  completeness: Number(dqiCompRef.current?.value) || dqiDefault,
                  temporal: Number(dqiTempRef.current?.value) || dqiDefault,
                  geographical: Number(dqiGeoRef.current?.value) || dqiDefault,
                  technological: Number(dqiTechRef.current?.value) || dqiDefault,
                };
                try {
                  const resp = await requestJson<{
                    results?: Array<{ uncertainty?: ExtEdge["uncertainty"]; gsd95?: number; sd_pct?: number }>;
                  }>("/api/quality", {
                    method: "POST",
                    body: JSON.stringify({ scores: [score] }),
                  });
                  const item = resp.results?.[0];
                  if (!item) return;
                  bridge?.mutate((d) => {
                    const target = d.edges[edgeIndex] as ExtEdge | undefined;
                    if (target) target.uncertainty = item.uncertainty || null;
                  });
                  bridge?.notifyToast(
                    `Applied Pedigree uncertainty (GSD95=${item.gsd95}, SD=${item.sd_pct}%).`,
                  );
                } catch (err) {
                  bridge?.notifyToast(err instanceof Error ? err.message : "Failed DQI check");
                }
              }}
            >
              Compute SD% from DQI Pedigree
            </button>
          </div>

          <div className="border-t border-dashed border-[var(--border)] pt-1.5">
            <div className="mb-1 text-[0.72rem] text-[var(--text-secondary)]">
              Capital Amortization: f = facilities / (annual × years)
            </div>
            <div className="mb-1.5 grid grid-cols-3 gap-1">
              <input
                ref={infraFacRef}
                className="input mono px-1 py-0.5 text-[0.74rem]"
                type="number"
                min="0.0001"
                step="any"
                defaultValue={infraFacilitiesDefault}
                placeholder="Fac."
              />
              <input
                ref={infraAnnRef}
                className="input mono px-1 py-0.5 text-[0.74rem]"
                type="number"
                min="0.0001"
                step="any"
                defaultValue={infraAnnualDefault}
                placeholder="Annual"
              />
              <input
                ref={infraYearsRef}
                className="input mono px-1 py-0.5 text-[0.74rem]"
                type="number"
                min="0.1"
                step="any"
                defaultValue={infraLifetimeDefault}
                placeholder="Years"
              />
            </div>
            <button
              id="btn-apply-infra"
              className="btn btn-sm w-full"
              type="button"
              onClick={async () => {
                const facilities = Number(infraFacRef.current?.value);
                const annual_production = Number(infraAnnRef.current?.value);
                const lifetime_years = Number(infraYearsRef.current?.value);
                if (!(facilities > 0 && annual_production > 0 && lifetime_years > 0)) {
                  bridge?.notifyToast("Facilities, annual output, and lifetime must be positive.");
                  return;
                }
                try {
                  const resp = await requestJson<{ amortized_per_unit: number }>(
                    "/api/helpers/infrastructure-amortization",
                    {
                      method: "POST",
                      body: JSON.stringify({
                        facilities,
                        annual_production,
                        lifetime_years,
                        production_unit: edge.unit || "unit",
                      }),
                    },
                  );
                  bridge?.mutate((d) => {
                    const target = d.edges[edgeIndex];
                    if (!target) return;
                    target.amount = resp.amortized_per_unit;
                    target.source = `Amortized capital (${facilities} / (${annual_production} × ${lifetime_years} yr))`;
                  });
                  bridge?.notifyToast(
                    `Applied amortized share: ${resp.amortized_per_unit.toExponential(3)} per ${edge.unit || "unit"}`,
                  );
                } catch (err) {
                  bridge?.notifyToast(err instanceof Error ? err.message : "Failed calculation");
                }
              }}
            >
              Apply Amortized Flow Share
            </button>
          </div>
        </div>
      </details>

      <button
        id="prop-edge-delete"
        className="btn btn-sm btn-danger mt-1.5 w-full"
        type="button"
        onClick={() => bridge?.deleteEdge(edgeIndex)}
      >
        Delete Flow
      </button>
    </>
  );
}

export function EdgeGroupInspector({
  diagram,
  groupKey,
}: {
  diagram: ProjectDiagram;
  groupKey: string;
}) {
  const bridge = window.__ECOLENS_WORKSPACE_BRIDGE__;
  const [fromId, toId] = String(groupKey).split("->");
  const matches = diagram.edges
    .map((e, idx) => ({ e, idx }))
    .filter(({ e }) => e.from === fromId && e.to === toId);

  if (!matches.length) return null;
  const allEmissions = matches.every(({ e }) => e.kind === "emission");

  return (
    <>
      <div className="mb-2.5 text-[0.78rem] text-[var(--text-muted)]">
        <strong>{fromId}</strong> → <strong>{toId}</strong>
      </div>
      <div className="palette-group">
        <div className="palette-group-title">
          {allEmissions ? "Emissions" : "Links"} ({matches.length})
        </div>
        {matches.map(({ e, idx }) => (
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
        ))}
      </div>
    </>
  );
}
