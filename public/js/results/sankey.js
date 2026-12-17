import { escapeHtml, formatNumber } from "../utils.js?v=20261206";

const KIND_FILL = {
  material: "#34d399",
  energy: "#fbbf24",
  emission: "#fb7185",
};

const NODE_FILL = {
  source: "#34d399",
  process: "#1e7550",
  transport: "#f59e0b",
  product: "#3b82f6",
  environment: "#f43f5e",
  waste: "#b7e47b",
};

function computeNodeLayers(nodes, links) {
  const incoming = new Map(nodes.map((n) => [n.id, 0]));
  const adj = new Map(nodes.map((n) => [n.id, []]));
  for (const link of links) {
    if (adj.has(link.source) && incoming.has(link.target)) {
      adj.get(link.source).push(link.target);
      incoming.set(link.target, incoming.get(link.target) + 1);
    }
  }

  const layer = new Map();
  const queue = [];
  for (const node of nodes) {
    if ((incoming.get(node.id) || 0) === 0) {
      layer.set(node.id, 0);
      queue.push(node.id);
    }
  }

  let guard = 0;
  const maxSteps = Math.max(200, nodes.length * nodes.length);
  while (layer.size < nodes.length && guard < maxSteps) {
    if (!queue.length) {
      // Seed remaining cyclic component node with lowest in-degree.
      const unvisited = nodes
        .filter((n) => !layer.has(n.id))
        .sort((a, b) => (incoming.get(a.id) || 0) - (incoming.get(b.id) || 0));
      if (!unvisited.length) break;
      layer.set(unvisited[0].id, 0);
      queue.push(unvisited[0].id);
    }
    while (queue.length && guard < maxSteps) {
      guard += 1;
      const cur = queue.shift();
      const curLayer = layer.get(cur) || 0;
      for (const nxt of adj.get(cur) || []) {
        const nextLayer = curLayer + 1;
        if (nextLayer < nodes.length && (layer.get(nxt) ?? -1) < nextLayer) {
          layer.set(nxt, nextLayer);
          queue.push(nxt);
        }
      }
    }
  }

  for (const node of nodes) {
    if (!layer.has(node.id)) layer.set(node.id, 0);
  }
  return layer;
}

export function renderSankey(container, diagram, calculation) {
  if (!container || !diagram || !calculation) return;

  const { solution, contributions } = calculation.result;
  const flows = contributions.by_flow || [];
  if (!flows.length) {
    container.innerHTML = `<p style="color: var(--text-muted);">No flows to display.</p>`;
    return;
  }

  const nodesById = new Map(diagram.nodes.map((n) => [n.id, n]));
  const activeNodeIds = new Set();
  const links = flows
    .filter((f) => nodesById.has(f.source_node) && nodesById.has(f.target_node))
    .map((f) => {
      activeNodeIds.add(f.source_node);
      activeNodeIds.add(f.target_node);
      // Weight combines normalized visual magnitude so zero/tiny edges remain visible
      const magnitude = Math.max(Math.abs(f.impact), Math.abs(f.scaled_amount) * 0.1, 1);
      return {
        source: f.source_node,
        target: f.target_node,
        flow: f.flow,
        kind: f.kind,
        scaledAmount: f.scaled_amount,
        unit: f.unit,
        impact: f.impact,
        weight: magnitude,
      };
    });

  const nodes = diagram.nodes.filter((n) => activeNodeIds.has(n.id));
  const layerMap = computeNodeLayers(nodes, links);
  const maxLayer = Math.max(1, ...layerMap.values());

  const columns = new Map();
  for (const node of nodes) {
    const col = layerMap.get(node.id) ?? 0;
    if (!columns.has(col)) columns.set(col, []);
    columns.get(col).push(node);
  }

  const maxColCount = Math.max(1, ...[...columns.values()].map((c) => c.length));
  const width = 880;
  const height = Math.max(400, maxColCount * 54 + 60);
  const padX = 110;
  const padY = 28;
  const nodeWidth = 18;
  const usableWidth = width - padX * 2 - nodeWidth;
  const usableHeight = height - padY * 2;

  const nodeWeights = new Map(nodes.map((n) => [n.id, { inW: 0, outW: 0 }]));
  for (const link of links) {
    nodeWeights.get(link.source).outW += link.weight;
    nodeWeights.get(link.target).inW += link.weight;
  }

  const maxColWeight = Math.max(
    1,
    ...[...columns.values()].map((colNodes) =>
      colNodes.reduce((acc, n) => {
        const w = nodeWeights.get(n.id);
        return acc + Math.max(w.inW, w.outW, 1);
      }, 0)
    )
  );

  const pxPerWeight = Math.min(18, (usableHeight - 40) / maxColWeight);
  const nodeRects = new Map();

  for (const [col, colNodes] of columns.entries()) {
    const x = padX + (col / maxLayer) * usableWidth;
    const totalColHeight = colNodes.reduce((acc, n) => {
      const w = nodeWeights.get(n.id);
      return acc + Math.max(22, Math.max(w.inW, w.outW, 1) * pxPerWeight);
    }, 0);
    const gap = Math.max(14, (usableHeight - totalColHeight) / Math.max(1, colNodes.length + 1));
    let y = padY + gap;

    for (const node of colNodes) {
      const w = nodeWeights.get(node.id);
      const h = Math.max(22, Math.max(w.inW, w.outW, 1) * pxPerWeight);
      nodeRects.set(node.id, { x, y, width: nodeWidth, height: h, node, outOffset: 0, inOffset: 0 });
      y += h + gap;
    }
  }

  const ribbonPaths = links
    .map((link, idx) => {
      const s = nodeRects.get(link.source);
      const t = nodeRects.get(link.target);
      if (!s || !t) return "";

      const sTotal = Math.max(1, nodeWeights.get(link.source).outW);
      const tTotal = Math.max(1, nodeWeights.get(link.target).inW);
      const thicknessS = Math.max(3, (link.weight / sTotal) * s.height);
      const thicknessT = Math.max(3, (link.weight / tTotal) * t.height);
      const availS = Math.max(2, s.height - s.outOffset);
      const availT = Math.max(2, t.height - t.inOffset);
      const thickness = Math.min(thicknessS, thicknessT, availS, availT, 44);

      const y1 = s.y + s.outOffset + thickness / 2;
      const y2 = t.y + t.inOffset + thickness / 2;
      s.outOffset += thickness;
      t.inOffset += thickness;

      const x1 = s.x + s.width;
      const x2 = t.x;
      const dx = Math.max(45, Math.abs(x2 - x1) * 0.5);
      const stroke = KIND_FILL[link.kind] || "#0ea5a4";
      const d = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;

      return `
        <path
          class="sankey-ribbon"
          data-link-idx="${idx}"
          d="${d}"
          fill="none"
          stroke="${stroke}"
          stroke-opacity="0.34"
          stroke-width="${thickness}"
          stroke-linecap="butt"
        >
          <title>${escapeHtml(link.flow)}: ${formatNumber(link.scaledAmount)} ${escapeHtml(link.unit)}${link.impact ? ` (${formatNumber(link.impact)} ${escapeHtml(solution.impact_unit)})` : ""}</title>
        </path>
      `;
    })
    .join("");

  const nodeElements = [...nodeRects.values()]
    .map(({ x, y, width: nw, height: nh, node }) => {
      const fill = NODE_FILL[node.type] || "#334155";
      const labelLeft = x > width * 0.65;
      const textX = labelLeft ? x - 8 : x + nw + 8;
      const anchor = labelLeft ? "end" : "start";
      return `
        <g class="sankey-node" data-sankey-node="${escapeHtml(node.id)}">
          <rect x="${x}" y="${y}" width="${nw}" height="${nh}" rx="4" fill="${fill}"></rect>
          <text x="${textX}" y="${y + nh / 2 + 4}" text-anchor="${anchor}" font-size="11.5" font-weight="600" fill="currentColor" style="paint-order: stroke; stroke: var(--bg-surface); stroke-width: 3.5px; stroke-linejoin: round;">
            ${escapeHtml(node.name)}
          </text>
        </g>
      `;
    })
    .join("");

  container.innerHTML = `
    <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
      <div class="panel-title">System Flow Sankey</div>
      <div id="sankey-hover-readout" class="mono" style="font-size: 0.78rem; color: var(--text-secondary);">
        Hover a ribbon to inspect scaled flow &amp; impact
      </div>
    </div>
    <div style="overflow-x: auto;">
      <svg viewBox="0 0 ${width} ${height}" style="width: 100%; max-height: ${Math.min(620, height)}px; display: block; color: var(--text-primary);">
        ${ribbonPaths}
        ${nodeElements}
      </svg>
    </div>
  `;

  const readout = container.querySelector("#sankey-hover-readout");
  container.querySelectorAll(".sankey-ribbon").forEach((el) => {
    el.addEventListener("mouseenter", () => {
      el.setAttribute("stroke-opacity", "0.75");
      const link = links[Number(el.dataset.linkIdx)];
      if (readout && link) {
        const srcName = nodesById.get(link.source)?.name || link.source;
        const dstName = nodesById.get(link.target)?.name || link.target;
        readout.textContent = `${srcName} → ${dstName} | ${link.flow}: ${formatNumber(link.scaledAmount)} ${link.unit}${
          link.impact ? ` (${formatNumber(link.impact)} ${solution.impact_unit})` : ""
        }`;
      }
    });
    el.addEventListener("mouseleave", () => {
      el.setAttribute("stroke-opacity", "0.34");
    });
  });
}
