import { store } from "../state.js?v=20261206";
import { renderEdgeGroupProperties, renderEdgeProperties } from "./properties-edge.js?v=20261206";
import { renderNodeProperties } from "./properties-node.js?v=20261206";
import { renderProjectProperties } from "./properties-project.js?v=20261206";

let lastTargetKey = null;

export function renderPropertiesPanel(handlers = {}) {
  const panel = document.getElementById("properties-panel");
  const titleEl = document.getElementById("properties-title");
  const clearBtn = document.getElementById("btn-clear-selection");
  if (!panel || !titleEl || !clearBtn || !store.diagram) return;

  const targetKey = `${store.selection.type || "project"}:${store.selection.id ?? ""}`;
  const openSections = new Set();
  if (lastTargetKey === targetKey) {
    panel.querySelectorAll("details[data-prop-section]").forEach((d) => {
      if (d.open) openSections.add(d.dataset.propSection);
    });
  }
  const prevScroll = lastTargetKey === targetKey ? panel.scrollTop : 0;
  lastTargetKey = targetKey;

  if (store.selection.type === "node") {
    renderNodeProperties(panel, titleEl, clearBtn, store.selection.id, handlers, renderProjectProperties);
  } else if (store.selection.type === "edge") {
    renderEdgeProperties(panel, titleEl, clearBtn, store.selection.id, renderProjectProperties);
  } else if (store.selection.type === "edge_group") {
    renderEdgeGroupProperties(panel, titleEl, clearBtn, store.selection.id, renderProjectProperties);
  } else {
    renderProjectProperties(panel, titleEl, clearBtn);
  }

  if (openSections.size) {
    panel.querySelectorAll("details[data-prop-section]").forEach((d) => {
      if (openSections.has(d.dataset.propSection)) {
        d.open = true;
      }
    });
  }
  panel.scrollTop = prevScroll;
}
