import { getEdgeHeatThickness } from "../results/heatmap.js?v=20261206";
import { store } from "../state.js?v=20261206";
import { escapeHtml, formatNumber } from "../utils.js?v=20261206";
import { NODE_HEIGHT, NODE_WIDTH } from "./nodes.js?v=20261208";

const SVG_NS = "http://www.w3.org/2000/svg";

function cubicPoint(p0, c1, c2, p3, t) {
  const mt = 1 - t;
  const mt2 = mt * mt;
  const t2 = t * t;
  return {
    x: mt2 * mt * p0.x + 3 * mt2 * t * c1.x + 3 * mt * t2 * c2.x + t2 * t * p3.x,
    y: mt2 * mt * p0.y + 3 * mt2 * t * c1.y + 3 * mt * t2 * c2.y + t2 * t * p3.y,
  };
}

function edgeEndpoints(srcNode, dstNode, offsetIndex = 0, totalParallel = 1) {
  const srcCenterX = srcNode.x + NODE_WIDTH / 2;
  const srcCenterY = srcNode.y + NODE_HEIGHT / 2;
  const dstCenterX = dstNode.x + NODE_WIDTH / 2;
  const dstCenterY = dstNode.y + NODE_HEIGHT / 2;

  const spread = (offsetIndex - (totalParallel - 1) / 2) * 24;

  let p0;
  let c1;
  let c2;
  let p3;

  if (Math.abs(dstCenterY - srcCenterY) > Math.abs(dstCenterX - srcCenterX) * 1.15) {
    const downward = dstCenterY >= srcCenterY;
    p0 = { x: srcCenterX + spread, y: downward ? srcNode.y + NODE_HEIGHT : srcNode.y };
    p3 = { x: dstCenterX + spread, y: downward ? dstNode.y : dstNode.y + NODE_HEIGHT };
    const dy = Math.max(45, Math.abs(p3.y - p0.y) * 0.48) * (downward ? 1 : -1);
    c1 = { x: p0.x, y: p0.y + dy };
    c2 = { x: p3.x, y: p3.y - dy };
  } else {
    const forward = dstCenterX >= srcCenterX;
    p0 = { x: forward ? srcNode.x + NODE_WIDTH : srcNode.x, y: srcCenterY + spread };
    p3 = { x: forward ? dstNode.x : dstNode.x + NODE_WIDTH, y: dstCenterY + spread };
    const dx = Math.max(60, Math.abs(p3.x - p0.x) * 0.46) * (forward ? 1 : -1);
    c1 = { x: p0.x + dx, y: p0.y };
    c2 = { x: p3.x - dx, y: p3.y };
  }

  const path = `M ${p0.x} ${p0.y} C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${p3.x} ${p3.y}`;
  const mid = cubicPoint(p0, c1, c2, p3, 0.5);
  return { path, p0, c1, c2, p3, midX: mid.x, midY: mid.y };
}

function findClearPillCoords(geom, nonBoundaryNodes, placedPills, idxHint) {
  const tCandidates = [0.5, 0.37, 0.63, 0.27, 0.73];
  const shift = ((idxHint % 3) - 1) * 0.08;
  const orderedTs = tCandidates.map((t) => Math.min(0.82, Math.max(0.18, t + shift)));

  for (const t of orderedTs) {
    const pt = cubicPoint(geom.p0, geom.c1, geom.c2, geom.p3, t);
    for (const dyOff of [0, -24, 24, -46, 46]) {
      const cx = pt.x;
      const cy = pt.y + dyOff;
      const hitsNode = nonBoundaryNodes.some(
        (n) => cx >= n.x - 36 && cx <= n.x + NODE_WIDTH + 36 && cy >= n.y - 14 && cy <= n.y + NODE_HEIGHT + 14
      );
      if (hitsNode) continue;
      const hitsPill = placedPills.some((p) => Math.abs(p.x - cx) < 104 && Math.abs(p.y - cy) < 24);
      if (!hitsPill) {
        const res = { x: cx, y: cy };
        placedPills.push(res);
        return res;
      }
    }
  }
  const fallback = { x: geom.midX, y: geom.midY };
  placedPills.push(fallback);
  return fallback;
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
  const nonBoundaryNodes = store.diagram.nodes.filter((n) => n.type !== "boundary");
  const placedPills = [];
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
    const geom = edgeEndpoints(src, dst, offsetIndex, group.length);
    const { path } = geom;

    if (item.type === "group") {
      const pos = findClearPillCoords(geom, nonBoundaryNodes, placedPills, renderIdx);
      const isSelected = store.selection.type === "edge_group" && store.selection.id === item.key;
      const firstKind = item.entries[0]?.edge?.kind || "material";
      const allEmission = item.entries.every(({ edge }) => edge.kind === "emission");
      const groupKind = allEmission ? "emission" : firstKind;

      const pathEl = document.createElementNS(SVG_NS, "path");
      pathEl.dataset.edgeGroup = item.key;
      pathEl.setAttribute("d", path);
      pathEl.setAttribute("marker-end", `url(#arrow-${groupKind})`);
      pathEl.setAttribute("class", `edge-path kind-${groupKind}${isSelected ? " is-selected" : ""}`);
      pathEl.addEventListener("click", (event) => {
        event.stopPropagation();
        store.select("edge_group", item.key);
      });
      svg.appendChild(pathEl);

      const pill = document.createElement("div");
      pill.dataset.edgeGroup = item.key;
      pill.className = `edge-pill kind-${groupKind} is-group${isSelected ? " is-selected" : ""}`;
      pill.tabIndex = 0;
      pill.setAttribute("role", "button");
      pill.style.left = `${pos.x}px`;
      pill.style.top = `${pos.y}px`;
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
    pathEl.dataset.edgeIndex = String(idx);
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

    const pos = findClearPillCoords(geom, nonBoundaryNodes, placedPills, renderIdx);
    const pill = document.createElement("div");
    pill.dataset.edgeIndex = String(idx);
    const minimalClass = store.labelMode === "clean" && !isSelected ? " is-minimal" : "";
    pill.className = `edge-pill kind-${escapeHtml(edge.kind)}${minimalClass}${isSelected ? " is-selected" : ""}`;
    pill.tabIndex = 0;
    pill.setAttribute("role", "button");
    pill.setAttribute("aria-label", `${edge.flow}: ${edge.amount} ${edge.unit}`);
    pill.style.left = `${pos.x}px`;
    pill.style.top = `${pos.y}px`;
    pill.title = heat
      ? `${edge.flow}: scaled ${formatNumber(heat.scaledAmount)} ${edge.unit} (base: ${formatNumber(edge.amount)} ${edge.unit}; double-click to edit)`
      : `${edge.flow}: ${formatNumber(edge.amount)} ${edge.unit} (click to inspect, double-click to edit)`;
    const dispAmount = `${edge.avoided ? "↩ -" : ""}${formatNumber(heat ? heat.scaledAmount : edge.amount)} ${escapeHtml(edge.unit)}`;
    pill.innerHTML =
      store.labelMode === "clean" && !isSelected
        ? `<span class="mono">${dispAmount}</span>`
        : `<span>${escapeHtml(edge.flow)}</span><span class="mono" style="color: var(--text-secondary);">${dispAmount}</span>`;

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
      pill.innerHTML = `<input class="edge-inline-input" type="number" step="any" min="0" value="${Number(edge.amount) || 0}" /> <span>${escapeHtml(edge.unit)}</span>`;
      const input = pill.querySelector("input");
      input.focus();
      input.select();

      let settled = false;
      const commit = () => {
        if (settled) return;
        settled = true;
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
        if (keyEvent.key === "Enter") {
          keyEvent.preventDefault();
          commit();
        } else if (keyEvent.key === "Escape") {
          keyEvent.preventDefault();
          keyEvent.stopPropagation();
          settled = true;
          renderEdges();
        }
      });
      input.addEventListener("blur", commit);
    });

    labelsLayer.appendChild(pill);
  });
}
