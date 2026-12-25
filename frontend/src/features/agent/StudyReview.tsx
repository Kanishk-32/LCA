import { GitCompare, ListChecks, RefreshCw } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { requestJson } from "../../api/client";
import type { AgentSession } from "../../api/types";
import type { AgentQuestion, Measurement } from "./agentTypes";

type Evidence = "estimate" | "measured" | "supplier" | "default";

interface AnswerDraft {
  value: string;
  unit: string;
  evidence: Evidence;
  note: string;
}

interface ReviewAnswer {
  qid: string;
  value: string | number;
  unit?: string;
  origin: "user" | "default";
  evidence: string;
  measured: boolean;
}

function initialDrafts(questions: AgentQuestion[], answers: AgentSession["answers"]): Record<string, AnswerDraft> {
  const byId = new Map((answers || []).map((a) => [a.qid, a]));
  return Object.fromEntries(questions.map((q) => {
    const saved = byId.get(q.id);
    return [q.id, {
      value: String(saved?.value ?? q.default?.value ?? ""),
      unit: saved?.unit || q.default?.unit || q.unit_options?.[0] || "",
      evidence: saved?.measured ? "measured" : saved?.origin === "user" ? "estimate" : "default",
      note: saved?.evidence || "",
    }];
  }));
}

export function InputReview({
  questions, answers, busy, onApply,
}: {
  questions: AgentQuestion[];
  answers: AgentSession["answers"];
  busy: boolean;
  onApply: (answers: ReviewAnswer[]) => void;
}) {
  const [drafts, setDrafts] = useState<Record<string, AnswerDraft>>(() => initialDrafts(questions, answers));
  const [error, setError] = useState("");
  useEffect(() => setDrafts(initialDrafts(questions, answers)), [questions, answers]);
  if (!questions.length) return null;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const out: ReviewAnswer[] = [];
    for (const q of questions) {
      const d = drafts[q.id] ?? initialDrafts([q], answers)[q.id];
      const useDefault = d.evidence === "default";
      const raw = useDefault ? q.default?.value : d.value.trim();
      if (raw === undefined || raw === null || raw === "") {
        setError(`Enter a value or choose a default for: ${q.text}`);
        return;
      }
      const numeric = q.type === "number" || q.type === "range";
      const value = numeric ? Number(raw) : String(raw);
      if (numeric && !Number.isFinite(value)) {
        setError(`Enter a number for: ${q.text}`);
        return;
      }
      if (!useDefault && d.evidence === "measured" && !d.note.trim()) {
        setError(`Add a meter, record, or document name for measured input: ${q.text}`);
        return;
      }
      out.push({
        qid: q.id, value: value as string | number,
        unit: useDefault ? q.default?.unit : d.unit || undefined,
        origin: useDefault ? "default" : "user",
        evidence: useDefault ? "" : `${d.evidence === "supplier" ? "Supplier: " : ""}${d.note.trim()}`,
        measured: !useDefault && d.evidence === "measured",
      });
    }
    setError("");
    onApply(out);
  };

  return (
    <details className="agent-card" id="agent-input-review">
      <summary className="agent-card-title cursor-pointer">
        <span><ListChecks className="mr-1 inline h-3.5 w-3.5" />Review all inputs ({questions.length})</span>
        <span className="agent-stage-tag">Edit &amp; rebuild</span>
      </summary>
      <form className="mt-2 flex flex-col gap-2" onSubmit={submit}>
        {questions.map((q) => {
          const d = drafts[q.id] ?? initialDrafts([q], answers)[q.id];
          const set = (patch: Partial<AnswerDraft>) => setDrafts((prev) => ({ ...prev, [q.id]: { ...prev[q.id], ...patch } }));
          const isDefault = d.evidence === "default";
          return (
            <div key={q.id} className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] p-2">
              <div className="text-[11px] font-semibold">{q.text}</div>
              {q.why && <div className="mt-0.5 text-[10.5px] text-[var(--text-secondary)]">{q.why}</div>}
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {q.type === "choice" && q.choices?.length ? (
                  <select aria-label={q.text} className="select min-w-0 flex-1" value={isDefault ? String(q.default?.value ?? "") : d.value} disabled={busy}
                    onChange={(e) => set({ value: e.target.value, evidence: d.evidence === "default" ? "estimate" : d.evidence })}>
                    {q.choices.map((ch) => <option key={ch.id} value={ch.id}>{ch.label}</option>)}
                  </select>
                ) : (
                  <input aria-label={q.text} className="input mono min-w-0 flex-1" type={q.type === "number" || q.type === "range" ? "number" : "text"}
                    step="any" value={isDefault ? String(q.default?.value ?? "") : d.value} disabled={busy}
                    onChange={(e) => set({ value: e.target.value, evidence: d.evidence === "default" ? "estimate" : d.evidence })} />
                )}
                {q.unit_options?.length ? (
                  <select className="select w-20" value={d.unit} disabled={busy}
                    onChange={(e) => set({ unit: e.target.value, evidence: d.evidence === "default" ? "estimate" : d.evidence })}>
                    {q.unit_options.map((u) => <option key={u} value={u}>{u}</option>)}
                  </select>
                ) : null}
                <select className="select w-28" value={d.evidence} disabled={busy}
                  onChange={(e) => set({ evidence: e.target.value as Evidence })} aria-label="Evidence type">
                  <option value="default">Use default</option>
                  <option value="estimate">My estimate</option>
                  <option value="supplier">Supplier doc</option>
                  <option value="measured">Measured</option>
                </select>
              </div>
              {!isDefault && (
                <input className="input mt-1.5 w-full text-[11px]" placeholder="Source / meter / record (required for measured)"
                  value={d.note} disabled={busy} onChange={(e) => set({ note: e.target.value })} />
              )}
            </div>
          );
        })}
        {error && <div className="text-[11px] text-[var(--emission)]">{error}</div>}
        <button className="btn btn-sm btn-primary" type="submit" disabled={busy}>
          Apply all &amp; rebuild
        </button>
      </form>
    </details>
  );
}

export function MeasureNext({
  measurements, busy, onMeasure,
}: {
  measurements: Measurement[] | null;
  busy: boolean;
  onMeasure: () => void;
}) {
  const download = () => {
    if (!measurements?.length) return;
    const esc = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const rows = [
      ["input", "current", "unit", "sensitivity_swing", "impact_unit", "basis", "source", "replacement_value", "reporting_period", "evidence"],
      ...measurements.map((m) => [m.name, m.current, m.unit, m.swing, m.impact_unit, m.basis, m.source || "", "", "", ""]),
    ];
    const blob = new Blob([rows.map((r) => r.map(esc).join(",")).join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = "ecolens-measurement-request.csv"; a.click();
    URL.revokeObjectURL(url);
  };
  return (
    <div className="agent-sub-section border-t border-dashed border-[var(--border)] pt-1.5" id="agent-measure-card">
      <button id="agent-measure-next" className="btn btn-sm" type="button" disabled={busy} onClick={onMeasure}>
        <RefreshCw className="h-3 w-3" />What should I measure next?
      </button>
      {measurements !== null && (
        <div id="agent-priorities" className="mt-1.5 flex flex-col gap-1">
          {measurements.length ? (
            <>
              <div className="text-[10.5px] text-[var(--text-muted)]">
                One-at-a-time sensitivity tests, not probabilities. Verify before reporting.
              </div>
              {measurements.map((m) => (
                <div key={m.name} className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] p-1.5 text-[10.5px]">
                  <div className="flex justify-between gap-2 font-semibold">
                    <span className="truncate">{m.name}</span>
                    <span className="mono shrink-0">Swing: {m.swing.toPrecision(3)} {m.impact_unit}</span>
                  </div>
                  <div className="text-[var(--text-secondary)]">
                    Current {m.current} {m.unit} · {m.basis} ({m.low.toPrecision(3)}–{m.high.toPrecision(3)} {m.unit})
                  </div>
                  {m.source && <div className="text-[var(--text-muted)]">{m.source}</div>}
                </div>
              ))}
              <button className="btn btn-sm btn-ghost" type="button" onClick={download}>Download measurement request (CSV)</button>
            </>
          ) : (
            <div className="text-[10.5px] text-[var(--text-secondary)]">
              No sensitive inputs with usable ranges found. Check missing inventory or add parameter bounds.
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function ModelChanges({ session }: { session: AgentSession }) {
  const logs = session.log || [];
  const assumptions = session.assumptions || [];
  if (!logs.length && !assumptions.length) return null;
  return (
    <details className="agent-card" id="agent-trace-card">
      <summary className="agent-card-title cursor-pointer">
        <span>How I built this / changes ({logs.length})</span>
        <span className="agent-stage-tag">Trace</span>
      </summary>
      <div className="mt-1.5 flex flex-col gap-1 text-[10.5px]">
        {logs.slice(-10).reverse().map((l, i) => (
          <div key={`${l.step}-${i}`} className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-2 py-1">
            <span className="font-semibold">{l.step}</span>
            <span className="text-[var(--text-secondary)]"> — {l.summary}</span>
          </div>
        ))}
        {assumptions.slice(0, 8).map((a) => (
          <div key={a.id} className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-2 py-1">
            <span className="font-semibold">{a.id}: {String(a.value)} {a.unit || ""}</span>
            <div className="text-[var(--text-secondary)]">{a.source}</div>
          </div>
        ))}
      </div>
    </details>
  );
}

interface Comparison {
  baseline_name: string;
  alternative_name: string;
  impact_unit: string;
  baseline_impact: number;
  alternative_impact: number;
  delta_impact: number;
  delta_pct?: number | null;
  comparable: boolean;
  compatibility_warnings: string[];
  change_summary: string[];
}

export function CompareBaseline({ busy }: { busy: boolean }) {
  const [result, setResult] = useState<Comparison | null>(null);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  const run = async () => {
    const bridge = window.__ECOLENS_AGENT_BRIDGE__;
    const baseline = bridge?.getBaseline();
    const alternative = bridge?.getActiveDiagram();
    if (!baseline || !alternative) { setError("Save a baseline first (Save Baseline chip), then compare."); return; }
    if (baseline.project.method !== alternative.project.method || baseline.project.scope !== alternative.project.scope ||
        baseline.project.functional_unit.unit !== alternative.project.functional_unit.unit ||
        baseline.project.functional_unit.amount !== alternative.project.functional_unit.amount) {
      setResult(null); setError("Match the method, system boundary and output quantity/unit before comparing."); return;
    }
    setWorking(true); setError(""); setResult(null);
    try {
      const res = await requestJson<Comparison>("/api/compare", {
        method: "POST", body: JSON.stringify({ baseline, alternative }), timeoutMs: 60_000,
      });
      setResult(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not compare scenarios.");
    } finally { setWorking(false); }
  };
  return (
    <div className="agent-sub-section border-t border-dashed border-[var(--border)] pt-1.5">
      <button className="btn btn-sm" type="button" disabled={busy || working} onClick={() => void run()}>
        <GitCompare className="h-3 w-3" />Compare with baseline
      </button>
      {error && <div className="mt-1 text-[10.5px] text-[var(--emission)]">{error}</div>}
      {result && (
        <div id="agent-compare-card" className="mt-1.5 rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] p-2 text-[10.5px]">
          <div className="font-semibold">
            {result.baseline_name} → {result.alternative_name}
          </div>
          <div className="mono">
            {result.baseline_impact.toFixed(3)} → {result.alternative_impact.toFixed(3)} {result.impact_unit}
            {typeof result.delta_pct === "number" ? ` (${result.delta_pct >= 0 ? "+" : ""}${result.delta_pct.toFixed(1)}%)` : ""}
          </div>
          {!result.comparable && <div className="text-[var(--emission)]">Not directly comparable — see warnings.</div>}
          {result.compatibility_warnings.map((w) => <div key={w} className="text-[var(--emission)]">• {w}</div>)}
          {result.change_summary.slice(0, 4).map((c) => <div key={c} className="text-[var(--text-secondary)]">• {c}</div>)}
        </div>
      )}
    </div>
  );
}
