import { autoLayoutDiagram } from "../editor/layout.js?v=20261206";
import { store } from "../state.js?v=20261206";
import { showToast } from "../utils.js?v=20261206";

export function toggleAgentPanel(forceOpen = null) {
  if (window.__ECOLENS_AGENT_CTRL__) {
    window.__ECOLENS_AGENT_CTRL__.toggle(forceOpen);
    return;
  }
  const ws = document.getElementById("workspace-grid");
  const btn = document.getElementById("btn-agent-toggle");
  if (!ws) return;
  const open = forceOpen !== null ? Boolean(forceOpen) : !ws.classList.contains("show-agent");
  ws.classList.toggle("show-agent", open);
  btn?.classList.toggle("is-active", open);
}

export function initAgentPanel(canvas, _actions, onSyncComplete) {
  window.__ECOLENS_AGENT_BRIDGE__ = {
    getBaseline() {
      return store.baseline || null;
    },
    canApply() {
      return !store.subStack.length;
    },
    syncDiagram(diagram, initial = false) {
      if (store.subStack.length) throw new Error("Return to the parent canvas to apply this change.");
      const next = initial ? autoLayoutDiagram(diagram) || diagram : diagram;
      store.setDiagram(next, { recordHistory: true });
      if (initial) canvas.fitToDiagram();
      if (onSyncComplete) onSyncComplete();
    },
    getActiveDiagram() {
      return store.getActiveDiagramForApi();
    },
    saveBaseline() {
      store.saveAsBaseline();
    },
    notifyToast(message) {
      showToast(message);
    },
    getProjectName() {
      return store.diagram?.project?.name || "Agent Snapshot";
    },
  };

  if (window.__ECOLENS_AGENT_CTRL__) {
    return window.__ECOLENS_AGENT_CTRL__;
  }

  return {
    toggle: toggleAgentPanel,
    startPrompt(promptText, dataMode = "hybrid") {
      if (window.__ECOLENS_AGENT_CTRL__) {
        window.__ECOLENS_AGENT_CTRL__.startPrompt(promptText, dataMode);
        return;
      }
      toggleAgentPanel(true);
      window.__ECOLENS_PENDING_AGENT__ = { prompt: promptText, mode: dataMode };
    },
  };
}
