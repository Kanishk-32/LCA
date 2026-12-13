import { autoLayoutDiagram } from "../editor/layout.js?v=20261206";
import { store } from "../state.js?v=20261206";
import { escapeHtml, showToast } from "../utils.js?v=20261206";
import { agentApi } from "./agent-api.js";
import { agentStore } from "./agent-state.js";
import { renderAssumptionLedger } from "./ledger.js";
import { bindQuestionCardHandlers, renderQuestionCard } from "./question-card.js";
import { renderResultCard } from "./result-card.js";

const STEPS = [
  { key: "plan", label: "1. Plan" },
  { key: "questions", label: "2. Inputs" },
  { key: "structure", label: "3. Build" },
  { key: "verify", label: "4. QA" },
  { key: "result", label: "5. Result" },
];

function _phaseIndex(phase) {
  const map = { intent: 0, plan: 0, scope: 1, questions: 1, structure: 2, verify: 3, result: 4 };
  return map[phase] ?? 0;
}

export function toggleAgentPanel(forceOpen = null) {
  const ws = document.getElementById("workspace-grid");
  const btn = document.getElementById("btn-agent-toggle");
  if (!ws) return;
  const open = forceOpen !== null ? Boolean(forceOpen) : !ws.classList.contains("show-agent");
  ws.classList.toggle("show-agent", open);
  btn?.classList.toggle("is-active", open);
  agentStore.panelOpen = open;
}

export function initAgentPanel(canvas, actions, onSyncComplete) {
  const dock = document.getElementById("agent-dock");
  if (!dock) return;

  async function runTurn(payload, userEcho = null) {
    if (agentStore.busy) return;
    agentStore.busy = true;
    agentStore.notify();
    try {
      const resp = await agentApi.turn(payload);
      agentStore.busy = false;
      agentStore.applyTurnResponse(resp, userEcho);
      if (resp.diagram) {
        const laidOut = autoLayoutDiagram(resp.diagram) || resp.diagram;
        store.setDiagram(laidOut, { recordHistory: true });
        canvas.fitToDiagram();
        if (onSyncComplete) onSyncComplete();
      }
      _syncTopbarGradeBadge();
    } catch (err) {
      agentStore.busy = false;
      agentStore.notify();
      showToast(err.message || "LCA Agent request failed.");
    }
  }

  function _syncTopbarGradeBadge() {
    const pill = document.getElementById("agent-grade-badge");
    if (!pill) return;
    const grade = agentStore.session?.qa?.grade;
    if (!grade) {
      pill.classList.add("hidden");
      return;
    }
    pill.className = `agent-grade-badge agent-grade-${grade}`;
    pill.textContent = `Agent: ${grade}`;
    pill.classList.remove("hidden");
  }

  function _renderPlanCard(session) {
    const plan = session?.plan;
    if (!plan || session.qa) return "";
    if (session.phase !== "plan" && plan.approved) return "";
    return `
      <div class="agent-card" id="agent-plan-card">
        <div class="agent-card-title">
          <span>${escapeHtml(plan.title)}</span>
          <span class="agent-stage-tag">${plan.stages.length} stages</span>
        </div>
        <div style="font-size:0.72rem;color:var(--text-secondary);line-height:1.4;">${escapeHtml(plan.rationale || "")}</div>
        <div style="display:flex;flex-direction:column;gap:4px;">
          ${plan.stages
            .map(
              (st) => `
              <div class="agent-stage-row">
                <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
                  <span class="agent-stage-tag">${escapeHtml(st.node_type)}</span>
                  <span style="margin-left:5px;">${escapeHtml(st.name)}</span>
                </div>
                <button class="btn btn-sm btn-ghost" type="button" data-plan-remove="${escapeHtml(st.id)}" title="Remove stage" style="padding:1px 6px;">×</button>
              </div>`
            )
            .join("")}
        </div>
        <form id="agent-add-stage-form" style="display:flex;gap:5px;">
          <input id="agent-new-stage-name" class="input" type="text" placeholder="Add stage (e.g. cold storage)..." style="flex:1;min-width:0;font-size:0.74rem;" />
          <button class="btn btn-sm" type="submit">+ Stage</button>
        </form>
        <div style="display:flex;flex-wrap:wrap;gap:6px;">
          <button id="agent-plan-approve" class="btn btn-sm btn-primary" type="button" style="flex:1;">Refine Inputs →</button>
          <button id="agent-skip-build" class="btn btn-sm" type="button">Build Now</button>
        </div>
      </div>`;
  }

  function render() {
    const s = agentStore.session;
    const mode = s?.data_mode || "hybrid";
    const activeIdx = s ? _phaseIndex(s.phase) : 0;

    dock.innerHTML = `
      <div class="agent-header">
        <div class="agent-header-title">
          <span>LCA Agent</span>
          ${s?.qa?.grade ? `<span class="agent-grade-badge agent-grade-${escapeHtml(s.qa.grade)}">${escapeHtml(s.qa.grade)}</span>` : ""}
        </div>
        <div style="display:flex;gap:4px;">
          ${s ? `<button id="agent-reset-btn" class="btn btn-sm btn-ghost" type="button" title="Start new session">New</button>` : ""}
          <button id="agent-close-btn" class="btn btn-sm btn-ghost" type="button" title="Close Agent">✕</button>
        </div>
      </div>

      <div class="agent-stepper">
        ${STEPS.map((st, idx) => {
          const cls = idx === activeIdx ? "is-active" : idx < activeIdx ? "is-done" : "";
          return `<div class="agent-step-pill ${cls}">${escapeHtml(st.label)}</div>`;
        }).join("")}
      </div>

      <div class="agent-mode-bar">
        <span style="color:var(--text-secondary);font-weight:600;">Data Mode</span>
        <div class="agent-mode-pills">
          <button id="agent-mode-hybrid" class="agent-mode-btn ${mode === "hybrid" ? "is-active" : ""}" type="button" title="Use optional database links when verified">Hybrid</button>
          <button id="agent-mode-no-db" class="agent-mode-btn ${mode === "no_database" ? "is-active" : ""}" type="button" title="Plan & build strictly from your answers and formulas (0 database calls)">No Database</button>
        </div>
      </div>

      <div class="agent-scroll" id="agent-scroll-body">
        ${
          !s
            ? `<div class="agent-card">
                <div class="agent-card-title"><span>Describe any product or process</span></div>
                <div style="font-size:0.74rem;color:var(--text-secondary);line-height:1.45;">
                  Ask for <em>any</em> product — whether inside our 40+ databases or brand new (e.g. a mushroom farm, algae film, or gold mining). Choose <strong>No Database</strong> to build strictly from your own numbers.
                </div>
                <div class="agent-chip-row">
                  <button class="agent-chip" type="button" data-agent-example="Build an LCA of combustion of polyethylene">PE combustion</button>
                  <button class="agent-chip" type="button" data-agent-example="Build an LCA of 1 kg gold mining">Gold mining</button>
                  <button class="agent-chip" type="button" data-agent-example="Build an LCA of a vertical mushroom farm — don't use the database">Mushroom farm (No DB)</button>
                </div>
              </div>`
            : ""
        }
        ${agentStore.messages
          .map(
            (m) =>
              `<div class="agent-msg ${m.role === "user" ? "is-user" : m.role === "system" ? "is-system" : ""}">${escapeHtml(m.text)}</div>`
          )
          .join("")}
        ${_renderPlanCard(s)}
        ${renderQuestionCard(agentStore.question, {})}
        ${renderResultCard(s, s?.qa, agentStore.explanation)}
        ${renderAssumptionLedger(s)}
        ${agentStore.busy ? `<div class="agent-msg" style="opacity:0.75;">Thinking and verifying model…</div>` : ""}
      </div>

      <form class="agent-composer" id="agent-composer-form">
        <div style="display:flex;gap:6px;">
          <input
            id="agent-prompt-input"
            class="input"
            type="text"
            placeholder="${s ? "Ask to modify structure (e.g. 'add recycling credit')..." : "e.g. Build an LCA of a cotton T-shirt..."}"
            style="flex:1;min-width:0;"
            ${agentStore.busy ? "disabled" : ""}
          />
          <button id="agent-start-btn" class="btn btn-sm btn-primary" type="submit" ${agentStore.busy ? "disabled" : ""}>
            ${s ? "Send" : "Plan"}
          </button>
        </div>
      </form>`;

    // Bind events cleanly after DOM update
    dock.querySelector("#agent-close-btn")?.addEventListener("click", () => toggleAgentPanel(false));
    dock.querySelector("#agent-reset-btn")?.addEventListener("click", () => agentStore.reset());

    dock.querySelector("#agent-mode-hybrid")?.addEventListener("click", () => {
      if (s && s.data_mode !== "hybrid") runTurn({ action: "set_data_mode", session: s, data_mode: "hybrid" });
      else if (!s) {
        dock.querySelector("#agent-mode-hybrid")?.classList.add("is-active");
        dock.querySelector("#agent-mode-no-db")?.classList.remove("is-active");
      }
    });
    dock.querySelector("#agent-mode-no-db")?.addEventListener("click", () => {
      if (s && s.data_mode !== "no_database") runTurn({ action: "set_data_mode", session: s, data_mode: "no_database" });
      else if (!s) {
        dock.querySelector("#agent-mode-no-db")?.classList.add("is-active");
        dock.querySelector("#agent-mode-hybrid")?.classList.remove("is-active");
      }
    });

    dock.querySelectorAll("[data-agent-example]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const prompt = btn.getAttribute("data-agent-example") || "";
        const selectedNoDb = dock.querySelector("#agent-mode-no-db")?.classList.contains("is-active");
        runTurn({ action: "start", user_input: prompt, data_mode: selectedNoDb ? "no_database" : "hybrid" }, prompt);
      });
    });

    dock.querySelectorAll("[data-plan-remove]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sid = btn.getAttribute("data-plan-remove");
        if (s && sid) runTurn({ action: "edit_plan", session: s, plan_edit: { operation: "remove_stage", stage_id: sid } });
      });
    });

    dock.querySelector("#agent-add-stage-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const name = dock.querySelector("#agent-new-stage-name")?.value?.trim();
      if (!name || !s) return;
      const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "custom_step";
      runTurn({
        action: "edit_plan",
        session: s,
        plan_edit: {
          operation: "add_stage",
          stage: { id: slug, name, node_type: "process", stage: "gate", ghg_scope: "scope_1" },
        },
      });
    });

    dock.querySelector("#agent-plan-approve")?.addEventListener("click", () => {
      if (s) runTurn({ action: "approve_plan", session: s });
    });

    dock.querySelector("#agent-skip-build")?.addEventListener("click", () => {
      if (s) runTurn({ action: "skip_default", session: s });
    });

    bindQuestionCardHandlers(dock, agentStore.question, {
      onAnswer: (ans) => runTurn({ action: "answer", session: s, answer: ans }, `${ans.value}${ans.unit ? ` ${ans.unit}` : ""}`),
      onUnsure: (q) => runTurn({ action: "answer", session: s, answer: { qid: q.id, value: "__unsure__", origin: "unsure" } }, "Not sure (use default)"),
      onBuildNow: () => runTurn({ action: "skip_default", session: s }),
    });

    dock.querySelectorAll("[data-agent-mod]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const op = btn.getAttribute("data-agent-mod");
        if (s && op) runTurn({ action: "modify_structure", session: s, structure_edit: { operation: op } }, btn.textContent?.trim());
      });
    });

    dock.querySelector("#agent-recheck-canvas")?.addEventListener("click", () => {
      if (s) runTurn({ action: "recheck_user_diagram", session: s, diagram: store.getActiveDiagramForApi() }, "Re-verify canvas edits");
    });

    dock.querySelector("#agent-clone-scenario")?.addEventListener("click", () => {
      if (!s) return;
      store.saveAsBaseline();
      runTurn({ action: "clone_scenario", session: s, user_input: store.diagram?.project?.name || "Agent Snapshot" });
      showToast("Saved scenario snapshot & baseline.");
    });

    dock.querySelector("#agent-composer-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const input = dock.querySelector("#agent-prompt-input");
      const text = input?.value?.trim();
      if (!text) return;
      const selectedNoDb = dock.querySelector("#agent-mode-no-db")?.classList.contains("is-active");
      if (!s) {
        runTurn({ action: "start", user_input: text, data_mode: selectedNoDb ? "no_database" : "hybrid" }, text);
      } else {
        runTurn({ action: "modify_structure", session: s, user_input: text }, text);
      }
    });

    const bodyEl = dock.querySelector("#agent-scroll-body");
    if (bodyEl) bodyEl.scrollTop = bodyEl.scrollHeight;
    _syncTopbarGradeBadge();
  }

  agentStore.subscribe(render);
  render();

  return {
    toggle: toggleAgentPanel,
    startPrompt(promptText, dataMode = "hybrid") {
      toggleAgentPanel(true);
      agentStore.reset();
      runTurn({ action: "start", user_input: promptText, data_mode: dataMode }, promptText);
    },
  };
}
