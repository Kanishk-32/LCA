import { getEdgeHeatThickness } from "../results/heatmap.js?v=20261226";
import { store } from "../state.js?v=20261206";
import { escapeHtml, formatNumber } from "../utils.js?v=20261206";
import { NODE_HEIGHT, NODE_WIDTH } from "./nodes.js?v=20261226";

const SVG_NS = "http://www.w3.org/2000/svg";

const seenEdgeKeys = new Set();
let initialEdgeRenderDone = false;
let lastCometSignature = "";

function prefersReducedMotion() {
  return Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
}

function animateEdgeDrawIn(pathEl) {
  if (typeof pathEl.getTotalLength !== "function" || typeof pathEl.animate !== "function") return;
  let len = 0;
  try {
    len = pathEl.getTotalLength();
  } catch {
    return;
  }
  if (!Number.isFinite(len) || len <= 0) return;
  pathEl.classList.add("is-entering");
  pathEl.animate(
    [
      { strokeDasharray: `${len} ${len}`, strokeDashoffset: `${len}` },
      { strokeDasharray: `${len} ${len}`, strokeDashoffset: "0" },
    ],
    { duration: 360, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "none" }
  );
}

function spawnComet(svg, d, kind) {
  const comet = document.createElementNS(SVG_NS, "path");
  comet.setAttribute("d", d);
  comet.setAttribute("pathLength", "100");
  comet.setAttribute("class", `edge-comet kind-${kind}`);
  comet.setAttribute("aria-hidden", "true");
  comet.addEventListener("animationend", () => comet.remove(), { once: true });
  svg.appendChild(comet);
}

function anchorPoint(node, side, spread = 0) {
  const cx = node.x + NODE_WIDTH / 2;
  const cy = node.y + NODE_HEIGHT / 2;
  if (node.type === "source" && side === "right") {
    return { x: node.x + NODE_WIDTH - 4, y: cy + spread * 0.2 };
  }
  if (node.type === "product" && side === "left") {
    return { x: node.x + 4, y: cy + spread * 0.2 };
  }
  if (node.type === "waste" && side === "left") {
    return { x: node.x + 6, y: cy + spread * 0.2 };
  }
  if (node.type === "waste" && side === "top") {
    return { x: node.x + 18 + spread * 0.25, y: node.y + 18 };
  }
  if (node.type === "environment" && side === "bottom") {
    return { x: cx + spread * 0.35, y: node.y + NODE_HEIGHT - 8 };
  }
  if (side === "right") return { x: node.x + NODE_WIDTH, y: cy + spread };
  if (side === "left") return { x: node.x, y: cy + spread };
  if (side === "bottom") return { x: cx + spread, y: node.y + NODE_HEIGHT };
  return { x: cx + spread, y: node.y };
}

function buildRoundedOrthogonalPath(points, radius = 12) {
  if (points.length < 2) return "";
  const cleaned = [points[0]];
  for (let i = 1; i < points.length; i += 1) {
    const prev = cleaned[cleaned.length - 1];
    if (Math.hypot(points[i].x - prev.x, points[i].y - prev.y) > 0.5) {
      cleaned.push(points[i]);
    }
  }
  if (cleaned.length < 2) return "";
  if (cleaned.length === 2) {
    return `M ${cleaned[0].x} ${cleaned[0].y} L ${cleaned[1].x} ${cleaned[1].y}`;
  }

  let d = `M ${cleaned[0].x} ${cleaned[0].y}`;
  for (let i = 1; i < cleaned.length - 1; i += 1) {
    const prev = cleaned[i - 1];
    const curr = cleaned[i];
    const next = cleaned[i + 1];

    const v1x = curr.x - prev.x;
    const v1y = curr.y - prev.y;
    const len1 = Math.hypot(v1x, v1y);
    const v2x = next.x - curr.x;
    const v2y = next.y - curr.y;
    const len2 = Math.hypot(v2x, v2y);

    if (len1 < 1 || len2 < 1) {
      d += ` L ${curr.x} ${curr.y}`;
      continue;
    }

    const r = Math.min(radius, len1 / 2, len2 / 2);
    const startX = curr.x - (v1x / len1) * r;
    const startY = curr.y - (v1y / len1) * r;
    const endX = curr.x + (v2x / len2) * r;
    const endY = curr.y + (v2y / len2) * r;

    d += ` L ${startX} ${startY} Q ${curr.x} ${curr.y} ${endX} ${endY}`;
  }
  const last = cleaned[cleaned.length - 1];
  d += ` L ${last.x} ${last.y}`;
  return d;
}

function edgeGeometry(srcNode, dstNode, offsetIndex = 0, totalParallel = 1, laneHint = 0) {
  const srcCx = srcNode.x + NODE_WIDTH / 2;
  const srcCy = srcNode.y + NODE_HEIGHT / 2;
  const dstCx = dstNode.x + NODE_WIDTH / 2;
  const dstCy = dstNode.y + NODE_HEIGHT / 2;

  const spread = (offsetIndex - (totalParallel - 1) / 2) * 18;
  const dx = dstCx - srcCx;
  const dy = dstCy - srcCy;

  let points;
  let mid;

  if (dstNode.type === "environment" && dy < -24) {
    const p0 = anchorPoint(srcNode, "top", spread);
    const p3 = anchorPoint(dstNode, "bottom", spread);
    const midY = p0.y + (p3.y - p0.y) * 0.5;
    points = Math.abs(p0.x - p3.x) < 10
      ? [p0, p3]
      : [p0, { x: p0.x, y: midY }, { x: p3.x, y: midY }, p3];
    mid = { x: (p0.x + p3.x) / 2, y: midY };
  } else if (dstNode.type === "waste" && dy > 20 && Math.abs(dx) > 40) {
    const p0 = anchorPoint(srcNode, dx >= 0 ? "bottom" : "bottom", spread * 0.5);
    const p3 = anchorPoint(dstNode, dx >= 0 ? "left" : "right", spread * 0.5);
    points = [p0, { x: p0.x, y: p3.y }, p3];
    mid = { x: (p0.x + p3.x) / 2, y: p3.y };
  } else if (Math.abs(dy) > Math.abs(dx) * 1.15) {
    const downward = dy >= 0;
    const p0 = anchorPoint(srcNode, downward ? "bottom" : "top", spread);
    const p3 = anchorPoint(dstNode, downward ? "top" : "bottom", spread);
    const midY = (p0.y + p3.y) / 2;
    points = Math.abs(p0.x - p3.x) < 8
      ? [p0, p3]
      : [p0, { x: p0.x, y: midY }, { x: p3.x, y: midY }, p3];
    mid = { x: (p0.x + p3.x) / 2, y: midY };
  } else {
    const forward = dx >= 0;
    const p0 = anchorPoint(srcNode, forward ? "right" : "left", spread);
    const p3 = anchorPoint(dstNode, forward ? "left" : "right", spread);
    const laneOffset = ((laneHint % 5) - 2) * 10;
    const midX = (p0.x + p3.x) / 2 + laneOffset;
    if (Math.abs(p0.y - p3.y) < 8) {
      points = [p0, p3];
      mid = { x: (p0.x + p3.x) / 2, y: p0.y };
    } else {
      points = [p0, { x: midX, y: p0.y }, { x: midX, y: p3.y }, p3];
      mid = { x: midX, y: (p0.y + p3.y) / 2 };
    }
  }

  return {
    path: buildRoundedOrthogonalPath(points, 12),
    points,
    midX: mid.x,
    midY: mid.y,
  };
}

function edgeVisualKind(edge, srcNode, dstNode) {
  if (edge.kind === "emission" || dstNode?.type === "environment") return "emission";
  if (dstNode?.type === "product") return "emission";
  if (dstNode?.type === "waste") return "intermediate";
  if (edge.kind === "energy") return "energy";
  if (srcNode?.type === "process" && dstNode?.type === "process") return "intermediate";
  return edge.kind || "material";
}

function samplePolyline(points, t) {
  if (!points.length) return { x: 0, y: 0 };
  if (points.length === 1) return points[0];
  let total = 0;
  const segs = [];
  for (let i = 0; i < points.length - 1; i += 1) {
    const len = Math.hypot(points[i + 1].x - points[i].x, points[i + 1].y - points[i].y);
    segs.push(len);
    total += len;
  }
  if (total < 1) return points[0];
  let target = total * t;
  for (let i = 0; i < segs.length; i += 1) {
    if (target <= segs[i] || i === segs.length - 1) {
      const local = segs[i] > 0 ? target / segs[i] : 0;
      return {
        x: points[i].x + (points[i + 1].x - points[i].x) * local,
        y: points[i].y + (points[i + 1].y - points[i].y) * local,
      };
    }
    target -= segs[i];
  }
  return points[points.length - 1];
}

function findClearPillCoords(geom, nonBoundaryNodes, placedPills, idxHint) {
  const tCandidates = [0.5, 0.34, 0.66, 0.24, 0.76];
  const shift = ((idxHint % 3) - 1) * 0.06;
  const orderedTs = tCandidates.map((t) => Math.min(0.82, Math.max(0.18, t + shift)));

  for (const t of orderedTs) {
    const pt = samplePolyline(geom.points, t);
    for (const dyOff of [0, -18, 18, -36, 36]) {
      const cx = pt.x;
      const cy = pt.y + dyOff;
      const hitsNode = nonBoundaryNodes.some(
        (n) => cx >= n.x - 28 && cx <= n.x + NODE_WIDTH + 28 && cy >= n.y - 10 && cy <= n.y + NODE_HEIGHT + 10
      );
      if (hitsNode) continue;
      const hitsPill = placedPills.some((p) => Math.abs(p.x - cx) < 92 && Math.abs(p.y - cy) < 22);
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

  svg.querySelectorAll(".edge-path, .edge-hit").forEach((el) => el.remove());
  labelsLayer.innerHTML = "";

  const reducedMotion = prefersReducedMotion();
  const isFirstRender = !initialEdgeRenderDone;
  const isBootRender = !window.__ECOLENS_READY__;
  const edgeKeyCounts = new Map();
  const cometEntries = [];
  const currentKeys = new Set();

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
    const geom = edgeGeometry(src, dst, offsetIndex, group.length, renderIdx);
    const { path } = geom;

    if (item.type === "group") {
      const pos = findClearPillCoords(geom, nonBoundaryNodes, placedPills, renderIdx);
      const isSelected = store.selection.type === "edge_group" && store.selection.id === item.key;
      const allEmission = item.entries.every(({ edge }) => edge.kind === "emission");
      const groupKind = allEmission
        ? "emission"
        : edgeVisualKind(item.entries[0]?.edge || {}, src, dst);

      const edgeKey = `group:${item.key}`;
      currentKeys.add(edgeKey);
      const isNewEdge = !isFirstRender && !isBootRender && !seenEdgeKeys.has(edgeKey);
      seenEdgeKeys.add(edgeKey);

      const hitEl = document.createElementNS(SVG_NS, "path");
      hitEl.setAttribute("d", path);
      hitEl.setAttribute("class", "edge-hit");
      hitEl.dataset.edgeGroup = item.key;
      hitEl.addEventListener("click", (event) => {
        event.stopPropagation();
        store.select("edge_group", item.key);
      });
      svg.appendChild(hitEl);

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
      if (isNewEdge && !reducedMotion) animateEdgeDrawIn(pathEl);
      cometEntries.push({ d: path, kind: groupKind });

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
    const vKind = edgeVisualKind(edge, src, dst);
    const heat =
      store.heatmapEnabled && store.calculation
        ? getEdgeHeatThickness(edge, store.calculation)
        : null;

    const baseKey = `${edge.from}->${edge.to}:${edge.flow}:${edge.kind || "material"}`;
    const keyCount = (edgeKeyCounts.get(baseKey) || 0) + 1;
    edgeKeyCounts.set(baseKey, keyCount);
    const edgeKey = `${baseKey}#${keyCount}`;
    currentKeys.add(edgeKey);
    const isNewEdge = !isFirstRender && !isBootRender && !seenEdgeKeys.has(edgeKey);
    seenEdgeKeys.add(edgeKey);

    const hitEl = document.createElementNS(SVG_NS, "path");
    hitEl.dataset.edgeIndex = String(idx);
    hitEl.setAttribute("d", path);
    hitEl.setAttribute("class", "edge-hit");
    hitEl.addEventListener("click", (event) => {
      event.stopPropagation();
      store.select("edge", idx);
    });
    svg.appendChild(hitEl);

    const pathEl = document.createElementNS(SVG_NS, "path");
    pathEl.dataset.edgeIndex = String(idx);
    pathEl.setAttribute("d", path);
    pathEl.setAttribute("marker-end", `url(#arrow-${vKind})`);
    if (heat) {
      pathEl.style.strokeWidth = `${heat.strokeWidth}px`;
    }
    pathEl.setAttribute(
      "class",
      `edge-path kind-${vKind}${isSelected ? " is-selected" : ""}`
    );
    pathEl.addEventListener("click", (event) => {
      event.stopPropagation();
      store.select("edge", idx);
    });
    svg.appendChild(pathEl);
    if (isNewEdge && !reducedMotion) animateEdgeDrawIn(pathEl);
    cometEntries.push({ d: path, kind: vKind });

    if (store.labelMode === "minimal" && !isSelected) return;

    const pos = findClearPillCoords(geom, nonBoundaryNodes, placedPills, renderIdx);
    const pill = document.createElement("div");
    pill.dataset.edgeIndex = String(idx);
    const minimalClass = store.labelMode === "clean" && !isSelected ? " is-minimal" : "";
    pill.className = `edge-pill kind-${escapeHtml(vKind)}${minimalClass}${isSelected ? " is-selected" : ""}`;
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
        : `<span>${escapeHtml(edge.flow)}</span><span class="mono" style="opacity: 0.85;">${dispAmount}</span>`;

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

  for (const key of [...seenEdgeKeys]) {
    if (!currentKeys.has(key)) seenEdgeKeys.delete(key);
  }
  initialEdgeRenderDone = true;

  // Calculated flow comets: two passes (1.2s) when a calculation completes or heatmap is enabled.
  const cometSignature =
    store.calculation && cometEntries.length
      ? `${store.calculation?.result?.solution?.total_impact ?? ""}|${store.heatmapEnabled}|${cometEntries.length}|${store.diagram.edges.length}`
      : "";
  if (cometSignature !== lastCometSignature) {
    svg.querySelectorAll(".edge-comet").forEach((el) => el.remove());
    lastCometSignature = cometSignature;
    if (cometSignature && !reducedMotion) {
      for (const entry of cometEntries) {
        spawnComet(svg, entry.d, entry.kind);
      }
    }
  }
}
