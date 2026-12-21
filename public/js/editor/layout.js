export function autoLayoutDiagram(diagram) {
  const nodes = diagram.nodes.filter((n) => n.type !== "boundary");
  const boundaries = diagram.nodes.filter((n) => n.type === "boundary");
  const edges = diagram.edges;
  const sinkNodes = new Set(
    nodes.filter((n) => n.type === "environment" || n.type === "waste").map((n) => n.id)
  );
  const flowNodes = nodes.filter((n) => !sinkNodes.has(n.id));

  const incomingCount = new Map(flowNodes.map((n) => [n.id, 0]));
  const adj = new Map(flowNodes.map((n) => [n.id, []]));

  for (const edge of edges) {
    if (sinkNodes.has(edge.to) || sinkNodes.has(edge.from)) continue;
    if (adj.has(edge.from) && incomingCount.has(edge.to)) {
      adj.get(edge.from).push(edge.to);
      incomingCount.set(edge.to, incomingCount.get(edge.to) + 1);
    }
  }

  const level = new Map();
  const queue = [];
  for (const node of flowNodes) {
    if ((incomingCount.get(node.id) || 0) === 0) {
      level.set(node.id, 0);
      queue.push(node.id);
    }
  }

  const runBfs = () => {
    let guard = 0;
    while (queue.length && guard < 1000) {
      guard += 1;
      const current = queue.shift();
      const curLevel = level.get(current) || 0;
      for (const nxt of adj.get(current) || []) {
        const candidate = Math.min(curLevel + 1, flowNodes.length - 1);
        if ((level.get(nxt) ?? -1) < candidate) {
          level.set(nxt, candidate);
          queue.push(nxt);
        }
      }
    }
  };

  runBfs();
  for (const node of flowNodes) {
    if (!level.has(node.id)) {
      level.set(node.id, 0);
      queue.push(node.id);
      runBfs();
    }
  }

  const columns = new Map();
  for (const node of flowNodes) {
    const col = level.get(node.id) ?? 0;
    if (!columns.has(col)) columns.set(col, []);
    columns.get(col).push(node);
  }

  const sortedCols = [...columns.entries()].sort((a, b) => a[0] - b[0]);
  const maxRows = Math.max(1, ...sortedCols.map(([, list]) => list.length));
  const rowStep = 132;
  const colStep = 280;
  const topOffset = 150;
  const leftOffset = 100;

  let maxY = topOffset;
  let maxX = leftOffset;
  for (const [col, colNodes] of sortedCols) {
    const colHeight = (colNodes.length - 1) * rowStep;
    const totalHeight = (maxRows - 1) * rowStep;
    const startY = topOffset + Math.round((totalHeight - colHeight) / 2);
    colNodes.forEach((node, idx) => {
      node.x = leftOffset + col * colStep;
      node.y = startY + idx * rowStep;
      maxX = Math.max(maxX, node.x);
      maxY = Math.max(maxY, node.y);
    });
  }

  const sinks = nodes.filter((n) => sinkNodes.has(n.id));
  const airSinks = sinks.filter((n) => n.type === "environment");
  const wasteSinks = sinks.filter((n) => n.type === "waste");

  airSinks.forEach((node, idx) => {
    node.x = leftOffset + colStep + idx * 240;
    node.y = 48;
  });
  wasteSinks.forEach((node, idx) => {
    node.x = Math.min(maxX, leftOffset + (sortedCols.length - 1) * colStep) - idx * 220;
    node.y = maxY + 148;
  });

  // Refit any system boundaries cleanly around their corresponding nodes
  if (boundaries.length && nodes.length) {
    const NODE_W = 186;
    const NODE_H = 76;
    const padX = 56;
    const padTop = 58;
    const padBottom = 48;
    const boundsFor = (list) => {
      const minX = Math.min(...list.map((n) => n.x)) - padX;
      const minY = Math.min(...list.map((n) => n.y)) - padTop;
      const mx = Math.max(...list.map((n) => n.x + NODE_W)) + padX;
      const my = Math.max(...list.map((n) => n.y + NODE_H)) + padBottom;
      return {
        x: Math.max(10, Math.round(minX / 10) * 10),
        y: Math.max(10, Math.round(minY / 10) * 10),
        width: Math.max(260, Math.round((mx - Math.max(10, minX)) / 10) * 10),
        height: Math.max(180, Math.round((my - Math.max(10, minY)) / 10) * 10),
      };
    };

    for (const b of boundaries) {
      if (/foreground/i.test(b.name || "") || b.id === "fg_boundary") {
        const fgNodes = nodes.filter(
          (n) => n.type === "process" || n.type === "transport"
        );
        if (fgNodes.length) {
          Object.assign(b, boundsFor(fgNodes));
          continue;
        }
      }
      Object.assign(b, boundsFor(nodes));
    }
  }
}
