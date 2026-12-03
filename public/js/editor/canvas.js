import { store } from "../state.js";
import { renderEdges } from "./edges.js";
import { NODE_HEIGHT, NODE_WIDTH, renderNodes } from "./nodes.js";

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

    this.bindViewportEvents();
    this.applyTransform();
  }

  applyTransform() {
    if (!this.world) return;
    this.world.style.transform = `translate(${this.panX}px, ${this.panY}px) scale(${this.scale})`;
    if (this.zoomLabel) {
      this.zoomLabel.textContent = `${Math.round(this.scale * 100)}%`;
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
    if (!store.diagram?.nodes?.length || !this.viewport) return;
    const minX = Math.min(...store.diagram.nodes.map((n) => n.x));
    const minY = Math.min(...store.diagram.nodes.map((n) => n.y));
    const maxX = Math.max(
      ...store.diagram.nodes.map((n) => n.x + (n.type === "boundary" ? (n.width || 420) : NODE_WIDTH))
    );
    const maxY = Math.max(
      ...store.diagram.nodes.map((n) => n.y + (n.type === "boundary" ? (n.height || 260) : NODE_HEIGHT))
    );

    const rect = this.viewport.getBoundingClientRect();
    const pad = 70;
    const scaleX = (rect.width - pad * 2) / Math.max(200, maxX - minX);
    const scaleY = (rect.height - pad * 2) / Math.max(200, maxY - minY);
    this.scale = Math.min(1.15, Math.max(0.45, Math.min(scaleX, scaleY)));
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

    const isEmission = dst && (dst.type === "environment" || dst.type === "waste");
    if (isEmission) {
      const emissionFlow = flows.find((f) => f.kind === "emission");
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

    const isEnergySource = src && /electric|grid|heat|energy|power/i.test(`${src.id} ${src.name}`);
    const preferredKind = isEnergySource ? "energy" : "material";
    const matchedFlow = flows.find((f) => f.kind === preferredKind) || flows[0];

    return {
      from: fromId,
      to: toId,
      flow: matchedFlow?.id || "material_flow",
      kind: matchedFlow?.kind || preferredKind,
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

      const targetEl = document.elementFromPoint(upEvent.clientX, upEvent.clientY)?.closest(".flow-node");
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

  render() {
    this.updateHint();
    renderNodes({
      getScale: () => this.scale,
      onMoveLive: () => renderEdges(),
      onStartPortDrag: (nodeId) => this.startPortDrag(nodeId),
      onCompleteConnect: (fromId, toId) => this.completeConnect(fromId, toId),
    });
    renderEdges();
  }

  bindViewportEvents() {
    if (!this.viewport) return;

    this.viewport.addEventListener("mousedown", (event) => {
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
