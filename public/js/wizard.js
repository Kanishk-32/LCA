import { store } from "./state.js?v=20261206";
import { escapeHtml } from "./utils.js?v=20261206";

export function openWizardModal({ onRunCheck, onRunCalculate }) {
  if (!store.diagram) return;

  const existing = document.getElementById("wizard-modal-backdrop");
  if (existing) existing.remove();

  const backdrop = document.createElement("div");
  backdrop.id = "wizard-modal-backdrop";
  backdrop.className = "modal-backdrop";

  const nodes = store.diagram.nodes || [];
  const edges = store.diagram.edges || [];
  const hasSource = nodes.some((n) => n.type === "source");
  const hasProcess = nodes.some((n) => n.type === "process" || n.type === "transport");
  const hasProduct = nodes.some((n) => n.type === "product");
  const hasEmission = edges.some((e) => e.kind === "emission") || hasSource;
  const nonZeroFlows = edges.filter((e) => e.amount > 0).length;

  const checklistItem = (done, title, hint) => `
    <div style="display: flex; align-items: flex-start; gap: 10px; padding: 10px; border: 1px solid var(--border); border-radius: var(--radius-sm); background: ${done ? "var(--bg-subtle)" : "var(--bg-surface)"};">
      <span style="font-weight: 700; color: ${done ? "var(--ok)" : "var(--warn)"};">${done ? "✔" : "○"}</span>
      <div>
        <div style="font-size: 0.86rem; font-weight: 650;">${escapeHtml(title)}</div>
        <div style="font-size: 0.78rem; color: var(--text-secondary);">${escapeHtml(hint)}</div>
      </div>
    </div>
  `;

  backdrop.innerHTML = `
    <div class="modal-card">
      <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px;">
        <div>
          <span class="badge">Guided Footprint Checklist</span>
          <h3 style="margin: 8px 0 2px;">${escapeHtml(store.diagram.project.name)}</h3>
        </div>
        <button class="btn btn-sm btn-ghost" id="wizard-close" type="button">✕</button>
      </div>

      <p style="font-size: 0.86rem; color: var(--text-secondary); margin: 0 0 14px;">
        Follow these four simple checks for any product, operation, or service LCA model:
      </p>

      <div style="display: grid; gap: 8px; margin-bottom: 16px;">
        ${checklistItem(
          Boolean(store.diagram.project.functional_unit?.node),
          "1. Functional unit defined",
          `Current: ${store.diagram.project.functional_unit.amount} ${store.diagram.project.functional_unit.unit} (click the blue FU pill in the top bar to adjust).`
        )}
        ${checklistItem(
          hasSource && hasProcess && hasProduct,
          "2. Inputs, steps, and output placed",
          "Pick a Starting Structure or drag building blocks from the left Library panel."
        )}
        ${checklistItem(
          edges.length > 0 && nonZeroFlows === edges.length,
          "3. Flows connected with amounts & sources",
          `${nonZeroFlows}/${edges.length} flows have non-zero quantities. Double-click any flow pill to edit quickly.`
        )}
        ${checklistItem(
          hasEmission,
          "4. Emissions & background sources ready",
          "Source inputs calculate generic background emissions automatically; link direct process emissions to Environment."
        )}
      </div>

      <div style="display: flex; justify-content: flex-end; gap: 8px;">
        <button class="btn" id="wizard-check" type="button">Run Validation</button>
        <button class="btn btn-primary" id="wizard-calc" type="button">Calculate Footprint →</button>
      </div>
    </div>
  `;

  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) backdrop.remove();
  });
  backdrop.querySelector("#wizard-close")?.addEventListener("click", () => backdrop.remove());
  backdrop.querySelector("#wizard-check")?.addEventListener("click", async () => {
    backdrop.remove();
    if (onRunCheck) await onRunCheck();
  });
  backdrop.querySelector("#wizard-calc")?.addEventListener("click", async () => {
    backdrop.remove();
    if (onRunCalculate) await onRunCalculate();
  });

  document.body.appendChild(backdrop);
}
