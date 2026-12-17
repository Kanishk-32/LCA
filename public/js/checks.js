import { api } from "./api.js?v=20261206";
import { store } from "./state.js?v=20261206";
import { debounce, escapeHtml } from "./utils.js?v=20261206";

let drawerOpen = false;
let checkSeq = 0;

export async function runChecksNow() {
  const diag = store.getRootDiagramForSolve?.() || store.diagram;
  if (!diag) return null;
  if (!diag.nodes || diag.nodes.length === 0) {
    store.setValidation({
      valid: false,
      issues: [
        {
          severity: "info",
          code: "empty_canvas",
          message: "Blank canvas — add nodes from the left palette or ask the LCA Agent.",
        },
      ],
      balances: [],
    });
    return null;
  }
  const seq = ++checkSeq;
  try {
    const report = await api.checkDiagram(diag);
    if (seq !== checkSeq) return report;
    store.setValidation(report);

    if (report.valid && diag.project?.method) {
      try {
        const calc = await api.calculate(diag);
        if (seq === checkSeq) {
          store.setCalculation(calc);
        }
      } catch {
        // Ignore silent auto-calc errors; explicit Calculate surfaces details.
      }
    }
    return report;
  } catch (err) {
    if (seq === checkSeq) {
      store.setValidation({
        valid: false,
        issues: [{ severity: "error", code: "api_error", message: err.message }],
        balances: [],
      });
    }
    return null;
  }
}

export const scheduleLiveCheck = debounce(() => {
  runChecksNow();
}, 400);

export function renderChecksDock({ onFocusNode, onFocusEdge }) {
  const summaryEl = document.getElementById("checks-summary");
  const drawerEl = document.getElementById("checks-drawer");
  const toggleBtn = document.getElementById("btn-toggle-checks");
  if (!summaryEl || !drawerEl) return;

  const report = store.validation;
  if (!report) {
    summaryEl.innerHTML = `<span class="check-chip info">Ready to validate</span>`;
    drawerEl.innerHTML = "";
    return;
  }

  const errors = report.issues.filter((i) => i.severity === "error");
  const warnings = report.issues.filter((i) => i.severity === "warning");
  const infos = report.issues.filter((i) => i.severity === "info");

  const chips = [];
  if (report.valid) {
    chips.push(`<span class="check-chip ok">✔ Ready to calculate</span>`);
  } else {
    chips.push(`<span class="check-chip error">✖ ${errors.length} error${errors.length === 1 ? "" : "s"}</span>`);
  }
  if (warnings.length) {
    chips.push(`<span class="check-chip warning">⚠ ${warnings.length} warning${warnings.length === 1 ? "" : "s"}</span>`);
  }
  if (infos.length) {
    chips.push(`<span class="check-chip info">${infos.length} note${infos.length === 1 ? "" : "s"}</span>`);
  }

  const firstActionable = errors[0] || warnings[0];
  if (firstActionable) {
    chips.push(`<span style="font-size: 0.8rem; color: var(--text-secondary);">${escapeHtml(firstActionable.message)}</span>`);
  }

  summaryEl.innerHTML = chips.join("");
  if (toggleBtn) {
    toggleBtn.textContent = drawerOpen ? "Details ▴" : "Details ▾";
  }

  if (!report.issues.length) {
    drawerEl.innerHTML = `<div style="font-size: 0.82rem; color: var(--ok);">All unit, connectivity, and balance checks passed.</div>`;
  } else {
    drawerEl.innerHTML = report.issues
      .map((issue, idx) => {
        const icon = issue.severity === "error" ? "✖" : issue.severity === "warning" ? "⚠" : "ℹ";
        return `
          <button
            class="check-chip ${escapeHtml(issue.severity)}"
            data-issue-idx="${idx}"
            type="button"
            style="justify-content: flex-start; border-radius: 6px; padding: 6px 10px; text-align: left;"
          >
            <span>${icon}</span>
            <span>${escapeHtml(issue.message)}</span>
          </button>
        `;
      })
      .join("");

    drawerEl.querySelectorAll("[data-issue-idx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const issue = report.issues[Number(btn.dataset.issueIdx)];
        if (!issue) return;
        const nodes = store.diagram?.nodes || [];
        const edges = store.diagram?.edges || [];
        if (issue.node_id && nodes.some((n) => n.id === issue.node_id) && onFocusNode) {
          onFocusNode(issue.node_id);
        } else if (
          !store.isInSubDiagram() &&
          issue.edge_index !== null &&
          issue.edge_index !== undefined &&
          edges[issue.edge_index] &&
          onFocusEdge
        ) {
          onFocusEdge(issue.edge_index);
        } else if (store.isInSubDiagram() && issue.node_id && onFocusNode) {
          const parts = String(issue.node_id).split("__");
          const suffix = parts[parts.length - 1];
          if (nodes.some((n) => n.id === suffix)) onFocusNode(suffix);
        }
      });
    });
  }

  drawerEl.classList.toggle("hidden", !drawerOpen);
}

export function initChecksToggle() {
  const toggleBtn = document.getElementById("btn-toggle-checks");
  const drawerEl = document.getElementById("checks-drawer");
  if (!toggleBtn || !drawerEl) return;

  toggleBtn.addEventListener("click", () => {
    drawerOpen = !drawerOpen;
    drawerEl.classList.toggle("hidden", !drawerOpen);
    toggleBtn.textContent = drawerOpen ? "Details ▴" : "Details ▾";
  });
}
