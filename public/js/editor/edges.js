import { getEdgeHeatThickness } from "../results/heatmap.js";
import { store } from "../state.js";
import { escapeHtml, formatNumber } from "../utils.js";
import { NODE_HEIGHT, NODE_WIDTH } from "./nodes.js";

const SVG_NS = "http://www.w3.org/2000/svg";

function edgeEndpoints(srcNode, dstNode, offsetIndex = 0, totalParallel = 1) {
  const srcCenterX = srcNode.x + NODE_WIDTH / 2;
  const srcCenterY = srcNode.y + NODE_HEIGHT / 2;
  const dstCenterX = dstNode.x + NODE_WIDTH / 2;
  const dstCenterY = dstNode.y + NODE_HEIGHT / 2;

  const spread = (offsetIndex - (totalParallel - 1) / 2) * 26;

  let x1;
  let y1;
  let x2;
  let y2;
  let path;

  if (Math.abs(dstCenterY - srcCenterY) > Math.abs(dstCenterX - srcCenterX) * 1.15 && dstCenterY > srcCenterY) {
    x1 = srcCenterX + spread;
    y1 = srcNode.y + NODE_HEIGHT;
    x2 = dstCenterX + spread;
    y2 = dstNode.y;
    const dy = Math.max(40, Math.abs(y2 - y1) * 0.48);
    path = `M ${x1} ${y1} C ${x1} ${y1 + dy}, ${x2} ${y2 - dy}, ${x2} ${y2}`;
  } else {
    const forward = dstCenterX >= srcCenterX;
    x1 = forward ? srcNode.x + NODE_WIDTH : srcNode.x;
    y1 = srcCenterY + spread;
    x2 = forward ? dstNode.x : dstNode.x + NODE_WIDTH;
    y2 = dstCenterY + spread;
    const dx = Math.max(55, Math.abs(x2 - x1) * 0.48) * (forward ? 1 : -1);
    path = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
  }

  return {
    path,
    midX: (x1 + x2) / 2,
    midY: (y1 + y2) / 2 + spread * 0.35,
  };
}

function buildRenderItems(edges, nodesById, labelMode, showEmissions) {
  const visibleEdges = edges
    .map((edge, idx) => ({ edge, idx }))
    .filter(({ edge }) => {
      if (showEmissions) return true;
      const dst = nodesById.get(edge.to);
      return !(edge.kind === "emission" || dst?.type === "environment" || dst?.type === "waste");
    });

  if (labelMode === "full") {
    return visibleEdges.map(({ edge, idx }) => ({ type: "single", edge, idx }));
  }

  // Group parallel edges sharing the exact same (from, to) pair to prevent overlapping ribbons/pills.
  const pairGroups = new Map();
  for (const entry of visibleEdges) {
    const key = `${entry.edge.from}->${entry.edge.to}`;
    if (!pairGroups.has(key)) pairGroups.set(key, []);
    pairGroups.get(key).push(entry);
  }

  const items = [];
  for (const [key, group] of pairGroups.entries()) {
    if (group.length <= 1) {
      items.push({ type: "single", edge: group[0].edge, idx: group[0].idx });
    } else {
      items.push({
        type: "group",
        key,
        from: group[0].edge.from,
        to: group[0].edge.to,
        entries: group,
      });
    }
  }
  return items;
}

export function renderEdges() {
  const svg = document.getElementById("canvas-edges-svg");
  const labelsLayer = document.getElementById("canvas-edge-labels-layer");
  if (!svg || !labelsLayer || !store.diagram) return;

  svg.querySelectorAll(".edge-path").forEach((el) => el.remove());
  labelsLayer.innerHTML = "";

  const nodesById = new Map(store.diagram.nodes.map((n) => [n.id, n]));
  const items = buildRenderItems(
    store.diagram.edges,
    nodesById,
    store.labelMode,
    store.showEmissions
  );

  const pairGroups = new Map();
  items.forEach((item, renderIdx) => {
    const from = item.type === "single" ? item.edge.from : item.from;
    const to = item.type === "single" ? item.edge.to : item.to;
    const key = [from, to].sort().join("::");
    if (!pairGroups.has(key)) pairGroups.set(key, []);
    pairGroups.get(key).push(renderIdx);
  });

  items.forEach((item, renderIdx) => {
    const from = item.type === "single" ? item.edge.from : item.from;
    const to = item.type === "single" ? item.edge.to : item.to;
    const src = nodesById.get(from);
    const dst = nodesById.get(to);
    if (!src || !dst) return;

    const key = [from, to].sort().join("::");
    const group = pairGroups.get(key);
    const offsetIndex = group.indexOf(renderIdx);
    const { path, midX, midY } = edgeEndpoints(src, dst, offsetIndex, group.length);

    if (item.type === "group") {
      const isSelected = store.selection.type === "edge_group" && store.selection.id === item.key;
      const firstKind = item.entries[0]?.edge?.kind || "material";
      const allEmission = item.entries.every(({ edge }) => edge.kind === "emission");
      const groupKind = allEmission ? "emission" : firstKind;

      const pathEl = document.createElementNS(SVG_NS, "path");
      pathEl.setAttribute("d", path);
      pathEl.setAttribute("marker-end", `url(#arrow-${groupKind})`);
      pathEl.setAttribute("class", `edge-path kind-${groupKind}${isSelected ? " is-selected" : ""}`);
      pathEl.addEventListener("click", (event) => {
        event.stopPropagation();
        store.select("edge_group", item.key);
      });
      svg.appendChild(pathEl);

      const pill = document.createElement("div");
      pill.className = `edge-pill kind-${groupKind} is-group${isSelected ? " is-selected" : ""}`;
      pill.tabIndex = 0;
      pill.setAttribute("role", "button");
      pill.style.left = `${midX}px`;
      pill.style.top = `${midY}px`;
      pill.textContent = `${item.entries.length} ${allEmission ? "emissions" : "flows"}`;
      pill.title = "Click to view and edit all flows on this link";
      pill.addEventListener("click", (event) => {
        event.stopPropagation();
        store.select("edge_group", item.key);
      });
      pill.addEventListener("keydown", (keyEvent) => {
        if (keyEvent.key === "Enter" || keyEvent.key === " ") {
          keyEvent.preventDefault();
          store.select("edge_group", item.key);
        }
      });
      labelsLayer.appendChild(pill);
      return;
    }

    const { edge, idx } = item;
    const isSelected = store.selection.type === "edge" && store.selection.id === idx;
    const heat =
      store.heatmapEnabled && store.calculation
        ? getEdgeHeatThickness(edge, store.calculation)
        : null;

    const pathEl = document.createElementNS(SVG_NS, "path");
    pathEl.setAttribute("d", path);
    pathEl.setAttribute("marker-end", `url(#arrow-${edge.kind})`);
    if (heat) {
      pathEl.style.strokeWidth = `${heat.strokeWidth}px`;
    }
    pathEl.setAttribute(
      "class",
      `edge-path kind-${edge.kind}${isSelected ? " is-selected" : ""}`
    );
    pathEl.addEventListener("click", (event) => {
      event.stopPropagation();
      store.select("edge", idx);
    });
    svg.appendChild(pathEl);

    if (store.labelMode === "minimal" && !isSelected) return;

    const pill = document.createElement("div");
    const minimalClass = store.labelMode === "clean" && !isSelected ? " is-minimal" : "";
    pill.className = `edge-pill kind-${escapeHtml(edge.kind)}${minimalClass}${isSelected ? " is-selected" : ""}`;
    pill.tabIndex = 0;
    pill.setAttribute("role", "button");
    pill.setAttribute("aria-label", `${edge.flow}: ${edge.amount} ${edge.unit}`);
    pill.style.left = `${midX}px`;
    pill.style.top = `${midY}px`;
    pill.title = `${edge.flow}: ${formatNumber(edge.amount)} ${edge.unit} (click to inspect, double-click to edit)`;
    pill.innerHTML =
      store.labelMode === "clean" && !isSelected
        ? `<span class="mono">${formatNumber(heat ? heat.scaledAmount : edge.amount)} ${escapeHtml(edge.unit)}</span>`
        : `<span>${escapeHtml(edge.flow)}</span><span class="mono" style="color: var(--text-secondary);">${formatNumber(heat ? heat.scaledAmount : edge.amount)} ${escapeHtml(edge.unit)}</span>`;

    pill.addEventListener("keydown", (keyEvent) => {
      if (keyEvent.key === "Enter" || keyEvent.key === " ") {
        keyEvent.preventDefault();
        store.select("edge", idx);
      }
    });
    pill.addEventListener("click", (event) => {
      event.stopPropagation();
      store.select("edge", idx);
    });

    pill.addEventListener("dblclick", (event) => {
      event.stopPropagation();
      pill.innerHTML = `<input class="edge-inline-input" type="number" step="any" min="0" value="${edge.amount}" /> <span>${escapeHtml(edge.unit)}</span>`;
      const input = pill.querySelector("input");
      input.focus();
      input.select();

      const commit = () => {
        const parsed = Number(input.value);
        if (Number.isFinite(parsed) && parsed >= 0) {
          store.mutate((draft) => {
            if (draft.edges[idx]) draft.edges[idx].amount = parsed;
          });
        } else {
          renderEdges();
        }
      };

      input.addEventListener("keydown", (keyEvent) => {
        if (keyEvent.key === "Enter") commit();
        if (keyEvent.key === "Escape") renderEdges();
      });
      input.addEventListener("blur", commit);
    });

    labelsLayer.appendChild(pill);
  });
}
