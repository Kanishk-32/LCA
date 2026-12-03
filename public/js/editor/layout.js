export function autoLayoutDiagram(diagram) {
  const nodes = diagram.nodes.filter((n) => n.type !== "boundary");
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

  let guard = 0;
  while (queue.length && guard < 1000) {
    guard += 1;
    const current = queue.shift();
    const curLevel = level.get(current) || 0;
    for (const nxt of adj.get(current) || []) {
      const candidate = Math.min(curLevel + 1, flowNodes.length);
      if ((level.get(nxt) ?? -1) < candidate) {
        level.set(nxt, candidate);
        queue.push(nxt);
      }
    }
  }

  const columns = new Map();
  for (const node of flowNodes) {
    const col = level.get(node.id) ?? 0;
    if (!columns.has(col)) columns.set(col, []);
    columns.get(col).push(node);
  }

  let maxY = 120;
  for (const [col, colNodes] of [...columns.entries()].sort((a, b) => a[0] - b[0])) {
    colNodes.forEach((node, idx) => {
      node.x = 80 + col * 250;
      node.y = 80 + idx * 135;
      maxY = Math.max(maxY, node.y);
    });
  }

  const sinks = nodes.filter((n) => sinkNodes.has(n.id));
  sinks.forEach((node, idx) => {
    node.x = 330 + idx * 240;
    node.y = maxY + 180;
  });
}
