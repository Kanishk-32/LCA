import { escapeHtml } from "../utils.js?v=20261206";

export function renderQuestionCard(question, { onAnswer, onUnsure, onBuildNow }) {
  if (!question) return "";

  const defVal = question.default?.value ?? "";
  const defUnit = question.default?.unit || question.unit_options?.[0] || "";
  const termHint = question.term ? `<span class="agent-stage-tag">${escapeHtml(question.term)}</span>` : "";

  let inputHtml = "";
  if (question.type === "choice" && Array.isArray(question.choices) && question.choices.length) {
    inputHtml = `
      <div style="display:flex;flex-direction:column;gap:6px;">
        ${question.choices
          .map(
            (ch) => `
            <button class="agent-choice-btn" type="button" data-agent-choice="${escapeHtml(ch.id)}">
              <strong>${escapeHtml(ch.label)}</strong>
              ${ch.hint ? `<span>${escapeHtml(ch.hint)}</span>` : ""}
            </button>`
          )
          .join("")}
      </div>`;
  } else {
    const unitSelect =
      Array.isArray(question.unit_options) && question.unit_options.length
        ? `<select id="agent-q-unit" class="select" style="width:92px;">
             ${question.unit_options
               .map(
                 (u) =>
                   `<option value="${escapeHtml(u)}" ${u === defUnit ? "selected" : ""}>${escapeHtml(u)}</option>`
               )
               .join("")}
           </select>`
        : defUnit
          ? `<span class="mono" style="font-size:0.76rem;color:var(--text-secondary);padding:0 6px;">${escapeHtml(defUnit)}</span>`
          : "";

    inputHtml = `
      <form id="agent-q-form" style="display:flex;gap:6px;align-items:center;">
        <input
          id="agent-q-value"
          class="input mono"
          type="${question.type === "number" || question.type === "range" ? "number" : "text"}"
          step="any"
          value="${escapeHtml(String(defVal))}"
          style="flex:1;min-width:0;"
        />
        ${unitSelect}
        <button class="btn btn-sm btn-primary" type="submit">Apply</button>
      </form>`;
  }

  return `
    <div class="agent-card" id="agent-question-card" data-qid="${escapeHtml(question.id)}">
      <div class="agent-card-title">
        <span>${escapeHtml(question.text)}</span>
        ${termHint}
      </div>
      ${
        question.why
          ? `<div style="font-size:0.72rem;color:var(--text-secondary);line-height:1.4;">Why this matters: ${escapeHtml(question.why)}</div>`
          : ""
      }
      ${inputHtml}
      <div style="display:flex;flex-wrap:wrap;gap:6px;padding-top:4px;border-top:1px dashed var(--border);">
        <button id="agent-q-unsure" class="btn btn-sm" type="button" title="${escapeHtml(question.default?.source || "Documented screening default")}">
          Use default / Not sure
        </button>
        <button id="agent-skip-build" class="btn btn-sm btn-ghost" type="button">
          Build structure now (skip remaining)
        </button>
      </div>
    </div>`;
}

export function bindQuestionCardHandlers(container, question, { onAnswer, onUnsure, onBuildNow }) {
  if (!question) return;

  container.querySelectorAll("[data-agent-choice]").forEach((btn) => {
    btn.addEventListener("click", () => {
      onAnswer({ qid: question.id, value: btn.getAttribute("data-agent-choice"), origin: "user" });
    });
  });

  const form = container.querySelector("#agent-q-form");
  form?.addEventListener("submit", (e) => {
    e.preventDefault();
    const rawVal = container.querySelector("#agent-q-value")?.value ?? "";
    const unitEl = container.querySelector("#agent-q-unit");
    const unitVal = unitEl ? unitEl.value : question.default?.unit || null;
    const val = question.type === "number" || question.type === "range" ? Number(rawVal) : rawVal;
    if ((question.type === "number" || question.type === "range") && !Number.isFinite(val)) return;
    onAnswer({ qid: question.id, value: val, unit: unitVal, origin: "user" });
  });

  container.querySelector("#agent-q-unsure")?.addEventListener("click", () => onUnsure(question));
  container.querySelector("#agent-skip-build")?.addEventListener("click", () => onBuildNow());
}
