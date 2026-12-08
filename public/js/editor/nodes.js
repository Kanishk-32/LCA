import { getNodeHeatInfo } from "../results/heatmap.js?v=20261206";
import { store } from "../state.js?v=20261206";
import { escapeHtml, formatNumber } from "../utils.js?v=20261206";

export const NODE_WIDTH = 186;
export const NODE_HEIGHT = 76;

const TYPE_ICONS = {
  source: "◉",
  process: "⚙",
  transport: "⛟",
  product: "⚑",
  environment: "☁",
  waste: "♻",
  boundary: "▢",
};

const DEFAULT_STAGE_BY_TYPE = {
  source: "cradle",
  process: "gate",
  transport: "gate",
  product: "gate",
  waste: "grave",
  environment: "gate",
  boundary: "gate",
};

function isNodeInScope(node) {
  const scopeId = store.diagram?.project?.scope;
  if (!scopeId || node.type === "environment" || node.type === "boundary") return true;
  const scope = (store.library.scopes || []).find((s) => s.id === scopeId);
  if (!scope) return true;
  const stage = node.stage || DEFAULT_STAGE_BY_TYPE[node.type] || "gate";
  return scope.included_stages.includes(stage);
}

function nodeIssueSeverity(nodeId) {
  const issues = store.validation?.issues || [];
  let level = null;
  for (const issue of issues) {
    if (issue.node_id !== nodeId) continue;
    if (issue.severity === "error") return "error";
    if (issue.severity === "warning") level = "warning";
  }
  return level;
}

export function renderNodes({
  getScale,
  onMoveLive,
  onStartPortDrag,
  onCompleteConnect,
  onEnterSubDiagram,
}) {
  const layer = document.getElementById("canvas-nodes-layer");
  const boundariesLayer = document.getElementById("canvas-boundaries-layer");
  if (!layer || !store.diagram) return;
  layer.innerHTML = "";
  if (boundariesLayer) boundariesLayer.innerHTML = "";

  const fuNodeId = store.diagram.project.functional_unit?.node;

  for (const node of store.diagram.nodes) {
    const el = document.createElement("div");
    const isSelected = store.selection.type === "node" && store.selection.id === node.id;
    const severity = nodeIssueSeverity(node.id);
    const inScope = isNodeInScope(node);
    const isBoundary = node.type === "boundary";
    const boundaryClass = isBoundary
      ? /foreground/i.test(node.name)
        ? "is-foreground"
        : /background/i.test(node.name)
          ? "is-background"
          : ""
      : "";

    el.className = [
      "flow-node",
      isSelected ? "is-selected" : "",
      severity ? `is-${severity}` : "",
      !inScope ? "is-out-of-scope" : "",
      boundaryClass,
    ]
      .filter(Boolean)
      .join(" ");
    el.dataset.nodeId = node.id;
    el.dataset.type = node.type;
    el.tabIndex = 0;
    el.setAttribute("role", "button");
    el.setAttribute("aria-label", `${node.type} step: ${node.name}`);
    el.style.left = `${node.x}px`;
    el.style.top = `${node.y}px`;
    if (isBoundary) {
      el.style.width = `${node.width || 420}px`;
      el.style.height = `${node.height || 260}px`;
    }

    el.addEventListener("keydown", (keyEvent) => {
      if (keyEvent.key === "Enter" || keyEvent.key === " ") {
        keyEvent.preventDefault();
        store.select("node", node.id);
      }
    });

    if (isBoundary) {
      el.innerHTML = `
        <div class="boundary-drag-strip boundary-drag-top" title="Drag to move boundary"></div>
        <div class="boundary-drag-strip boundary-drag-right" title="Drag to move boundary"></div>
        <div class="boundary-drag-strip boundary-drag-bottom" title="Drag to move boundary"></div>
        <div class="boundary-drag-strip boundary-drag-left" title="Drag to move boundary"></div>
        <div class="boundary-badge">${escapeHtml(node.name)}</div>
        <div class="boundary-resize-handle" title="Drag to resize boundary"></div>
      `;

      el.addEventListener("mousedown", (event) => {
        if (event.button !== 0) return;
        if (event.target.closest(".boundary-resize-handle")) return;
        event.stopPropagation();
        store.select("node", node.id);

        const startMouseX = event.clientX;
        const startMouseY = event.clientY;
        const startNodeX = node.x;
        const startNodeY = node.y;
        let moved = false;

        const onMouseMove = (moveEvent) => {
          const scale = getScale();
          const dx = (moveEvent.clientX - startMouseX) / scale;
          const dy = (moveEvent.clientY - startMouseY) / scale;
          if (Math.abs(dx) > 2 || Math.abs(dy) > 2) moved = true;
          node.x = Math.max(0, Math.round((startNodeX + dx) / 10) * 10);
          node.y = Math.max(0, Math.round((startNodeY + dy) / 10) * 10);
          el.style.left = `${node.x}px`;
          el.style.top = `${node.y}px`;
        };

        const onMouseUp = () => {
          window.removeEventListener("mousemove", onMouseMove);
          window.removeEventListener("mouseup", onMouseUp);
          if (moved) {
            const finalX = node.x;
            const finalY = node.y;
            node.x = startNodeX;
            node.y = startNodeY;
            store.mutate((draft) => {
              const target = draft.nodes.find((n) => n.id === node.id);
              if (target) {
                target.x = finalX;
                target.y = finalY;
              }
            });
          }
        };

        window.addEventListener("mousemove", onMouseMove);
        window.addEventListener("mouseup", onMouseUp);
      });

      el.querySelector(".boundary-resize-handle").addEventListener("mousedown", (event) => {
        if (event.button !== 0) return;
        event.stopPropagation();
        store.select("node", node.id);

        const startMouseX = event.clientX;
        const startMouseY = event.clientY;
        const startW = node.width || 420;
        const startH = node.height || 260;
        let resized = false;

        const onMouseMove = (moveEvent) => {
          const scale = getScale();
          const dx = (moveEvent.clientX - startMouseX) / scale;
          const dy = (moveEvent.clientY - startMouseY) / scale;
          if (Math.abs(dx) > 2 || Math.abs(dy) > 2) resized = true;
          node.width = Math.max(120, Math.round((startW + dx) / 10) * 10);
          node.height = Math.max(100, Math.round((startH + dy) / 10) * 10);
          el.style.width = `${node.width}px`;
          el.style.height = `${node.height}px`;
        };

        const onMouseUp = () => {
          window.removeEventListener("mousemove", onMouseMove);
          window.removeEventListener("mouseup", onMouseUp);
          if (resized) {
            const finalW = node.width;
            const finalH = node.height;
            node.width = startW;
            node.height = startH;
            store.mutate((draft) => {
              const target = draft.nodes.find((n) => n.id === node.id);
              if (target) {
                target.width = finalW;
                target.height = finalH;
              }
            });
          }
        };

        window.addEventListener("mousemove", onMouseMove);
        window.addEventListener("mouseup", onMouseUp);
      });

      (boundariesLayer || layer).appendChild(el);
      continue;
    }

    const inCount = store.diagram.edges.filter((e) => e.to === node.id).length;
    const outCount = store.diagram.edges.filter((e) => e.from === node.id).length;
    const isFu = node.id === fuNodeId;
    const heat =
      store.heatmapEnabled && store.calculation
        ? getNodeHeatInfo(node.id, store.calculation)
        : null;
    if (heat) {
      el.style.background = heat.bg;
      if (!isSelected && !severity) el.style.borderColor = heat.border;
    }
    const subNodesCount = node.sub_diagram?.nodes?.length || 0;
    const providerMeta = node.sub_diagram?.provider_meta || null;

    el.innerHTML = `
      <div class="flow-node-accent"></div>
      <div class="node-quickbar">
        <button class="btn btn-sm btn-ghost" data-action="connect" type="button" title="Connect to another node">⇄</button>
        <button class="btn btn-sm btn-ghost" data-action="duplicate" type="button" title="Duplicate node">⧉</button>
        <button class="btn btn-sm btn-ghost" data-action="delete" type="button" title="Delete node">✕</button>
      </div>
      <div class="flow-node-body">
        <div class="flow-node-type">
          <span>${TYPE_ICONS[node.type] || "□"} ${escapeHtml(node.type)}</span>
          <span>${isFu ? "FU" : escapeHtml(node.data_quality === "site_specific" ? "Site" : "Generic")}</span>
        </div>
        <div class="flow-node-name">${escapeHtml(node.name)}</div>
        ${
          subNodesCount || providerMeta
            ? `<div class="node-sub-badge" title="Double-click step to inspect or edit nested flow">${
                providerMeta
                  ? `⊞ ${escapeHtml(providerMeta.geography || providerMeta.db_id)} · ${subNodesCount} nested`
                  : `⊞ ${subNodesCount} nested step${subNodesCount === 1 ? "" : "s"}`
              }</div>`
            : ""
        }
        <div class="flow-node-sub">
          <span>${escapeHtml(node.stage || DEFAULT_STAGE_BY_TYPE[node.type] || "gate")}</span>
          <span>${inScope ? `In: ${inCount} • Out: ${outCount}` : "Outside scope"}</span>
        </div>
        ${
          heat
            ? `<div class="heat-badge mono">${heat.sharePct.toFixed(1)}% • ${formatNumber(heat.impact)} ${escapeHtml(heat.unit)}</div>`
            : ""
        }
      </div>
      <div class="port port-in" data-port="in" title="Drop connection here"></div>
      <div class="port port-out" data-port="out" title="Drag to connect"></div>
    `;

    el.addEventListener("dblclick", (event) => {
      if (event.target.closest("[data-action]") || event.target.closest(".port")) return;
      if ((node.type === "process" || subNodesCount > 0) && onEnterSubDiagram) {
        event.stopPropagation();
        onEnterSubDiagram(node.id);
      }
    });

    el.addEventListener("mousedown", (event) => {
      if (event.button !== 0) return;
      if (event.target.closest("[data-action]")) return;

      if (event.target.dataset.port === "out") {
        event.stopPropagation();
        onStartPortDrag(node.id, event);
        return;
      }

      if (store.connectMode && store.connectFromNodeId && store.connectFromNodeId !== node.id) {
        event.stopPropagation();
        onCompleteConnect(store.connectFromNodeId, node.id);
        return;
      }

      if (store.connectMode && !store.connectFromNodeId) {
        event.stopPropagation();
        store.setConnectMode(true, node.id);
        return;
      }

      event.stopPropagation();
      store.select("node", node.id);

      const startMouseX = event.clientX;
      const startMouseY = event.clientY;
      const startNodeX = node.x;
      const startNodeY = node.y;
      let moved = false;

      const onMouseMove = (moveEvent) => {
        const scale = getScale();
        const dx = (moveEvent.clientX - startMouseX) / scale;
        const dy = (moveEvent.clientY - startMouseY) / scale;
        if (Math.abs(dx) > 2 || Math.abs(dy) > 2) moved = true;
        node.x = Math.max(0, Math.round((startNodeX + dx) / 10) * 10);
        node.y = Math.max(0, Math.round((startNodeY + dy) / 10) * 10);
        el.style.left = `${node.x}px`;
        el.style.top = `${node.y}px`;
        onMoveLive();
      };

      const onMouseUp = () => {
        window.removeEventListener("mousemove", onMouseMove);
        window.removeEventListener("mouseup", onMouseUp);
        if (moved) {
          const finalX = node.x;
          const finalY = node.y;
          node.x = startNodeX;
          node.y = startNodeY;
          store.mutate((draft) => {
            const target = draft.nodes.find((n) => n.id === node.id);
            if (target) {
              target.x = finalX;
              target.y = finalY;
            }
          });
        }
      };

      window.addEventListener("mousemove", onMouseMove);
      window.addEventListener("mouseup", onMouseUp);
    });

    el.querySelectorAll("[data-action]").forEach((btn) => {
      btn.addEventListener("click", (event) => {
        event.stopPropagation();
        const action = btn.dataset.action;
        if (action === "connect") store.setConnectMode(true, node.id);
        else if (action === "duplicate") store.duplicateNode(node.id);
        else if (action === "delete") store.deleteNode(node.id);
      });
    });

    layer.appendChild(el);
  }
}
