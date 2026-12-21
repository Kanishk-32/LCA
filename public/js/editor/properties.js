import { store } from "../state.js?v=20261206";
import { showToast } from "../utils.js?v=20261206";

export function renderPropertiesPanel(handlers = {}) {
  const prev = window.__ECOLENS_WORKSPACE_BRIDGE__ || {};
  window.__ECOLENS_WORKSPACE_BRIDGE__ = {
    mutate: (fn) => store.mutate(fn),
    select: (type, id) => store.select(type, id),
    setConnectMode: (enabled, fromId) => store.setConnectMode(enabled, fromId),
    deleteNode: (id) => store.deleteNode(id),
    deleteEdge: (idx) => store.deleteEdge(idx),
    notifyToast: (msg) => showToast(msg),
    libraryHandlers: prev.libraryHandlers || {},
    propertiesHandlers: handlers || {},
  };
  const snap = {
    diagram: store.diagram,
    selection: store.selection,
    library: store.library,
    apiOnline: store.apiOnline,
    runtimeDefaults: store.runtimeDefaults,
    calculation: store.calculation || null,
    validation: store.validation || null,
  };
  if (window.__ECOLENS_SIDEBARS_CTRL__) {
    window.__ECOLENS_SIDEBARS_CTRL__.sync(snap);
    return;
  }
  window.__ECOLENS_PENDING_SIDEBARS__ = snap;
}
