import { Bot, CheckCircle2, Database, Plus, RotateCcw, Send, ShieldAlert, Sparkles, X } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { fetchAppConfig, requestJson } from "../../api/client";
import type { AgentSession, DataMode, QaSummary } from "../../api/types";
import { Badge, Button } from "../../design-system";
import type {
  AgentExplanation,
  AgentMessageItem,
  AgentQuestion,
  AgentTurnResponse,
  Measurement,
} from "./agentTypes";
import { CompareBaseline, InputReview, MeasureNext, ModelChanges } from "./StudyReview";

const STORAGE_KEY = "ecolens_agent_session_v1";
const DEFAULT_METHOD_FALLBACK = "gwp100_ar6";

const STEPS = [
  { key: "plan", label: "1. Plan" },
  { key: "questions", label: "2. Inputs" },
  { key: "structure", label: "3. Build" },
  { key: "verify", label: "4. QA" },
  { key: "result", label: "5. Result" },
] as const;

// Labels mirror the `boundary` column of data/starter/grid_factors.csv:
// OWID/Ember rows are direct generation intensity; `_bafu` rows are BAFU lifecycle
// medium-voltage values; `renewable` is a lifecycle PPA value.
const GRID_LABELS: Record<string, string> = {
  global_average: "Global average (2025, direct)",
  india: "India (2025, direct)",
  europe: "Europe EU-27 (2025, direct)",
  united_kingdom: "United Kingdom (2025, direct)",
  germany: "Germany (2025, direct)",
  france: "France (2025, direct)",
  japan: "Japan (2025, direct)",
  australia: "Australia (2025, direct)",
  canada: "Canada (2025, direct)",
  south_korea: "South Korea (2025, direct)",
  south_africa: "South Africa (2025, direct)",
  nordic: "Nordic NO+SE simple mean (2025, direct)",
  renewable: "Renewable PPA (lifecycle)",
  india_bafu: "India (BAFU lifecycle MV)",
  nigeria_bafu: "Nigeria (BAFU lifecycle MV)",
  indonesia_bafu: "Indonesia (BAFU lifecycle MV)",
  brazil_bafu: "Brazil (BAFU lifecycle MV)",
  egypt_bafu: "Egypt (BAFU lifecycle MV)",
  turkey_bafu: "Turkey (BAFU lifecycle MV)",
  china_bafu: "China (BAFU lifecycle MV)",
  united_states_bafu: "United States (BAFU lifecycle MV)",
  europe_bafu: "Europe RER (BAFU lifecycle MV)",
  switzerland_bafu: "Switzerland (BAFU lifecycle MV)",
};

function phaseIndex(phase?: string): number {
  const map: Record<string, number> = {
    intent: 0,
    chat: 0,
    clarify: 0,
    plan: 0,
    scope: 1,
    questions: 1,
    structure: 2,
    verify: 3,
    result: 4,
  };
  return phase ? (map[phase] ?? 0) : 0;
}

function fmtNum(val: unknown): string {
  const num = Number(val);
  if (!Number.isFinite(num)) return "0";
  const abs = Math.abs(num);
  if (abs === 0) return "0";
  if (abs >= 1000) return num.toLocaleString(undefined, { maximumFractionDigits: 1 });
  if (abs >= 1) return num.toLocaleString(undefined, { maximumFractionDigits: 3 });
  return num.toPrecision(3);
}

function gradeBadgeTone(grade?: string): "lime" | "blue" | "amber" | "coral" {
  if (grade === "A") return "lime";
  if (grade === "B") return "blue";
  if (grade === "Blocked") return "coral";
  return "amber";
}

function stageTypeMeta(st: Record<string, unknown>): { label: string; cls: string } {
  const nt = String(st.node_type || "process");
  if (nt === "source") {
    const flows = Array.isArray(st.default_flows) ? st.default_flows.join(" ").toLowerCase() : "";
    if (flows.includes("electricity") || flows.includes("thermal") || flows.includes("steam")) {
      return { label: "ENERGY SUPPLY", cls: "is-energy" };
    }
    return { label: "FEEDSTOCK", cls: "is-source" };
  }
  if (nt === "transport") return { label: "TRANSPORT", cls: "is-transport" };
  if (nt === "process") return { label: "PROCESS STEP", cls: "is-process" };
  if (nt === "waste") return { label: "END-OF-LIFE", cls: "is-waste" };
  if (nt === "product") return { label: "FUNCTIONAL OUTPUT", cls: "is-sink" };
  if (nt === "environment") return { label: "BIOSPHERE SINK", cls: "is-sink" };
  return { label: nt.toUpperCase(), cls: "" };
}

function scopeLabel(raw?: unknown): string {
  const s = String(raw || "");
  if (s === "scope_1") return "Scope 1";
  if (s === "scope_2") return "Scope 2";
  if (s === "scope_3") return "Scope 3";
  return "";
}

function syncTopbarBadge(qa?: QaSummary | null) {
  const pill = document.getElementById("agent-grade-badge");
  if (!pill) return;
  if (!qa?.grade) {
    pill.classList.add("hidden");
    return;
  }
  pill.className = `agent-grade-badge agent-grade-${qa.grade}`;
  pill.textContent = `Agent: ${qa.grade}`;
  pill.classList.remove("hidden");
}

export function toggleAgentDrawer(forceOpen: boolean | null = null) {
  const ws = document.getElementById("workspace-grid");
  const btn = document.getElementById("btn-agent-toggle");
  if (!ws) return;
  const open = forceOpen !== null ? Boolean(forceOpen) : !ws.classList.contains("show-agent");
  ws.classList.toggle("show-agent", open);
  btn?.classList.toggle("is-active", open);
}

interface StoredAgentState {
  session: AgentSession | null;
  messages: AgentMessageItem[];
  question: AgentQuestion | null;
  explanation: AgentExplanation | null;
}

function hydrateState(): StoredAgentState {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return { session: null, messages: [], question: null, explanation: null };
    const parsed = JSON.parse(raw) as Partial<StoredAgentState>;
    if (parsed?.session?.session_id) {
      return {
        session: parsed.session,
        messages: Array.isArray(parsed.messages) ? parsed.messages : [],
        question: (parsed.question || null) as AgentQuestion | null,
        explanation: parsed.explanation || null,
      };
    }
  } catch {
    // Ignore storage error.
  }
  return { session: null, messages: [], question: null, explanation: null };
}

export function AgentDock() {
  const reduceMotion = useReducedMotion();
  const [initial] = useState(hydrateState);
  const [review, setReview] = useState<AgentQuestion[]>([]);
  const [measurements, setMeasurements] = useState<Measurement[] | null>(null);
  const [failure, setFailure] = useState("");
  const [preview, setPreview] = useState<{ response: AgentTurnResponse; revision: string } | null>(null);
  const [session, setSession] = useState<AgentSession | null>(initial.session);
  const request = useRef<AbortController | null>(null);
  const [messages, setMessages] = useState<AgentMessageItem[]>(initial.messages);
  const [question, setQuestion] = useState<AgentQuestion | null>(initial.question);
  const [explanation, setExplanation] = useState<AgentExplanation | null>(initial.explanation);
  const [draftMode, setDraftMode] = useState<DataMode>(initial.session?.data_mode || "hybrid");
  const [busy, setBusy] = useState(false);
  const [defaultMethod, setDefaultMethod] = useState(DEFAULT_METHOD_FALLBACK);

  useEffect(() => {
    void fetchAppConfig()
      .then((cfg) => {
        if (cfg?.default_method) setDefaultMethod(cfg.default_method);
      })
      .catch(() => {});
  }, []);

  const busyRef = useRef(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const promptRef = useRef<HTMLInputElement | null>(null);
  const stageRef = useRef<HTMLInputElement | null>(null);
  const qValueRef = useRef<HTMLInputElement | null>(null);
  const qUnitRef = useRef<HTMLSelectElement | null>(null);

  useEffect(() => {
    try {
      if (!session) {
        window.localStorage.removeItem(STORAGE_KEY);
      } else {
        window.localStorage.setItem(
          STORAGE_KEY,
          JSON.stringify({
            session,
            messages: messages.slice(-40),
            question,
            explanation,
          })
        );
      }
    } catch {
      setFailure("This session couldn't be saved. Export your project before closing.");
    }
    syncTopbarBadge(session?.qa);
  }, [session, messages, question, explanation]);

  useEffect(() => {
    if (question) {
      if (qValueRef.current) {
        qValueRef.current.value = question.default?.value !== undefined ? String(question.default.value) : "";
      }
      if (qUnitRef.current) {
        qUnitRef.current.value = question.default?.unit || question.unit_options?.[0] || "";
      }
    }
  }, [question]);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length, session?.phase, question?.id, explanation?.total_impact, busy]);

  const accept = useCallback((resp: AgentTurnResponse, first: boolean) => {
    if (resp.diagram_changed && resp.diagram) {
      const bridge = window.__ECOLENS_AGENT_BRIDGE__;
      if (!bridge?.canApply()) throw new Error("Return to the main canvas before applying changes.");
      bridge.syncDiagram(resp.diagram, first);
    }
    setSession(resp.session);
    setDraftMode(resp.session.data_mode);
    setMessages(prev => [...prev, ...resp.messages]);
    setQuestion(resp.question ?? null);
    setReview(resp.review_questions ?? []);
    if (resp.explanation || resp.diagram_changed || !resp.session.qa || !resp.session.qa.valid) setExplanation(resp.explanation ?? null);
    setMeasurements(null);
    setPreview(null);
  }, []);

  const cancelTurn = useCallback(() => {
    request.current?.abort();
    request.current = null;
    busyRef.current = false;
    setBusy(false);
  }, []);

  const runTurn = useCallback(async (payload: Record<string, unknown>, userEcho: string | null = null) => {
    if (busyRef.current) return;
    const ctrl = new AbortController();
    request.current = ctrl;
    busyRef.current = true;
    setBusy(true);
    setFailure("");
    setPreview(null);
    if (userEcho) setMessages(prev => [...prev, { role: "user", text: userEcho }]);
    const bridge = window.__ECOLENS_AGENT_BRIDGE__;
    const active = bridge?.getActiveDiagram();
    const revision = JSON.stringify(active ?? null);
    const prior = payload.session as AgentSession | undefined;
    const editing = prior?.phase === "verify" || prior?.phase === "result";
    try {
      if (editing && !active) throw new Error("Open the study on the canvas first.");
      const resp = await requestJson<AgentTurnResponse>("/api/agent/turn", {
        method: "POST", signal: ctrl.signal,
        body: JSON.stringify(editing ? { ...payload, diagram: active } : payload), timeoutMs: 130_000,
      });
      if (request.current !== ctrl) return;
      if (JSON.stringify(bridge?.getActiveDiagram() ?? null) !== revision) {
        throw new Error("The canvas changed during this request. Nothing was applied. Please retry.");
      }
      if (editing && resp.diagram_changed && resp.diagram) {
        setPreview({ response: resp, revision });
      } else {
        accept(resp, !editing);
        if (payload.action === "measure_next" || resp.measurements?.length) setMeasurements(resp.measurements);
      }
    } catch (err) {
      if (request.current !== ctrl) return;
      setFailure(err instanceof Error ? err.message : "LCA Agent request failed.");
      if (userEcho && promptRef.current && payload.user_input) promptRef.current.value = userEcho;
    } finally {
      if (request.current === ctrl) { request.current = null; busyRef.current = false; setBusy(false); }
    }
  }, [accept]);

  const resetSession = useCallback(() => {
    cancelTurn();
    setFailure("");
    setPreview(null);
    setMeasurements(null);
    setReview([]);
    setSession(null);
    setMessages([]);
    setQuestion(null);
    setExplanation(null);
    if (promptRef.current) promptRef.current.value = "";
    if (stageRef.current) stageRef.current.value = "";
    syncTopbarBadge(null);
  }, []);

  useEffect(() => {
    const ctrl = {
      toggle: toggleAgentDrawer,
      startPrompt(promptText: string, mode: DataMode = "hybrid") {
        toggleAgentDrawer(true);
        setSession(null);
        setMessages([]);
        setQuestion(null);
        setExplanation(null);
        setDraftMode(mode);
        void runTurn({ action: "start", user_input: promptText, data_mode: mode }, promptText);
      },
    };
    window.__ECOLENS_AGENT_CTRL__ = ctrl;
    const queued = (window as unknown as { __ECOLENS_PENDING_AGENT__?: { prompt: string; mode: DataMode } }).__ECOLENS_PENDING_AGENT__;
    if (queued?.prompt) {
      delete (window as unknown as { __ECOLENS_PENDING_AGENT__?: unknown }).__ECOLENS_PENDING_AGENT__;
      ctrl.startPrompt(queued.prompt, queued.mode);
    }
  }, [runTurn]);

  const activeIdx = session ? phaseIndex(session.phase) : 0;
  const activeMode: DataMode = session?.data_mode || draftMode;

  const handleModeSwitch = (targetMode: DataMode) => {
    if (session) {
      if (session.data_mode !== targetMode) {
        void runTurn({ action: "set_data_mode", session, data_mode: targetMode });
      }
    } else {
      setDraftMode(targetMode);
    }
  };

  const handleComposerSubmit = (e: FormEvent) => {
    e.preventDefault();
    const text = (promptRef.current?.value || "").trim();
    if (!text || busy) return;
    if (question && session && !question.default && !question.choices?.length) setFailure("A value is required for this input.");
    if (promptRef.current) promptRef.current.value = "";
    if (!session || !session.plan || session.phase === "chat" || session.phase === "clarify") {
      void runTurn({ action: "start", session: session || undefined, user_input: text, data_mode: activeMode }, text);
    } else {
      void runTurn({ action: "modify_structure", session, user_input: text }, text);
    }
  };

  const handleAddStage = (e: FormEvent) => {
    e.preventDefault();
    const name = (stageRef.current?.value || "").trim();
    if (!name || !session || busy) return;
    if (stageRef.current) stageRef.current.value = "";
    const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "custom_step";
    void runTurn({
      action: "edit_plan",
      session,
      plan_edit: {
        operation: "add_stage",
        stage: { id: slug, name, node_type: "process", stage: "gate", ghg_scope: "scope_1" },
      },
    });
  };

  const handleQuestionForm = (e: FormEvent) => {
    e.preventDefault();
    if (!question || !session || busy) return;
    const rawVal = (qValueRef.current?.value ?? "").trim();
    if (question.type === "number" || question.type === "range") {
      if (!rawVal || !Number.isFinite(Number(rawVal))) {
        setFailure("Enter a finite number or choose a default.");
        return;
      }
    }
    const val = question.type === "number" || question.type === "range" ? Number(rawVal) : rawVal;
    const unitVal = qUnitRef.current?.value || question.default?.unit || null;
    const evidence = (document.getElementById("agent-q-evidence") as HTMLSelectElement | null)?.value || "estimate";
    const note = (document.getElementById("agent-q-note") as HTMLInputElement | null)?.value?.trim() || "";
    if (evidence === "measured" && !note) {
      setFailure("Add a meter, record or document name for a measured value.");
      return;
    }
    const defaultAccepted = evidence === "estimate" && !note && String(val) === String(question.default?.value) && unitVal === (question.default?.unit || null);
    void runTurn(
      { action: "answer", session, answer: { qid: question.id, value: val, unit: unitVal, origin: defaultAccepted ? "default" : "user", evidence: evidence === "supplier" ? `Supplier: ${note}` : note, measured: evidence === "measured" } },
      `${val}${unitVal ? ` ${unitVal}` : ""}`
    );
  };

  const plan = session?.plan || null;
  const showPlanCard = Boolean(plan && !session?.qa && (session?.phase === "plan" || !plan?.approved));
  const showClarifyCard = Boolean(
    session && !plan && (session.phase === "clarify" || session.phase === "chat") && (session.clarify_options?.length || 0) > 0
  );

  const stageList = (plan?.stages || []) as Array<Record<string, unknown>>;
  const planGroups = showPlanCard
    ? [
        {
          title: "1. Upstream & Supply Chain (Cradle)",
          stages: stageList.filter((s) => s.node_type !== "product" && s.node_type !== "environment" && s.stage === "cradle"),
        },
        {
          title: "2. Core Facility & Gate Operations",
          stages: stageList.filter((s) => s.node_type !== "product" && s.node_type !== "environment" && s.stage === "gate"),
        },
        {
          title: "3. Downstream, Use & End-of-Life",
          stages: stageList.filter((s) => s.node_type !== "product" && s.node_type !== "environment" && (s.stage === "use" || s.stage === "grave")),
        },
        {
          title: "4. Reference Output & Biosphere Sinks",
          stages: stageList.filter((s) => s.node_type === "product" || s.node_type === "environment"),
        },
      ].filter((g) => g.stages.length > 0)
    : [];

  const anchorRef =
    session?.data_mode === "hybrid" ? session.selected_db_ref || session.db_candidates?.[0] || null : null;
  const mhCount = session?.multihop_exchanges?.length || 0;
  const llmTokens = Number(session?.llm_usage?.total_tokens || 0);

  return (
    <div className="flex h-full w-full flex-col bg-[var(--bg-surface)] text-[var(--text-primary)] font-[var(--font-sans)]">
      {/* Header */}
      <div className="agent-header">
        <div className="agent-header-title">
          <Bot className="h-4 w-4 text-[var(--accent)]" />
          <span>LCA Agent</span>
          {session?.qa?.grade && (
            <span className={`agent-grade-badge agent-grade-${session.qa.grade}`}>{session.qa.grade}</span>
          )}
        </div>
        <div className="flex items-center gap-1">
          {session && (
            <button id="agent-reset-btn" className="btn btn-sm btn-ghost" type="button" onClick={resetSession} title="Start new session">
              <RotateCcw className="h-3.5 w-3.5" />
              <span>New</span>
            </button>
          )}
          <button id="agent-close-btn" className="btn btn-sm btn-ghost" type="button" onClick={() => toggleAgentDrawer(false)} title="Close Agent">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* 5-Stage Progress Stepper */}
      <div className="agent-stepper">
        {STEPS.map((st, idx) => {
          const cls = idx === activeIdx ? "is-active" : idx < activeIdx ? "is-done" : "";
          return (
            <div key={st.key} className={`agent-step-pill ${cls}`}>
              {st.label}
            </div>
          );
        })}
      </div>

      {/* Data Mode Switcher */}
      <div className="agent-mode-bar">
        <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--text-secondary)]">
          <Database className="h-3.5 w-3.5 text-[var(--material)]" />
          <span>Data Mode</span>
        </span>
        <div className="agent-mode-pills">
          <button
            id="agent-mode-hybrid"
            className={`agent-mode-btn ${activeMode === "hybrid" ? "is-active" : ""}`}
            type="button"
            onClick={() => handleModeSwitch("hybrid")}
            title="Use optional database links when verified"
          >
            Hybrid
          </button>
          <button
            id="agent-mode-no-db"
            className={`agent-mode-btn ${activeMode === "no_database" ? "is-active" : ""}`}
            type="button"
            onClick={() => handleModeSwitch("no_database")}
            title="Skip database lookup; starter factors, formulas and estimates may still be used."
          >
            No Database
          </button>
        </div>
      </div>

      {/* Scroll Body */}
      <div className="agent-scroll" id="agent-scroll-body" ref={scrollRef}>
        {!session && (
          <motion.div
            initial={reduceMotion ? undefined : { opacity: 0, y: 8 }}
            animate={reduceMotion ? undefined : { opacity: 1, y: 0 }}
            transition={{ duration: 0.2 }}
            className="agent-card"
          >
            <div className="agent-card-title">
              <span className="inline-flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" />
                <span>Describe any product or process</span>
              </span>
            </div>
            <div className="text-[11.5px] leading-relaxed text-[var(--text-secondary)]">
            <strong>Use available datasets</strong> to look for upstream inventories, or skip database lookup. Both modes may use documented starter factors and estimates.
            </div>
            <div className="agent-chip-row">
              {[
                { label: "Solar PV panel", prompt: "Build an LCA of 1 m2 solar PV panel" },
                { label: "Gold mining", prompt: "Build an LCA of 1 kg gold mining" },
                { label: "Roasted coffee (No DB)", prompt: "Build an LCA of 1 kg roasted coffee — don't use the database" },
              ].map((ex) => (
                <button
                  key={ex.label}
                  className="agent-chip"
                  type="button"
                  data-agent-example={ex.prompt}
                  onClick={() =>
                    void runTurn({ action: "start", user_input: ex.prompt, data_mode: activeMode }, ex.prompt)
                  }
                >
                  {ex.label}
                </button>
              ))}
            </div>
          </motion.div>
        )}

        {/* Chat Log */}
        {messages.map((m, i) => (
          <div
            key={`${m.role}-${i}`}
            className={`agent-msg ${m.role === "user" ? "is-user" : m.role === "system" ? "is-system" : ""}`}
          >
            {m.text}
          </div>
        ))}

        {/* Clarify / Examples Card */}
        {showClarifyCard && session && (
          <div className="agent-card" id="agent-clarify-card">
            <div className="agent-card-title">
              <span>
                {session.interaction_kind === "reject_imaginary"
                  ? "Try a Real Product or Process"
                  : session.phase === "clarify"
                  ? "Select Specific Product Variant"
                  : "Try an Example LCA"}
              </span>
            </div>
            <div className="agent-chip-row">
              {(session.clarify_options || []).map((opt) => (
                <button
                  key={opt}
                  className="agent-chip"
                  type="button"
                  data-clarify-opt={opt}
                  onClick={() =>
                    void runTurn(
                      { action: "clarify", session, user_input: opt, data_mode: activeMode },
                      opt
                    )
                  }
                >
                  {opt}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* 1. Plan Card */}
        {showPlanCard && plan && session && (
          <motion.div
            initial={reduceMotion ? undefined : { opacity: 0, y: 10 }}
            animate={reduceMotion ? undefined : { opacity: 1, y: 0 }}
            transition={{ duration: 0.22 }}
            className="agent-card"
            id="agent-plan-card"
          >
            <div className="agent-card-title">
              <span className="leading-snug">{plan.title}</span>
              <div className="flex shrink-0 items-center gap-1">
                {mhCount > 0 && <span className="agent-stage-tag">{mhCount} DB flows</span>}
                {llmTokens > 0 && <span className="agent-stage-tag">Tier-2 {llmTokens}t</span>}
                <span className="agent-stage-tag">{stageList.length} stages</span>
              </div>
            </div>
            <div className="text-[11px] leading-relaxed text-[var(--text-secondary)]">{plan.rationale || ""}</div>

            <div className="agent-plan-meta-grid">
              <div className="agent-kpi-box">
                <div className="agent-kpi-label">Functional Unit</div>
                <div className="agent-plan-meta-val">
                  {`${session.functional_unit.amount ?? 1} ${session.functional_unit.unit || "unit"} ${
                    session.functional_unit.product || plan.product_name || ""
                  }`.trim()}
                </div>
              </div>
              <div className="agent-kpi-box">
                <div className="agent-kpi-label">Boundary</div>
                <div className="agent-plan-meta-val">
                  {(session.boundary.scope || plan.blueprint_id || "cradle_to_gate").replace(/_/g, "-")}
                </div>
              </div>
              <div className="agent-kpi-box">
                <div className="agent-kpi-label">Grid Mix</div>
                <div className="agent-plan-meta-val">
                  {GRID_LABELS[session.boundary.region || "global_average"] ||
                    (session.boundary.region || "global_average").replace(/_/g, " ")}
                </div>
              </div>
              <div className="agent-kpi-box">
                <div className="agent-kpi-label">LCIA Method</div>
                <div className="agent-plan-meta-val mono">{session.boundary.method || defaultMethod}</div>
              </div>
            </div>

            {anchorRef && (
              <div className="agent-kpi-box">
                <div className="agent-kpi-label">
                  {session.selected_db_ref ? "Linked database reference" : "Suggested reference — confirm before linking"}
                </div>
                <div className="mt-0.5 text-[11px] font-semibold">{anchorRef.name}</div>
                <div className="text-[10.5px] text-[var(--text-secondary)]">
                  {anchorRef.db_id} · {anchorRef.unit || "unit"} · match {Math.round((anchorRef.score || 0) * 100)}%
                </div>
                {!session.selected_db_ref && session.db_candidates?.length > 0 && (
                  <button className="btn btn-sm mt-1" type="button" disabled={busy}
                    onClick={() => void runTurn({ action: "accept_candidate", session, candidate: session.db_candidates[0] })}>
                    Link this reference
                  </button>
                )}
              </div>
            )}

            <div className="flex flex-col gap-2">
              {planGroups.map((grp) => (
                <div key={grp.title} className="agent-phase-group">
                  <div className="agent-phase-header">{grp.title}</div>
                  <div className="flex flex-col gap-1">
                    {grp.stages.map((st, idx) => {
                      const stId = String(st.id || idx);
                      const meta = stageTypeMeta(st);
                      const sLabel = scopeLabel(st.ghg_scope);
                      const isSink = st.node_type === "product" || st.node_type === "environment";
                      const flows = Array.isArray(st.default_flows) ? st.default_flows.slice(0, 2) : [];
                      return (
                        <div key={stId} className="agent-stage-card">
                          <div className="agent-stage-card-head">
                            <div className="agent-stage-badges">
                              <span className={`agent-type-pill ${meta.cls}`}>{meta.label}</span>
                              {sLabel && <span className="agent-stage-tag">{sLabel}</span>}
                              {flows.map((f) => (
                                <span key={String(f)} className="agent-flow-chip">
                                  {String(f)}
                                </span>
                              ))}
                            </div>
                            {!isSink && (
                              <button
                                className="btn btn-sm btn-ghost agent-stage-remove"
                                type="button"
                                data-plan-remove={stId}
                                title="Remove stage"
                                onClick={() =>
                                  void runTurn({
                                    action: "edit_plan",
                                    session,
                                    plan_edit: { operation: "remove_stage", stage_id: stId },
                                  })
                                }
                              >
                                ×
                              </button>
                            )}
                          </div>
                          <div className="agent-stage-card-name">{String(st.name || stId)}</div>
                          {Boolean(st.notes) && <div className="agent-stage-note">{String(st.notes)}</div>}
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>

            <form id="agent-add-stage-form" className="flex gap-1.5 pt-0.5" onSubmit={handleAddStage}>
              <input
                ref={stageRef}
                id="agent-new-stage-name"
                className="input flex-1 min-w-0 text-xs"
                type="text"
                placeholder="Add process or input stage (e.g. cold storage, painting)..."
              />
              <button className="btn btn-sm" type="submit">
                <Plus className="h-3 w-3" />
                <span>Add Stage</span>
              </button>
            </form>

            <div className="flex flex-wrap gap-1.5">
              <button
                id="agent-plan-approve"
                className="btn btn-sm btn-primary flex-1"
                type="button"
                onClick={() => void runTurn({ action: "approve_plan", session })}
              >
                Refine Inputs & Parameters →
              </button>
              <button
                id="agent-skip-build"
                className="btn btn-sm"
                type="button"
                onClick={() => void runTurn({ action: "skip_default", session })}
              >
                Build Now
              </button>
            </div>
          </motion.div>
        )}

        {/* 2. Interactive Question Card */}
        {question && session && (
          <motion.div
            initial={reduceMotion ? undefined : { opacity: 0, y: 10 }}
            animate={reduceMotion ? undefined : { opacity: 1, y: 0 }}
            transition={{ duration: 0.2 }}
            className="agent-card"
            id="agent-question-card"
            data-qid={question.id}
          >
            <div className="agent-card-title">
              <span>{question.text}</span>
              {question.term && <span className="agent-stage-tag">{question.term}</span>}
            </div>
            {question.why && (
              <div className="text-[11.5px] leading-snug text-[var(--text-secondary)]">
                Why this matters: {question.why}
              </div>
            )}

            {question.type === "choice" && question.choices?.length ? (
              <div className="flex flex-col gap-1.5">
                {question.choices.map((ch) => (
                  <button
                    key={ch.id}
                    className="agent-choice-btn"
                    type="button"
                    data-agent-choice={ch.id}
                    onClick={() =>
                      void runTurn(
                        { action: "answer", session, answer: { qid: question.id, value: ch.id, origin: "user" } },
                        ch.id
                      )
                    }
                  >
                    <strong>{ch.label}</strong>
                    {ch.hint && <span>{ch.hint}</span>}
                  </button>
                ))}
              </div>
            ) : (
              <form id="agent-q-form" className="flex items-center gap-1.5" onSubmit={handleQuestionForm} key={question.id}>
                <input
                  ref={qValueRef}
                  id="agent-q-value"
                  className="input mono flex-1 min-w-0"
                  type={question.type === "number" || question.type === "range" ? "number" : "text"}
                  step="any"
                  defaultValue={question.default?.value !== undefined ? String(question.default.value) : ""}
                />
                {question.unit_options?.length ? (
                  <select
                    ref={qUnitRef}
                    id="agent-q-unit"
                    className="select w-24"
                    defaultValue={question.default?.unit || question.unit_options?.[0] || ""}
                  >
                    {question.unit_options.map((u) => (
                      <option key={u} value={u}>
                        {u}
                      </option>
                    ))}
                  </select>
                ) : question.default?.unit ? (
                  <span className="mono px-1.5 text-xs text-[var(--text-secondary)]">{question.default.unit}</span>
                ) : null}
                <button className="btn btn-sm btn-primary" type="submit">Apply</button>
              </form>
            )}
            {(question.type === "number" || question.type === "range") && (
              <div key={question.id} className="flex flex-wrap items-center gap-1.5">
                <select id="agent-q-evidence" className="select w-28 text-[11px]" defaultValue="estimate" aria-label="Evidence type">
                  <option value="estimate">My estimate</option>
                  <option value="supplier">Supplier doc</option>
                  <option value="measured">Measured</option>
                </select>
                <input id="agent-q-note" aria-label="Source record" maxLength={300} className="input min-w-0 flex-1 text-[11px]" placeholder="Source / meter / record" />
              </div>
            )}

            <div className="flex flex-wrap gap-1.5 border-t border-dashed border-[var(--border)] pt-1.5">
              <button
                id="agent-q-unsure"
                className="btn btn-sm"
                type="button"
                title={question.default?.source || "Documented screening default"}
                onClick={() =>
                  void runTurn(
                    { action: "answer", session, answer: { qid: question.id, value: "__unsure__", origin: "unsure" } },
                    "Not sure (use default)"
                  )
                }
              >
                Use default / Not sure
              </button>
              <button
                id="agent-skip-build"
                className="btn btn-sm btn-ghost"
                type="button"
                onClick={() => void runTurn({ action: "skip_default", session })}
              >
                Build structure now (skip remaining)
              </button>
            </div>
          </motion.div>
        )}

        {/* 5. Detailed Result Card */}
        {(session?.qa || explanation) && (
          <motion.div
            initial={reduceMotion ? undefined : { opacity: 0, y: 10 }}
            animate={reduceMotion ? undefined : { opacity: 1, y: 0 }}
            transition={{ duration: 0.24 }}
            className="agent-card"
            id="agent-result-card"
          >
            <div className="agent-card-title">
              <span className="inline-flex items-center gap-1.5">
                {session?.qa?.grade === "Blocked" ? (
                  <ShieldAlert className="h-3.5 w-3.5 text-[var(--emission)]" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5 text-[var(--accent)]" />
                )}
                <span>Detailed LCA Output</span>
              </span>
              <div className="flex items-center gap-1">
                {llmTokens > 0 && <span className="agent-stage-tag">Tier-2 {llmTokens}t</span>}
                <Badge tone={gradeBadgeTone(session?.qa?.grade || explanation?.grade)}>
                  <span id="agent-result-grade">Grade {session?.qa?.grade || explanation?.grade || "C"}</span>
                </Badge>
              </div>
            </div>

            {explanation && (
              <>
                <div className="text-[12px] leading-relaxed text-[var(--text-primary)]">{explanation.headline}</div>
                <div className="grid grid-cols-2 gap-1.5">
                  <div className="agent-kpi-box">
                    <div className="agent-kpi-label">Total Impact</div>
                    <div className="mono agent-kpi-val">
                      {fmtNum(explanation.total_impact)} {explanation.impact_unit}
                    </div>
                  </div>
                  <div className="agent-kpi-box">
                    <div className="agent-kpi-label">Impact per {session?.functional_unit.unit || "unit"}</div>
                    <div className="mono agent-kpi-val">
                      {fmtNum(explanation.impact_per_unit)} {explanation.impact_unit}
                    </div>
                  </div>
                </div>

                {explanation.goal_scope_summary && (
                  <div className="agent-kpi-box text-[10.5px] text-[var(--text-secondary)]">
                    <div className="agent-kpi-label">Goal, Scope &amp; Reconciliation</div>
                    <div>
                      FU: <strong>{explanation.goal_scope_summary.functional_unit}</strong> · Boundary:{" "}
                      <strong>{explanation.goal_scope_summary.boundary_scope}</strong> · Grid:{" "}
                      <strong>{explanation.goal_scope_summary.grid_region}</strong>
                      {explanation.reconciliation
                        ? ` · Reconciled: ${explanation.reconciliation.reconciled ? "PASS" : "CHECK"} (Δ=${fmtNum(
                            explanation.reconciliation.delta
                          )})`
                        : ""}
                    </div>
                  </div>
                )}

                {explanation.uncertainty && (
                  <div className="agent-kpi-box">
                    <div className="agent-kpi-label">Monte Carlo 90% Interval (CV {explanation.uncertainty.cv_pct}%)</div>
                    <div className="mono text-[11px] font-semibold">
                      {fmtNum(explanation.uncertainty.p5)} – {fmtNum(explanation.uncertainty.p95)} {explanation.impact_unit} (mean{" "}
                      {fmtNum(explanation.uncertainty.mean)})
                    </div>
                  </div>
                )}

                {(() => {
                  const scopes = (explanation.scopes || []).filter((s) => s.impact !== 0 || s.share_pct !== 0);
                  if (!scopes.length) return null;
                  return (
                    <div className="agent-sub-section">
                      <div className="agent-sub-heading">GHG Scope 1 / 2 / 3 Split</div>
                      {scopes.map((s) => (
                        <div key={s.scope} className="agent-scope-row">
                          <div className="flex justify-between text-[11px]">
                            <span>{s.label}</span>
                            <span className="mono">
                              {fmtNum(s.impact)} {s.unit || explanation.impact_unit} ({s.share_pct}%)
                            </span>
                          </div>
                          <div className="agent-scope-track">
                            <div
                              className="agent-scope-fill"
                              style={{ width: `${Math.max(2, Math.min(100, Math.abs(s.share_pct || 0)))}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  );
                })()}

                {(explanation.stage_breakdown || explanation.hotspots || []).length > 0 && (
                  <div className="agent-sub-section">
                    <div className="agent-sub-heading">Stage &amp; Flow Breakdown</div>
                    {(explanation.stage_breakdown || []).slice(0, 6).map((st, idx) => (
                      <details key={st.node_id} className="agent-stage-detail" open={idx < 2}>
                        <summary className="agent-stage-summary">
                          <span className="truncate">{st.node_name}</span>
                          <span className="mono shrink-0">
                            {fmtNum(st.impact)} ({st.share_pct}%)
                          </span>
                        </summary>
                        <div className="agent-stage-flows">
                          {st.top_flows?.length ? (
                            st.top_flows.map((f, fIdx) => (
                              <div key={`${f.flow}-${fIdx}`} className="agent-flow-line">
                                <span>
                                  {f.flow}:{" "}
                                  <strong className="mono">
                                    {fmtNum(f.amount)} {f.unit}
                                  </strong>
                                  {f.avoided ? " (credit)" : ""}
                                </span>
                                <span className="text-[var(--text-muted)]">{f.source || f.data_type}</span>
                              </div>
                            ))
                          ) : (
                            <span className="text-[var(--text-muted)]">Scope: {st.ghg_scope || "scope_1"}</span>
                          )}
                        </div>
                      </details>
                    ))}
                  </div>
                )}

                {explanation.db_reference && (
                  <div className="agent-kpi-box">
                    <div className="agent-kpi-label">Database Anchor ({explanation.db_reference.db_id})</div>
                    <div className="text-[11px] font-semibold">
                      {explanation.db_reference.name} ({explanation.db_reference.geography || "GLO"}, {explanation.db_reference.unit})
                    </div>
                    {explanation.db_reference.xcheck && (
                      <div className="mt-0.5 text-[10.5px] text-[var(--text-secondary)]">
                        DB Solve ({explanation.db_reference.xcheck.method || "EF v3.1"}):{" "}
                        {fmtNum(explanation.db_reference.xcheck.db_value)} kg CO2e/unit ({explanation.db_reference.xcheck.delta_pct}% delta)
                      </div>
                    )}
                  </div>
                )}

                {explanation.sector_benchmark && (
                  <div className="agent-kpi-box">
                    <div className="agent-kpi-label">
                      Empirical Sector Benchmark ({explanation.sector_benchmark.method}, n={explanation.sector_benchmark.sample_count})
                    </div>
                    <div className="mono text-[11px]">
                      IQR p25–p75: {fmtNum(explanation.sector_benchmark.p25_kg_co2e)} –{" "}
                      {fmtNum(explanation.sector_benchmark.p75_kg_co2e)} kg CO2e/unit (median{" "}
                      {fmtNum(explanation.sector_benchmark.median_kg_co2e)})
                    </div>
                  </div>
                )}

                {(explanation.inventory_flows?.length || 0) > 0 && (
                  <details>
                    <summary className="cursor-pointer text-[11px] text-[var(--text-secondary)]">
                      Inventory Flow Audit ({explanation.inventory_flows!.length} flows
                      {explanation.provenance_summary?.counts
                        ? ` · ${explanation.provenance_summary.counts.measured || 0} measured, ${
                            explanation.provenance_summary.counts.calculated || 0
                          } calc, ${explanation.provenance_summary.counts.estimated || 0} est`
                        : ""}
                      )
                    </summary>
                    <div className="mt-1.5 flex flex-col gap-1">
                      {explanation.inventory_flows!.map((f, idx) => (
                        <div key={`${f.flow}-${idx}`} className="agent-stage-flows rounded-md bg-[var(--bg-subtle)] p-1.5 border-t-0">
                          <div className="flex justify-between gap-1.5 font-semibold">
                            <span>
                              {f.flow} ({f.data_type || "est"})
                            </span>
                            <span className="mono">
                              {fmtNum(f.amount)} {f.unit} · {fmtNum(f.impact)} {explanation.impact_unit}
                            </span>
                          </div>
                          <div className="text-[var(--text-muted)]">
                            {f.from} → {f.to}
                            {f.source ? ` · ${f.source}` : ""}
                          </div>
                        </div>
                      ))}
                    </div>
                  </details>
                )}

                {(explanation.formula_audit?.length || 0) > 0 && (
                  <details open>
                    <summary className="cursor-pointer text-[11px] text-[var(--text-secondary)]">
                      Formulas &amp; Unit Audit ({explanation.formula_audit!.length})
                    </summary>
                    <div className="mt-1.5 flex flex-col gap-1">
                      {explanation.formula_audit!.map((fa) => (
                        <div key={fa.label} className="rounded-md bg-[var(--bg-subtle)] p-1.5 text-[10.5px]">
                          <div className="font-semibold text-[var(--text-primary)]">{fa.label}</div>
                          <div className="mono mt-0.5 text-[var(--accent)]">{fa.formula}</div>
                          {fa.source && <div className="mt-0.5 text-[var(--text-muted)]">{fa.source}</div>}
                        </div>
                      ))}
                    </div>
                  </details>
                )}

                {explanation.data_quality_register && (
                  <div className="agent-kpi-box text-[10.5px] text-[var(--text-secondary)]">
                    <div className="agent-kpi-label">Data Quality Register</div>
                    <div>
                      Measured: <strong>{explanation.data_quality_register.measured || 0}</strong> · DB/Calc:{" "}
                      <strong>{explanation.data_quality_register.database_or_calculated || 0}</strong> · Est:{" "}
                      <strong>{explanation.data_quality_register.estimated || 0}</strong> · Generic:{" "}
                      <strong>{explanation.data_quality_register.generic || 0}</strong>
                      {(explanation.data_quality_register.illustrative_assumptions || 0) > 0
                        ? ` · Assumed: ${explanation.data_quality_register.illustrative_assumptions}`
                        : ""}
                    </div>
                  </div>
                )}

                {(explanation.limitations_register?.length || 0) > 0 && (
                  <details>
                    <summary className="cursor-pointer text-[11px] text-[var(--text-secondary)]">
                      Limitations &amp; Boundary Exclusions ({explanation.limitations_register!.length})
                    </summary>
                    <ul className="m-0 mt-1 flex flex-col gap-1 pl-4 text-[10.5px] text-[var(--text-muted)] list-disc">
                      {explanation.limitations_register!.map((lim) => (
                        <li key={lim}>{lim}</li>
                      ))}
                    </ul>
                  </details>
                )}

                {(explanation.category_impacts?.length || 0) > 0 && (
                  <details>
                    <summary className="cursor-pointer text-[11px] text-[var(--text-secondary)]">
                      Multi-Category Impact Profile ({explanation.category_impacts!.length} indicators)
                    </summary>
                    <div className="mt-1.5 flex flex-col gap-1">
                      {explanation.category_impacts!.map((c) => (
                        <div key={c.category} className="flex justify-between gap-1.5 rounded-md bg-[var(--bg-subtle)] px-2 py-1 text-[10.5px]">
                          <span>{c.category}</span>
                          <span className="mono">
                            {fmtNum(c.impact)} {c.unit}
                          </span>
                        </div>
                      ))}
                    </div>
                  </details>
                )}
              </>
            )}

            {(session?.qa?.gates?.length || 0) > 0 && (
              <details>
                <summary className="cursor-pointer text-[11px] text-[var(--text-secondary)]">
                  QA Gates ({session!.qa!.gates.filter((g) => g.status === "pass").length}/{session!.qa!.gates.length} pass)
                </summary>
                <div className="agent-gate-grid mt-1.5">
                  {session!.qa!.gates.map((g) => (
                    <div key={g.id} className={`agent-gate-pill status-${g.status}`} title={g.message}>
                      <span>{g.id}</span>
                      <strong>{g.status.toUpperCase()}</strong>
                    </div>
                  ))}
                </div>
              </details>
            )}

            {(explanation?.what_ifs?.length || 0) > 0 && (
              <div className="agent-sub-section border-t border-dashed border-[var(--border)] pt-1.5">
                <div className="agent-sub-heading">Recommended Actions</div>
                <ul className="m-0 flex flex-col gap-1 pl-4 text-[11px] text-[var(--text-secondary)] list-disc">
                  {explanation!.what_ifs!.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            {session && (
              <div className="agent-chip-row border-t border-[var(--border)] pt-1.5">
                <details className="w-full">
                  <summary className="cursor-pointer text-xs font-semibold">Model a recycling credit</summary>
                  <form className="mt-2 grid gap-2 text-xs" onSubmit={e => {
                    e.preventDefault();
                    const fields = new FormData(e.currentTarget);
                    const mass = Number(fields.get("mass"));
                    const ratio = Number(fields.get("ratio"));
                    const flow = String(fields.get("flow") || "").trim();
                    const evidence = String(fields.get("source") || "").trim();
                    if (!Number.isFinite(mass) || mass <= 0) {
                      setFailure("Net recovered mass must be greater than 0 kg.");
                      return;
                    }
                    if (!Number.isFinite(ratio) || ratio <= 0 || ratio > 1) {
                      setFailure("Substitution ratio must be greater than 0 and at most 1.");
                      return;
                    }
                    if (!flow || !evidence) {
                      setFailure("Enter both a displaced material flow ID and supporting evidence.");
                      return;
                    }
                    void runTurn({action: "modify_structure", session, structure_edit: {
                      operation: "add_credit", recovered_kg: mass,
                      substitution_ratio: ratio, displaced_flow: flow, evidence
                    }}, "Preview a documented recycling credit");
                  }}>
                    Use the net recovered mass per process batch, not recycled content. Check that substitution is inside the study boundary.
                    <label>Net recovered mass (kg)<input className="input w-full" type="number" step="any" min="0.000001" name="mass" required /></label>
                    <label>Substitution ratio (0–1)<input className="input w-full" type="number" step="any" min="0.000001" max="1" name="ratio" required /></label>
                    <label>Displaced material flow ID<input className="input w-full" name="flow" placeholder="e.g. aluminum_ingot" required /></label>
                    <label>Evidence and allocation basis<input className="input w-full" name="source" maxLength={300} required /></label>
                    <button type="submit" disabled={busy} className="btn btn-sm">Preview credit</button>
                  </form>
                </details>
                {session.data_mode !== "no_database" && (
                  <button
                    className="agent-chip"
                    type="button"
                    data-agent-mod="strip_db_links"
                    onClick={() =>
                      void runTurn(
                        { action: "modify_structure", session, structure_edit: { operation: "strip_db_links" } },
                        "No Database Links"
                      )
                    }
                  >
                    No Database Links
                  </button>
                )}
                <button
                  className="agent-chip"
                  type="button"
                  id="agent-recheck-canvas"
                  onClick={() => {
                    const diag = window.__ECOLENS_AGENT_BRIDGE__?.getActiveDiagram();
                    if (diag) {
                      void runTurn({ action: "recheck_user_diagram", session, diagram: diag }, "Re-verify canvas edits");
                    }
                  }}
                >
                  Re-verify Canvas
                </button>
                <button
                  className="agent-chip"
                  type="button"
                  id="agent-clone-scenario"
                  onClick={() => {
                    const bridge = window.__ECOLENS_AGENT_BRIDGE__;
                    try {
                      bridge?.saveBaseline();
                      bridge?.notifyToast("Saved the current canvas as baseline.");
                    } catch { setFailure("Unable to save the baseline. Check available browser storage."); }
                  }}
                >
                  Save baseline
                </button>
              </div>
            )}
          </motion.div>
        )}

        {/* Assumptions & Trace Ledger */}
        {session && ((session as unknown as { assumptions?: unknown[] }).assumptions?.length || 0) > 0 && (
          <details className="agent-card" id="agent-ledger-card">
            <summary className="agent-card-title cursor-pointer">
              <span>
                Assumptions &amp; Trace ({((session as unknown as { assumptions?: unknown[] }).assumptions || []).length} logged)
              </span>
              <span className="agent-stage-tag">{session.data_mode === "no_database" ? "No DB" : "Hybrid"}</span>
            </summary>
            <div className="mt-1.5 flex flex-col gap-1">
              {((session as unknown as { assumptions: Array<{ id: string; value: unknown; unit?: string; effect: string; source: string }> }).assumptions || []).map((a) => (
                <div key={a.id} className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-2 py-1 text-[11px]">
                  <div className="flex justify-between gap-1 font-semibold">
                    <span>
                      {a.id}: {String(a.value)}
                      {a.unit ? ` ${a.unit}` : ""}
                    </span>
                    <span className="agent-stage-tag">{a.effect}</span>
                  </div>
                  <div className="mt-0.5 text-[var(--text-secondary)]">{a.source}</div>
                </div>
              ))}
            </div>
          </details>
        )}

        {session && review.length > 0 && (question || session.qa) && (
          <InputReview questions={review} answers={session.answers} busy={busy || !!preview}
            onApply={answers_batch => void runTurn({action: session.qa ? "change_answer" : "answer_batch", session, answers_batch}, "Review inputs")} />
        )}
        {session?.qa && <ModelChanges session={session} />}
        {session?.qa?.valid && <CompareBaseline key={session.log?.length} busy={busy} />}
        {session?.qa?.valid && <MeasureNext measurements={measurements} busy={busy}
          onMeasure={() => void runTurn({action: "measure_next", session}, "What should I measure next?")} />}
        {preview && (
          <section className="agent-card" id="agent-preview" aria-live="polite">
            <strong>Preview · canvas unchanged</strong>
            {preview.response.messages.map((m, i) => <div className="text-xs" key={i}>{m.text}</div>)}
            {preview.response.diagram?.edges.map((edge, i) => {
              const original = (JSON.parse(preview.revision) as AgentSession["diagram"])?.edges.find(e => e.id === edge.id);
              if (!original || original.amount === edge.amount && original.unit === edge.unit) return null;
              return <div className="mono text-xs" key={i}>{edge.flow}: {fmtNum(original.amount)} {original.unit} → {fmtNum(edge.amount)} {edge.unit}</div>;
            })}
            <div className="flex gap-2">
              <button type="button" className="btn btn-primary btn-sm" disabled={!preview.response.qa?.valid} onClick={() => {
                if (JSON.stringify(window.__ECOLENS_AGENT_BRIDGE__?.getActiveDiagram() ?? null) !== preview.revision) {
                  setFailure("The canvas changed. Request a fresh preview."); setPreview(null); return;
                }
                try { accept(preview.response, false); } catch (err) { setFailure(String(err)); }
              }}>Apply changes</button>
              <button type="button" className="btn btn-sm" onClick={() => setPreview(null)}>Discard</button>
            </div>
          </section>
        )}
        {failure && <div role="alert" className="agent-msg text-[var(--emission)]">{failure}</div>}
        {busy && <div className="agent-msg" role="status">Checking your request… <button type="button" className="btn btn-sm" onClick={cancelTurn}>Cancel</button></div>}
      </div>

      {/* Persistent Composer */}
      <form className="agent-composer" id="agent-composer-form" onSubmit={handleComposerSubmit}>
        <div className="flex gap-1.5">
          <input
            ref={promptRef}
            id="agent-prompt-input"
            className="input flex-1 min-w-0"
            type="text"
            placeholder={
              session?.qa
                ? "Edit structure ('add recycling credit') or ask LCA question (New for next product)..."
                : session?.plan
                ? "Ask a question or edit structure (e.g. 'add cold storage')..."
                : "e.g. Build an LCA of 1 kg CEM I cement..."
            }
            disabled={busy}
          />
          <Button id="agent-start-btn" variant="primary" size="sm" type="submit" disabled={busy}>
            <Send className="h-3.5 w-3.5" />
            <span>{session ? "Send" : "Plan"}</span>
          </Button>
        </div>
      </form>
    </div>
  );
}
