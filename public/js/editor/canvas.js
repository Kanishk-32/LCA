import { store } from "../state.js?v=20261206";
import { renderEdges } from "./edges.js?v=20261221";
import { NODE_HEIGHT, NODE_WIDTH, renderNodes } from "./nodes.js?v=20261221";

const SVG_NS = "http://www.w3.org/2000/svg";

export class FlowCanvas {
  constructor() {
    this.viewport = document.getElementById("canvas-viewport");
    this.world = document.getElementById("canvas-world");
    this.svg = document.getElementById("canvas-edges-svg");
    this.zoomLabel = document.getElementById("zoom-label");
    this.hintEl = document.getElementById("canvas-hint");

    this.scale = 1;
    this.panX = 24;
    this.panY = 24;
    this.previewPath = null;
    this._onEnterSubDiagram = null;

    this.bindViewportEvents();
    this.applyTransform();
  }

  applyTransform() {
    if (!this.world) return;
    this.world.style.transform = `translate(${this.panX}px, ${this.panY}px) scale(${this.scale})`;
    if (this.zoomLabel) {
      this.zoomLabel.textContent = `${Math.round(this.scale * 100)}%`;
    }
    this.syncHud();
  }

  panToWorld(wx, wy) {
    if (!this.viewport) return;
    const rect = this.viewport.getBoundingClientRect();
    this.panX = rect.width / 2 - wx * this.scale;
    this.panY = rect.height / 2 - wy * this.scale;
    this.applyTransform();
  }

  syncHud() {
    if (!this.viewport) return;
    const rect = this.viewport.getBoundingClientRect();
    window.__ECOLENS_CANVAS_BRIDGE__ = {
      panToWorld: (wx, wy) => this.panToWorld(wx, wy),
      fit: () => this.fitToDiagram(),
      zoomIn: () => this.setZoom(this.scale * 1.15),
      zoomOut: () => this.setZoom(this.scale * 0.85),
    };
    const payload = {
      nodes: store.diagram?.nodes || [],
      edges: store.diagram?.edges || [],
      selection: store.selection,
      viewMode: store.viewMode,
      scale: this.scale,
      panX: this.panX,
      panY: this.panY,
      viewportWidth: rect.width || 900,
      viewportHeight: rect.height || 600,
      nodeWidth: NODE_WIDTH,
      nodeHeight: NODE_HEIGHT,
    };
    if (window.__ECOLENS_CANVAS_HUD_CTRL__) {
      window.__ECOLENS_CANVAS_HUD_CTRL__.sync(payload);
    } else {
      window.__ECOLENS_PENDING_CANVAS_HUD__ = payload;
    }
  }

  screenToWorld(clientX, clientY) {
    const rect = this.viewport.getBoundingClientRect();
    return {
      x: (clientX - rect.left - this.panX) / this.scale,
      y: (clientY - rect.top - this.panY) / this.scale,
    };
  }

  setZoom(nextScale, anchorX = null, anchorY = null) {
    const clamped = Math.min(2.0, Math.max(0.35, nextScale));
    if (anchorX !== null && anchorY !== null) {
      const rect = this.viewport.getBoundingClientRect();
      const vx = anchorX - rect.left;
      const vy = anchorY - rect.top;
      this.panX = vx - ((vx - this.panX) / this.scale) * clamped;
      this.panY = vy - ((vy - this.panY) / this.scale) * clamped;
    }
    this.scale = clamped;
    this.applyTransform();
  }

  fitToDiagram() {
    if (!this.viewport) return;
    if (!store.diagram?.nodes?.length) {
      this.scale = 1;
      this.panX = 0;
      this.panY = 0;
      this.applyTransform();
      return;
    }
    const minX = Math.min(...store.diagram.nodes.map((n) => n.x));
    const minY = Math.min(...store.diagram.nodes.map((n) => n.y));
    const maxX = Math.max(
      ...store.diagram.nodes.map((n) => n.x + (n.type === "boundary" ? (n.width || 420) : NODE_WIDTH))
    );
    const maxY = Math.max(
      ...store.diagram.nodes.map((n) => n.y + (n.type === "boundary" ? (n.height || 260) : NODE_HEIGHT))
    );

    const rect = this.viewport.getBoundingClientRect();
    const padX = 48;
    const padY = 44;
    const scaleX = (rect.width - padX * 2) / Math.max(200, maxX - minX);
    const scaleY = (rect.height - padY * 2) / Math.max(200, maxY - minY);
    this.scale = Math.min(1.12, Math.max(0.45, Math.min(scaleX, scaleY)));
    this.panX = (rect.width - (maxX - minX) * this.scale) / 2 - minX * this.scale;
    this.panY = (rect.height - (maxY - minY) * this.scale) / 2 - minY * this.scale;
    this.applyTransform();
  }

  focusNode(nodeId) {
    const node = store.diagram?.nodes?.find((n) => n.id === nodeId);
    if (!node || !this.viewport) return;
    const rect = this.viewport.getBoundingClientRect();
    this.panX = rect.width / 2 - (node.x + NODE_WIDTH / 2) * this.scale;
    this.panY = rect.height / 2 - (node.y + NODE_HEIGHT / 2) * this.scale;
    this.applyTransform();
    store.select("node", nodeId);
  }

  defaultEdgeForPair(fromId, toId) {
    const nodesById = new Map(store.diagram.nodes.map((n) => [n.id, n]));
    const src = nodesById.get(fromId);
    const dst = nodesById.get(toId);
    const flows = store.library.flows || [];
    const units = store.library.units || [];
    const fallbackUnit = units[0]?.symbol || "kg";
    const byId = new Map(flows.map((f) => [f.id, f]));

    if (dst?.type === "waste") {
      const wasteFlow = byId.get("solid_waste") || flows.find((f) => f.id.includes("waste"));
      return {
        from: fromId,
        to: toId,
        flow: wasteFlow?.id || "solid_waste",
        kind: "material",
        amount: 0,
        unit: wasteFlow?.default_unit || fallbackUnit,
        source: "user entry",
      };
    }

    if (dst?.type === "environment") {
      const emissionFlow = byId.get("co2_fossil") || flows.find((f) => f.kind === "emission");
      return {
        from: fromId,
        to: toId,
        flow: emissionFlow?.id || "co2_fossil",
        kind: "emission",
        amount: 0,
        unit: emissionFlow?.default_unit || fallbackUnit,
        source: "user entry",
      };
    }

    const srcHint = `${src?.id || ""} ${src?.name || ""}`;
    if (src?.type === "transport") {
      const freight = byId.get("freight_transport");
      return {
        from: fromId,
        to: toId,
        flow: freight?.id || "freight_transport",
        kind: freight?.kind || "material",
        amount: 0,
        unit: freight?.default_unit || "tkm",
        source: "user entry",
      };
    }

    if (/electric|grid|power|solar|wind|renewable/i.test(srcHint)) {
      const isRenew = /solar|wind|renewable/i.test(srcHint);
      const energyFlow =
        (isRenew ? byId.get("renewable_electricity") : byId.get("electricity_grid")) ||
        flows.find((f) => f.kind === "energy");
      return {
        from: fromId,
        to: toId,
        flow: energyFlow?.id || "electricity_grid",
        kind: "energy",
        amount: 0,
        unit: energyFlow?.default_unit === "MWh" ? "kWh" : energyFlow?.default_unit || "kWh",
        source: "user entry",
      };
    }

    if (/heat|steam|thermal|boiler/i.test(srcHint)) {
      const heatFlow = byId.get("thermal_energy") || byId.get("process_heat");
      return {
        from: fromId,
        to: toId,
        flow: heatFlow?.id || "thermal_energy",
        kind: "energy",
        amount: 0,
        unit: heatFlow?.default_unit || "MJ",
        source: "user entry",
      };
    }

    if (dst?.type === "product") {
      const prodFlow = byId.get("finished_product");
      return {
        from: fromId,
        to: toId,
        flow: prodFlow?.id || "finished_product",
        kind: "material",
        amount: 0,
        unit: store.diagram.project.functional_unit?.unit || prodFlow?.default_unit || fallbackUnit,
        source: "user entry",
      };
    }

    const preferredId = src?.type === "source" ? "raw_material" : "intermediate_material";
    const matchedFlow = byId.get(preferredId) || flows.find((f) => f.kind === "material") || flows[0];

    return {
      from: fromId,
      to: toId,
      flow: matchedFlow?.id || preferredId,
      kind: matchedFlow?.kind || "material",
      amount: 0,
      unit: matchedFlow?.default_unit || fallbackUnit,
      source: "user entry",
    };
  }

  completeConnect(fromId, toId) {
    if (!fromId || !toId || fromId === toId) {
      store.setConnectMode(false, null);
      return;
    }
    const edge = this.defaultEdgeForPair(fromId, toId);
    store.setConnectMode(false, null);
    store.addEdge(edge);
  }

  startPortDrag(fromNodeId) {
    const srcNode = store.diagram.nodes.find((n) => n.id === fromNodeId);
    if (!srcNode) return;

    this.clearPreview();
    this.previewPath = document.createElementNS(SVG_NS, "path");
    this.previewPath.setAttribute("class", "edge-preview");
    this.previewPath.setAttribute("marker-end", "url(#arrow-preview)");
    this.svg.appendChild(this.previewPath);

    const startX = srcNode.x + NODE_WIDTH;
    const startY = srcNode.y + NODE_HEIGHT / 2;

    const onMouseMove = (moveEvent) => {
      const pt = this.screenToWorld(moveEvent.clientX, moveEvent.clientY);
      const dx = Math.max(40, Math.abs(pt.x - startX) * 0.45);
      this.previewPath.setAttribute(
        "d",
        `M ${startX} ${startY} C ${startX + dx} ${startY}, ${pt.x - dx} ${pt.y}, ${pt.x} ${pt.y}`
      );
    };

    const onMouseUp = (upEvent) => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
      this.clearPreview();

      const targetEl = document
        .elementFromPoint(upEvent.clientX, upEvent.clientY)
        ?.closest('.flow-node:not([data-type="boundary"])');
      const targetId = targetEl?.dataset?.nodeId;
      if (targetId && targetId !== fromNodeId) {
        this.completeConnect(fromNodeId, targetId);
      }
    };

    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
  }

  clearPreview() {
    if (this.previewPath) {
      this.previewPath.remove();
      this.previewPath = null;
    }
  }

  updateHint() {
    if (!this.hintEl || !this.viewport) return;
    this.viewport.classList.toggle("is-connecting", store.connectMode);
    if (!store.connectMode) {
      this.hintEl.classList.add("hidden");
      return;
    }
    this.hintEl.classList.remove("hidden");
    this.hintEl.textContent = store.connectFromNodeId
      ? "Click a target box to connect the flow (Esc to cancel)"
      : "Click a source box, then a target box to connect (Esc to cancel)";
  }

  syncSelection() {
    const sel = store.selection || { type: null, id: null };
    document
      .querySelectorAll("#canvas-nodes-layer .flow-node, #canvas-boundaries-layer .flow-node")
      .forEach((el) => {
        el.classList.toggle("is-selected", sel.type === "node" && sel.id === el.dataset.nodeId);
      });

    if (store.labelMode === "minimal") {
      renderEdges();
      return;
    }

    document.querySelectorAll("#canvas-edges-svg .edge-path").forEach((el) => {
      const matchSingle = sel.type === "edge" && el.dataset.edgeIndex === String(sel.id);
      const matchGroup = sel.type === "edge_group" && el.dataset.edgeGroup === sel.id;
      el.classList.toggle("is-selected", Boolean(matchSingle || matchGroup));
    });
    document.querySelectorAll("#canvas-edge-labels-layer .edge-pill").forEach((el) => {
      if (el.querySelector(".edge-inline-input")) return;
      const matchSingle = sel.type === "edge" && el.dataset.edgeIndex === String(sel.id);
      const matchGroup = sel.type === "edge_group" && el.dataset.edgeGroup === sel.id;
      el.classList.toggle("is-selected", Boolean(matchSingle || matchGroup));
    });
    this.syncHud();
  }

  syncValidation() {
    const issues = store.validation?.issues || [];
    const severityByNode = new Map();
    for (const issue of issues) {
      if (!issue.node_id) continue;
      const prev = severityByNode.get(issue.node_id);
      if (issue.severity === "error" || (issue.severity === "warning" && prev !== "error")) {
        severityByNode.set(issue.node_id, issue.severity);
      }
    }
    document
      .querySelectorAll("#canvas-nodes-layer .flow-node, #canvas-boundaries-layer .flow-node")
      .forEach((el) => {
        const sev = severityByNode.get(el.dataset.nodeId);
        el.classList.toggle("is-error", sev === "error");
        el.classList.toggle("is-warning", sev === "warning");
      });
  }

  render(onEnterSubDiagram = null) {
    if (typeof onEnterSubDiagram === "function") {
      this._onEnterSubDiagram = onEnterSubDiagram;
    }
    this.updateHint();
    renderNodes({
      getScale: () => this.scale,
      onMoveLive: () => renderEdges(),
      onStartPortDrag: (nodeId) => this.startPortDrag(nodeId),
      onCompleteConnect: (fromId, toId) => this.completeConnect(fromId, toId),
      onEnterSubDiagram: this._onEnterSubDiagram,
    });
    renderEdges();
    this.syncHud();
  }

  bindViewportEvents() {
    if (!this.viewport) return;

    this.viewport.addEventListener("mousedown", (event) => {
      if (event.button !== 0) return;
      if (event.target.closest(".flow-node") || event.target.closest(".edge-pill")) return;
      store.clearSelection();

      const startX = event.clientX;
      const startY = event.clientY;
      const origPanX = this.panX;
      const origPanY = this.panY;
      this.viewport.classList.add("is-panning");

      const onMove = (moveEvent) => {
        this.panX = origPanX + (moveEvent.clientX - startX);
        this.panY = origPanY + (moveEvent.clientY - startY);
        this.applyTransform();
      };

      const onUp = () => {
        this.viewport.classList.remove("is-panning");
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });

    this.viewport.addEventListener(
      "wheel",
      (event) => {
        event.preventDefault();
        const factor = event.deltaY < 0 ? 1.08 : 0.92;
        this.setZoom(this.scale * factor, event.clientX, event.clientY);
      },
      { passive: false }
    );

    this.viewport.addEventListener("dragover", (event) => {
      event.preventDefault();
    });

    this.viewport.addEventListener("drop", (event) => {
      event.preventDefault();
      const raw = event.dataTransfer.getData("application/json");
      if (!raw) return;
      try {
        const item = JSON.parse(raw);
        const pt = this.screenToWorld(event.clientX, event.clientY);
        store.addNode({
          type: item.node_type,
          name: item.name,
          x: Math.max(0, pt.x - NODE_WIDTH / 2),
          y: Math.max(0, pt.y - NODE_HEIGHT / 2),
          ...(item.node_type === "boundary" ? { width: 420, height: 260 } : {}),
          stage: item.default_stage || null,
          data_quality: "generic",
        });
      } catch {
        // Ignore invalid drop payload
      }
    });

    document.getElementById("btn-zoom-in")?.addEventListener("click", () => this.setZoom(this.scale * 1.15));
    document.getElementById("btn-zoom-out")?.addEventListener("click", () => this.setZoom(this.scale * 0.85));
    document.getElementById("btn-zoom-fit")?.addEventListener("click", () => this.fitToDiagram());
  }
}
