import { useState } from "react";
import { requestJson } from "../../api/client";
import { SyncCheckbox, SyncInput, SyncSelect, SyncTextarea } from "./SyncControls";
import { type WorkspaceLibraryData, useWorkspaceStore } from "./workspaceStore";
import type { ProjectDiagram } from "../../api/types";

type ExtProject = ProjectDiagram["project"] & {
  description?: string;
  intended_application?: string | null;
  reasons_for_study?: string | null;
  intended_audience?: string | null;
  comparative_assertion?: boolean;
  critical_review_type?: string | null;
  energy_balance_tolerance_pct?: number;
  cut_off_criteria?: string | null;
  assumptions_limitations?: string | null;
  conclusions_recommendations?: string | null;
  normalization_factors?: Record<string, number>;
  weighting_factors?: Record<string, number>;
  grouping_labels?: Record<string, string>;
};

interface ParamDef {
  name: string;
  value: number;
  min_value?: number | null;
  max_value?: number | null;
  unit?: string | null;
}

function fmtNum(v: unknown): string {
  const num = Number(v);
  if (!Number.isFinite(num)) return "0";
  return Math.abs(num) >= 1000
    ? num.toLocaleString(undefined, { maximumFractionDigits: 1 })
    : num.toLocaleString(undefined, { maximumFractionDigits: 3 });
}

export function ProjectInspector({
  diagram,
  library,
}: {
  diagram: ProjectDiagram;
  library: WorkspaceLibraryData;
}) {
  const bridge = window.__ECOLENS_WORKSPACE_BRIDGE__;
  const project = diagram.project as ExtProject;
  const fuNodeId = (project.functional_unit as { node?: string }).node || "";
  const productTargets = diagram.nodes.filter(
    (n) => ["product", "process", "source", "transport"].includes(n.type) || n.id === fuNodeId,
  );
  const normMap = project.normalization_factors || {};
  const weightMap = project.weighting_factors || {};
  const groupMap = project.grouping_labels || {};
  const params = (diagram.parameters || []) as unknown as ParamDef[];
  const runtimeDefaults = useWorkspaceStore((s) => s.runtimeDefaults);
  const defaultTol = Number(runtimeDefaults?.energy_balance_tolerance_pct ?? 10);
  const [liveTarget, setLiveTarget] = useState("GB_LIVE");
  const [fetchingGrid, setFetchingGrid] = useState(false);
  const [liveStatus, setLiveStatus] = useState<string>("");

  const handleFetchLiveGrid = async () => {
    setFetchingGrid(true);
    setLiveStatus("");
    try {
      const data = await requestJson<{
        entity?: string;
        period?: string;
        co2_per_mwh: number;
        source: string;
      }>(`/api/library/grid-live?target=${encodeURIComponent(liveTarget)}`);
      bridge?.mutate((d) => {
        d.project.custom_grid_co2_per_mwh = Number(data.co2_per_mwh);
        d.project.custom_grid_source = data.source;
        d.project.grid_region = liveTarget.toLowerCase() === "gb_live" ? "united_kingdom" : (d.project.grid_region || null);
      });
      setLiveStatus(`${data.entity || liveTarget}: ${fmtNum(data.co2_per_mwh)} kg/MWh (${data.period || "live"})`);
      bridge?.notifyToast(`Fetched live grid factor: ${fmtNum(data.co2_per_mwh)} kg CO2e/MWh`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Live grid fetch failed";
      setLiveStatus(msg);
      bridge?.notifyToast(msg);
    } finally {
      setFetchingGrid(false);
    }
  };

  return (
    <>
      <div className="field">
        <label htmlFor="prop-proj-name">Project name</label>
        <SyncInput
          id="prop-proj-name"
          className="input"
          type="text"
          value={project.name}
          onValueChange={(val) =>
            bridge?.mutate((d) => {
              d.project.name = val.trim() || "Untitled";
            })
          }
        />
      </div>

      <div className="field">
        <label htmlFor="prop-fu-node">Functional unit target node</label>
        <SyncSelect
          id="prop-fu-node"
          className="select"
          value={fuNodeId}
          onValueChange={(val) =>
            bridge?.mutate((d) => {
              (d.project.functional_unit as { node?: string }).node = val;
            })
          }
        >
          {productTargets.map((n) => (
            <option key={n.id} value={n.id}>
              {n.name} ({n.type})
            </option>
          ))}
        </SyncSelect>
      </div>

      <div className="field-row">
        <div className="field">
          <label htmlFor="prop-fu-amount">Amount</label>
          <SyncInput
            id="prop-fu-amount"
            className="input mono"
            type="number"
            min="0.0001"
            step="any"
            value={project.functional_unit.amount}
            onValueChange={(raw, el) => {
              const val = Number(raw);
              if (Number.isFinite(val) && val > 0) {
                bridge?.mutate((d) => {
                  d.project.functional_unit.amount = val;
                });
              } else {
                el.value = String(project.functional_unit.amount);
                bridge?.notifyToast("Functional unit amount must be greater than zero.");
              }
            }}
          />
        </div>
        <div className="field">
          <label htmlFor="prop-fu-unit">Unit</label>
          <SyncSelect
            id="prop-fu-unit"
            className="select"
            value={project.functional_unit.unit}
            onValueChange={(val) =>
              bridge?.mutate((d) => {
                d.project.functional_unit.unit = val;
              })
            }
          >
            {library.units.map((u) => (
              <option key={u.symbol} value={u.symbol}>
                {u.symbol} — {u.name}
              </option>
            ))}
          </SyncSelect>
        </div>
      </div>

      <div className="field">
        <label htmlFor="prop-method">Impact method</label>
        <SyncSelect
          id="prop-method"
          className="select"
          value={project.method || ""}
          onValueChange={(val) => {
            if (!val) return;
            bridge?.mutate((d) => {
              d.project.method = val;
            });
          }}
        >
          {!project.method && <option value="">Select impact method…</option>}
          {library.methods.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name} ({m.unit})
            </option>
          ))}
        </SyncSelect>
      </div>

      <div className="field">
        <label htmlFor="prop-scope">System boundary scope</label>
        <SyncSelect
          id="prop-scope"
          className="select"
          value={project.scope || ""}
          onValueChange={(val) =>
            bridge?.mutate((d) => {
              d.project.scope = val || "";
            })
          }
        >
          <option value="">All nodes (unfiltered)</option>
          {library.scopes.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </SyncSelect>
      </div>

      <div className="field">
        <label htmlFor="prop-grid-region">Electricity grid region</label>
        <SyncSelect
          id="prop-grid-region"
          className="select"
          value={project.grid_region || ""}
          onValueChange={(val) =>
            bridge?.mutate((d) => {
              d.project.grid_region = val || null;
            })
          }
        >
          <option value="">Default (server / global average)</option>
          {library.gridRegions.map((g) => (
            <option key={g.region} value={g.region}>
              {g.region.replace(/_/g, " ")} ({fmtNum(g.co2_per_mwh)} kg/MWh)
            </option>
          ))}
        </SyncSelect>
      </div>

      <details
        data-prop-section="custom-grid"
        open={project.custom_grid_co2_per_mwh != null}
        className="my-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-2"
      >
        <summary className="cursor-pointer text-[0.8rem] font-semibold">
          Custom / Live Electricity Factor
        </summary>
        <div className="mt-2 grid gap-2">
          <div className="field mb-0">
            <label htmlFor="live-grid-target">Fetch latest live data</label>
            <div className="flex gap-1.5">
              <select
                id="live-grid-target"
                className="select flex-1 min-w-0 text-xs"
                value={liveTarget}
                onChange={(e) => setLiveTarget(e.target.value)}
              >
                <option value="GB_LIVE">UK National Grid (Live 30-min NESO)</option>
                <option value="IND">India (OWID/Ember Latest)</option>
                <option value="USA">United States (OWID/Ember Latest)</option>
                <option value="CHN">China (OWID/Ember Latest)</option>
                <option value="OWID_EU27">European Union 27 (OWID/Ember Latest)</option>
                <option value="DEU">Germany (OWID/Ember Latest)</option>
                <option value="FRA">France (OWID/Ember Latest)</option>
                <option value="JPN">Japan (OWID/Ember Latest)</option>
                <option value="AUS">Australia (OWID/Ember Latest)</option>
                <option value="CAN">Canada (OWID/Ember Latest)</option>
                <option value="NOR">Norway (OWID/Ember Latest)</option>
                <option value="SWE">Sweden (OWID/Ember Latest)</option>
                <option value="CHE">Switzerland (OWID/Ember Latest)</option>
                <option value="OWID_WRL">World Average (OWID/Ember Latest)</option>
              </select>
              <button
                id="btn-fetch-live-grid"
                className="btn btn-sm"
                type="button"
                disabled={fetchingGrid}
                onClick={() => void handleFetchLiveGrid()}
              >
                {fetchingGrid ? "Fetching…" : "Fetch"}
              </button>
            </div>
            {liveStatus && (
              <div className="mt-1 text-[11px] text-[var(--text-secondary)]">{liveStatus}</div>
            )}
          </div>

          <div className="field mb-0">
            <label htmlFor="prop-custom-grid-co2">Custom override (kg CO2e/MWh)</label>
            <div className="flex gap-1.5">
              <SyncInput
                id="prop-custom-grid-co2"
                className="input mono flex-1 min-w-0"
                type="number"
                min="0"
                step="any"
                placeholder="e.g. 670.1 or 0 for zero"
                value={project.custom_grid_co2_per_mwh ?? ""}
                onValueChange={(raw) => {
                  const trimmed = raw.trim();
                  if (!trimmed) {
                    bridge?.mutate((d) => {
                      d.project.custom_grid_co2_per_mwh = null;
                    });
                    return;
                  }
                  const val = Number(trimmed);
                  if (Number.isFinite(val) && val >= 0) {
                    bridge?.mutate((d) => {
                      d.project.custom_grid_co2_per_mwh = val;
                    });
                  }
                }}
              />
              {project.custom_grid_co2_per_mwh != null && (
                <button
                  id="btn-clear-custom-grid"
                  className="btn btn-sm"
                  type="button"
                  onClick={() => {
                    bridge?.mutate((d) => {
                      d.project.custom_grid_co2_per_mwh = null;
                      d.project.custom_grid_source = null;
                    });
                    setLiveStatus("");
                  }}
                >
                  Clear
                </button>
              )}
            </div>
          </div>

          <div className="field mb-0">
            <label htmlFor="prop-custom-grid-source">Custom factor source / year</label>
            <SyncInput
              id="prop-custom-grid-source"
              className="input text-xs"
              type="text"
              placeholder="e.g. Utility PPA / CEA v20 / eGRID SRMW"
              value={project.custom_grid_source || ""}
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  d.project.custom_grid_source = val.trim() || null;
                })
              }
            />
          </div>
        </div>
      </details>

      <details
        data-prop-section="notes"
        className="my-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-2"
      >
        <summary className="cursor-pointer text-[0.8rem] font-semibold">
          Notes &amp; Project Description
        </summary>
        <div className="field mt-2 mb-0">
          <label htmlFor="prop-proj-desc">Notes / scope</label>
          <SyncTextarea
            id="prop-proj-desc"
            className="textarea"
            rows={3}
            value={project.description || ""}
            onValueChange={(val) =>
              bridge?.mutate((d) => {
                (d.project as ExtProject).description = val;
              })
            }
          />
        </div>
      </details>

      <details
        data-prop-section="iso"
        className="my-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-2"
      >
        <summary className="cursor-pointer text-[0.8rem] font-semibold">
          ISO 14040 Goal, Scope &amp; Interpretation
        </summary>
        <div className="mt-2 grid gap-2">
          <div className="field m-0">
            <label htmlFor="prop-iso-app">Intended application</label>
            <SyncInput
              id="prop-iso-app"
              className="input"
              value={project.intended_application || ""}
              placeholder="e.g. Hotspot screening / Eco-design"
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  (d.project as ExtProject).intended_application = val.trim() || null;
                })
              }
            />
          </div>
          <div className="field m-0">
            <label htmlFor="prop-iso-reason">Reason for carrying out study</label>
            <SyncInput
              id="prop-iso-reason"
              className="input"
              value={project.reasons_for_study || ""}
              placeholder="e.g. Internal comparison of process routes"
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  (d.project as ExtProject).reasons_for_study = val.trim() || null;
                })
              }
            />
          </div>
          <div className="field m-0">
            <label htmlFor="prop-iso-audience">Intended audience</label>
            <SyncInput
              id="prop-iso-audience"
              className="input"
              value={project.intended_audience || ""}
              placeholder="e.g. Engineering team / Public"
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  (d.project as ExtProject).intended_audience = val.trim() || null;
                })
              }
            />
          </div>
          <label className="flex cursor-pointer items-center gap-1.5 text-xs">
            <SyncCheckbox
              id="prop-iso-comp"
              checked={Boolean(project.comparative_assertion)}
              onCheckedChange={(checked) =>
                bridge?.mutate((d) => {
                  (d.project as ExtProject).comparative_assertion = checked;
                })
              }
            />
            <span>Public comparative assertion (ISO 14044)</span>
          </label>
          <div className="field-row">
            <div className="field m-0">
              <label htmlFor="prop-iso-review">Critical review</label>
              <SyncSelect
                id="prop-iso-review"
                className="select"
                value={project.critical_review_type || ""}
                onValueChange={(val) =>
                  bridge?.mutate((d) => {
                    (d.project as ExtProject).critical_review_type = val || null;
                  })
                }
              >
                <option value="">None declared</option>
                <option value="internal">Internal expert review</option>
                <option value="external">External expert review</option>
                <option value="panel">3rd-party panel (ISO 14044 §6.3)</option>
              </SyncSelect>
            </div>
            <div className="field m-0">
              <label htmlFor="prop-iso-tol">Energy tol. %</label>
              <SyncInput
                id="prop-iso-tol"
                className="input mono"
                type="number"
                min="0.1"
                max="100"
                step="0.5"
                value={project.energy_balance_tolerance_pct ?? defaultTol}
                onValueChange={(raw, el) => {
                  const val = Number(raw);
                  if (Number.isFinite(val) && val > 0) {
                    bridge?.mutate((d) => {
                      (d.project as ExtProject).energy_balance_tolerance_pct = val;
                    });
                  } else {
                    el.value = String(project.energy_balance_tolerance_pct ?? defaultTol);
                    bridge?.notifyToast("Energy balance tolerance must be greater than zero.");
                  }
                }}
              />
            </div>
          </div>
          <div className="field m-0">
            <label htmlFor="prop-iso-cutoff">Cut-off criteria</label>
            <SyncInput
              id="prop-iso-cutoff"
              className="input"
              value={project.cut_off_criteria || ""}
              placeholder="e.g. <1% mass, energy & env. significance"
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  (d.project as ExtProject).cut_off_criteria = val.trim() || null;
                })
              }
            />
          </div>
          <div className="field m-0">
            <label htmlFor="prop-iso-assume">Assumptions &amp; limitations</label>
            <SyncTextarea
              id="prop-iso-assume"
              className="textarea"
              rows={2}
              value={project.assumptions_limitations || ""}
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  (d.project as ExtProject).assumptions_limitations = val.trim() || null;
                })
              }
            />
          </div>
          <div className="field m-0">
            <label htmlFor="prop-iso-concl">Conclusions &amp; recommendations</label>
            <SyncTextarea
              id="prop-iso-concl"
              className="textarea"
              rows={2}
              value={project.conclusions_recommendations || ""}
              onValueChange={(val) =>
                bridge?.mutate((d) => {
                  (d.project as ExtProject).conclusions_recommendations = val.trim() || null;
                })
              }
            />
          </div>
        </div>
      </details>

      <details
        data-prop-section="norm-weight"
        className="my-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-2"
      >
        <summary className="cursor-pointer text-[0.8rem] font-semibold">
          Normalization, Grouping &amp; Weighting
        </summary>
        <div className="mt-2 grid gap-1.5">
          <div className="text-[0.72rem] leading-snug text-[var(--text-secondary)]">
            Optional LCIA step: NEB = EB / N, TNEB = Σ(W × NEB). Enter literature/user values below.
          </div>
          {library.methods.map((m) => (
            <div
              key={m.id}
              className="rounded-md border border-[var(--border)] bg-[var(--bg-elevated)] p-1.5"
            >
              <div className="mb-1 text-[0.72rem] font-semibold text-[var(--text-primary)]">
                {m.name}{" "}
                <span className="font-normal text-[var(--text-muted)]">({m.unit})</span>
              </div>
              <div className="grid grid-cols-[1fr_0.75fr_0.9fr] gap-1">
                <SyncInput
                  className="input mono px-1.5 py-0.5 text-[0.72rem]"
                  type="number"
                  min="0"
                  step="any"
                  value={normMap[m.id] ?? ""}
                  placeholder="Norm N"
                  onValueChange={(raw, el) => {
                    const trimmed = raw.trim();
                    const val = trimmed === "" ? null : Number(trimmed);
                    if (trimmed !== "" && (val === null || !Number.isFinite(val) || val <= 0)) {
                      el.value = String(normMap[m.id] ?? "");
                      bridge?.notifyToast("Normalization baseline N must be greater than zero.");
                      return;
                    }
                    bridge?.mutate((d) => {
                      const p = d.project as ExtProject;
                      p.normalization_factors = p.normalization_factors || {};
                      if (val !== null) p.normalization_factors[m.id] = val;
                      else delete p.normalization_factors[m.id];
                    });
                  }}
                />
                <SyncInput
                  className="input mono px-1.5 py-0.5 text-[0.72rem]"
                  type="number"
                  min="0"
                  step="any"
                  value={weightMap[m.id] ?? ""}
                  placeholder="Wt W"
                  onValueChange={(raw, el) => {
                    const trimmed = raw.trim();
                    const val = trimmed === "" ? null : Number(trimmed);
                    if (trimmed !== "" && (val === null || !Number.isFinite(val) || val < 0)) {
                      el.value = String(weightMap[m.id] ?? "");
                      bridge?.notifyToast("Weighting factor W cannot be negative.");
                      return;
                    }
                    bridge?.mutate((d) => {
                      const p = d.project as ExtProject;
                      p.weighting_factors = p.weighting_factors || {};
                      if (val !== null) p.weighting_factors[m.id] = val;
                      else delete p.weighting_factors[m.id];
                    });
                  }}
                />
                <SyncInput
                  className="input px-1.5 py-0.5 text-[0.72rem]"
                  type="text"
                  value={groupMap[m.id] || ""}
                  placeholder="Group"
                  onValueChange={(raw) =>
                    bridge?.mutate((d) => {
                      const p = d.project as ExtProject;
                      p.grouping_labels = p.grouping_labels || {};
                      const cleaned = raw.trim();
                      if (cleaned) p.grouping_labels[m.id] = cleaned;
                      else delete p.grouping_labels[m.id];
                    })
                  }
                />
              </div>
            </div>
          ))}
          <div className="flex gap-1.5 pt-1">
            <button
              id="btn-equal-weights"
              className="btn btn-sm flex-1"
              type="button"
              onClick={() => {
                bridge?.mutate((d) => {
                  const p = d.project as ExtProject;
                  p.weighting_factors = {};
                  library.methods.forEach((m) => {
                    p.weighting_factors![m.id] = 1.0;
                  });
                });
                bridge?.notifyToast(
                  `Applied equal weighting (W = 1) across ${library.methods.length} impact categories.`,
                );
              }}
            >
              Set Equal Weights (W=1)
            </button>
            <button
              id="btn-clear-norm-weights"
              className="btn btn-sm btn-ghost"
              type="button"
              onClick={() => {
                bridge?.mutate((d) => {
                  const p = d.project as ExtProject;
                  p.normalization_factors = {};
                  p.weighting_factors = {};
                  p.grouping_labels = {};
                });
                bridge?.notifyToast("Cleared normalization, grouping, and weighting entries.");
              }}
            >
              Clear
            </button>
          </div>
        </div>
      </details>

      <details
        data-prop-section="parameters"
        className="my-2 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-2"
      >
        <summary className="cursor-pointer text-[0.8rem] font-semibold">
          Model Parameters ({params.length})
        </summary>
        <div className="mt-2 grid gap-1.5">
          {params.map((p, idx) => (
            <div
              key={`${p.name}-${idx}`}
              className="grid grid-cols-[1.2fr_0.9fr_0.7fr_auto] items-center gap-1"
            >
              <SyncInput
                className="input mono px-1.5 py-1 text-[0.76rem]"
                value={p.name}
                placeholder="name"
                onValueChange={(raw, el) => {
                  const clean = raw.trim().replace(/[^A-Za-z0-9_]/g, "_");
                  if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(clean)) {
                    el.value = p.name;
                    bridge?.notifyToast(
                      "Parameter name must start with a letter or underscore (e.g. gas_use).",
                    );
                    return;
                  }
                  bridge?.mutate((d) => {
                    if (d.parameters?.[idx]) (d.parameters[idx] as unknown as ParamDef).name = clean;
                  });
                }}
              />
              <SyncInput
                className="input mono px-1.5 py-1 text-[0.76rem]"
                type="number"
                step="any"
                value={p.value}
                onValueChange={(raw, el) => {
                  const v = Number(raw);
                  if (!Number.isFinite(v)) {
                    el.value = String(p.value);
                    bridge?.notifyToast("Parameter value must be numeric.");
                    return;
                  }
                  bridge?.mutate((d) => {
                    const target = d.parameters?.[idx] as unknown as ParamDef | undefined;
                    if (!target) return;
                    target.value = v;
                    if (target.min_value == null) target.min_value = v * 0.8;
                    if (target.max_value == null) target.max_value = v * 1.2;
                  });
                }}
              />
              <SyncInput
                className="input px-1.5 py-1 text-[0.76rem]"
                value={p.unit || ""}
                placeholder="unit"
                onValueChange={(raw) =>
                  bridge?.mutate((d) => {
                    if (d.parameters?.[idx]) {
                      (d.parameters[idx] as unknown as ParamDef).unit = raw.trim() || null;
                    }
                  })
                }
              />
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                title="Remove parameter"
                onClick={() =>
                  bridge?.mutate((d) => {
                    if (d.parameters) d.parameters.splice(idx, 1);
                  })
                }
              >
                ✕
              </button>
            </div>
          ))}
          <button
            id="prop-add-param"
            className="btn btn-sm"
            type="button"
            onClick={() =>
              bridge?.mutate((d) => {
                d.parameters = d.parameters || [];
                let n = d.parameters.length + 1;
                while (d.parameters.some((x) => x.name === `param_${n}`)) n += 1;
                d.parameters.push({ name: `param_${n}`, value: 1.0, min_value: 0.5, max_value: 1.5 });
              })
            }
          >
            + Add Parameter
          </button>
        </div>
      </details>

      <p className="text-[0.78rem] leading-relaxed text-[var(--text-muted)]">
        Tip: Click any box or flow pill on the canvas to edit its properties, or double-click a flow
        pill to type an amount directly.
      </p>
    </>
  );
}
