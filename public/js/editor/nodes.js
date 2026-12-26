import { getNodeHeatInfo } from "../results/heatmap.js?v=20261226";
import { store } from "../state.js?v=20261206";
import { escapeHtml, formatNumber } from "../utils.js?v=20261206";

export const NODE_WIDTH = 186;
export const NODE_HEIGHT = 76;

const seenNodeIds = new Set();
let initialRenderDone = false;
let lastHeatSignature = "";

function prefersReducedMotion() {
  return Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
}

function heatSignature() {
  if (!store.heatmapEnabled || !store.calculation) return "";
  const total = store.calculation?.result?.solution?.total_impact ?? "";
  return `${total}|${store.heatmapEnabled}`;
}

const DEFAULT_STAGE_BY_TYPE = {
  source: "cradle",
  process: "gate",
  transport: "gate",
  product: "gate",
  waste: "grave",
  environment: "gate",
  boundary: "gate",
};

const GEAR_SVG = `<svg class="pn-icon-gear" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1.03 1.42 1.09H21a2 2 0 1 1 0 4h-.09c-.65.06-1.16.49-1.51 1.09Z"/></svg>`;

const TRUCK_SVG = `<svg class="pn-icon-truck" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="1" y="3" width="15" height="13" rx="2"/><path d="M16 8h4l3 3v5h-7V8z"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/></svg>`;

const CLOUD_SVG = `<svg class="pn-cloud-svg" viewBox="0 0 48 34" width="42" height="30" fill="none" aria-hidden="true"><path d="M13 29h23a9 9 0 0 0 1.3-17.9A12.5 12.5 0 0 0 13.7 9.6 8.5 8.5 0 0 0 13 29Z" fill="var(--cloud-fill)" stroke="var(--cloud-stroke)" stroke-width="2.6" stroke-linejoin="round"/></svg>`;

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

function summarizeSourceMetric(node, edges) {
  const out = edges.filter((e) => e.from === node.id);
  if (!out.length) return "";
  if (out.length === 1) {
    const e = out[0];
    return `${formatNumber(e.amount)} ${e.unit}`;
  }
  const units = new Set(out.map((e) => e.unit));
  if (units.size === 1) {
    const total = out.reduce((acc, e) => acc + (Number(e.amount) || 0), 0);
    return `${formatNumber(total)} ${out[0].unit}`;
  }
  return `${out.length} flows`;
}

function summarizeProductMetric(node, edges, fu) {
  if (fu && fu.node === node.id) {
    return `${formatNumber(fu.amount)} ${fu.unit}`;
  }
  const incoming = edges.filter((e) => e.to === node.id);
  if (incoming.length === 1) {
    return `${formatNumber(incoming[0].amount)} ${incoming[0].unit}`;
  }
  return "";
}

function summarizeSinkMetric(node, edges) {
  const incoming = edges.filter((e) => e.to === node.id);
  if (!incoming.length) return "";
  const count = incoming.length;
  return `${count} ${node.type === "environment" ? (count === 1 ? "emission" : "emissions") : (count === 1 ? "flow" : "flows")}`;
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

  const fu = store.diagram.project.functional_unit || null;
  const fuNodeId = fu?.node;
  const allEdges = store.diagram.edges || [];
  const isFirstRender = !initialRenderDone;
  const isBootRender = !window.__ECOLENS_READY__;
  const reducedMotion = prefersReducedMotion();
  const currentHeatSig = heatSignature();
  const heatChanged = currentHeatSig !== "" && currentHeatSig !== lastHeatSignature;
  let heatIndex = 0;
  const currentIds = new Set(store.diagram.nodes.map((n) => n.id));
  for (const id of [...seenNodeIds]) {
    if (!currentIds.has(id)) seenNodeIds.delete(id);
  }

  for (const node of store.diagram.nodes) {
    const el = document.createElement("div");
    const isSelected = store.selection.type === "node" && store.selection.id === node.id;
    const severity = nodeIssueSeverity(node.id);
    const inScope = isNodeInScope(node);
    const isBoundary = node.type === "boundary";
    const isNewNode = !isFirstRender && !isBootRender && !seenNodeIds.has(node.id);
    seenNodeIds.add(node.id);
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
      isNewNode && !reducedMotion ? "is-entering" : "",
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

    const inCount = allEdges.filter((e) => e.to === node.id).length;
    const outCount = allEdges.filter((e) => e.from === node.id).length;
    const isFu = node.id === fuNodeId;
    const heat =
      store.heatmapEnabled && store.calculation
        ? getNodeHeatInfo(node.id, store.calculation)
        : null;
    if (heat && (node.type === "process" || node.type === "transport")) {
      el.style.setProperty("--heat-bg", heat.bg);
      el.classList.add("has-heat");
      if (heatChanged && !reducedMotion) {
        el.classList.add("is-heat-enter");
        el.style.setProperty("--heat-delay", String(Math.min(heatIndex, 11) * 30));
        heatIndex += 1;
      }
      if (!isSelected && !severity) el.style.borderColor = heat.border;
    }
    const subNodesCount = node.sub_diagram?.nodes?.length || 0;
    const providerMeta = node.sub_diagram?.provider_meta || null;

    const quickbarHtml = `
      <div class="node-quickbar">
        <button class="btn btn-sm btn-ghost" data-action="connect" type="button" title="Connect to another node">⇄</button>
        <button class="btn btn-sm btn-ghost" data-action="duplicate" type="button" title="Duplicate node">⧉</button>
        <button class="btn btn-sm btn-ghost" data-action="delete" type="button" title="Delete node">✕</button>
      </div>
    `;

    const heatHtml = heat
      ? `<div class="heat-badge mono">${heat.sharePct.toFixed(1)}% · ${formatNumber(heat.impact)} ${escapeHtml(heat.unit)}</div>`
      : "";

    if (node.type === "source") {
      const metric = summarizeSourceMetric(node, allEdges);
      el.innerHTML = `
        ${quickbarHtml}
        <div class="pn-place-row pn-place-source">
          <div class="pn-place-text pn-text-right">
            <div class="pn-place-name">${escapeHtml(node.name)}</div>
            ${metric ? `<div class="pn-place-metric mono">${escapeHtml(metric)}</div>` : ""}
            ${heatHtml}
          </div>
          <div class="pn-ring pn-ring-input" aria-hidden="true"><span></span></div>
        </div>
        <div class="port port-in" data-port="in" title="Drop connection here"></div>
        <div class="port port-out" data-port="out" title="Drag to connect"></div>
      `;
    } else if (node.type === "product") {
      const metric = summarizeProductMetric(node, allEdges, fu);
      el.innerHTML = `
        ${quickbarHtml}
        <div class="pn-place-row pn-place-product">
          <div class="pn-ring pn-ring-output" aria-hidden="true"><span></span></div>
          <div class="pn-place-text pn-text-left">
            <div class="pn-place-name">${escapeHtml(node.name)}${isFu ? ' <span class="pn-fu-tag">FU</span>' : ""}</div>
            ${metric ? `<div class="pn-place-metric mono">${escapeHtml(metric)}</div>` : ""}
            ${heatHtml}
          </div>
        </div>
        <div class="port port-in" data-port="in" title="Drop connection here"></div>
        <div class="port port-out" data-port="out" title="Drag to connect"></div>
      `;
    } else if (node.type === "environment") {
      const metric = summarizeSinkMetric(node, allEdges);
      el.innerHTML = `
        ${quickbarHtml}
        <div class="pn-sink pn-sink-env">
          <div class="pn-cloud-icon">${CLOUD_SVG}</div>
          <div class="pn-sink-name">${escapeHtml(node.name)}</div>
          ${metric ? `<div class="pn-sink-count">${escapeHtml(metric)}</div>` : ""}
          ${heatHtml}
        </div>
        <div class="port port-in" data-port="in" title="Drop connection here"></div>
        <div class="port port-out" data-port="out" title="Drag to connect"></div>
      `;
    } else if (node.type === "waste") {
      const metric = summarizeSinkMetric(node, allEdges);
      el.innerHTML = `
        ${quickbarHtml}
        <div class="pn-place-row pn-place-waste">
          <div class="pn-ring pn-ring-waste" aria-hidden="true"><span></span></div>
          <div class="pn-place-text pn-text-left">
            <div class="pn-place-name">${escapeHtml(node.name)}</div>
            ${metric ? `<div class="pn-sink-count pn-sink-count-waste">${escapeHtml(metric)}</div>` : ""}
            ${heatHtml}
          </div>
        </div>
        <div class="port port-in" data-port="in" title="Drop connection here"></div>
        <div class="port port-out" data-port="out" title="Drag to connect"></div>
      `;
    } else {
      const iconHtml = node.type === "transport" ? TRUCK_SVG : GEAR_SVG;
      el.innerHTML = `
        ${quickbarHtml}
        <div class="flow-node-body pn-process-body">
          <span class="pn-process-icon">${iconHtml}</span>
          <div class="pn-process-content">
            <div class="flow-node-name">${escapeHtml(node.name)}</div>
            ${
              subNodesCount || providerMeta
                ? `<div class="node-sub-badge" title="Double-click step to inspect or edit nested flow">${
                    providerMeta
                      ? `⊞ ${escapeHtml(providerMeta.geography || providerMeta.db_id)} · ${subNodesCount}`
                      : `⊞ ${subNodesCount} nested`
                  }</div>`
                : ""
            }
            ${isFu ? `<div class="pn-fu-pill">FU</div>` : ""}
            ${heatHtml}
          </div>
          <div class="flow-node-sub">
            <span>${escapeHtml(node.stage || DEFAULT_STAGE_BY_TYPE[node.type] || "gate")}</span>
            <span>${inScope ? `In: ${inCount} · Out: ${outCount}` : "Outside scope"}</span>
          </div>
        </div>
        <div class="port port-in" data-port="in" title="Drop connection here"></div>
        <div class="port port-out" data-port="out" title="Drag to connect"></div>
      `;
    }

    el.querySelectorAll(".port").forEach((port) => {
      port.tabIndex = 0;
      port.setAttribute("role", "button");
      port.setAttribute(
        "aria-label",
        port.dataset.port === "out"
          ? `Connect from ${node.name}`
          : `Connect into ${node.name}`
      );
      port.addEventListener("keydown", (keyEvent) => {
        if (keyEvent.key !== "Enter" && keyEvent.key !== " ") return;
        keyEvent.preventDefault();
        keyEvent.stopPropagation();
        if (port.dataset.port === "out") {
          store.setConnectMode(true, node.id);
        } else if (store.connectMode && store.connectFromNodeId && store.connectFromNodeId !== node.id) {
          onCompleteConnect(store.connectFromNodeId, node.id);
        }
      });
    });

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

  initialRenderDone = true;
  lastHeatSignature = currentHeatSig;
}
