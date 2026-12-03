export function getNodeHeatInfo(nodeId, calculation) {
  const boxes = calculation?.result?.contributions?.by_box || [];
  const box = boxes.find((b) => b.node_id === nodeId);
  if (!box) return null;

  const share = Math.max(0, Math.min(100, box.share_pct));
  let bg = "#f0fdf4";
  let border = "#86efac";
  if (share >= 40) {
    bg = "#fff1f2";
    border = "#fb7185";
  } else if (share >= 15) {
    bg = "#fffbeb";
    border = "#fbbf24";
  } else if (share > 0) {
    bg = "#f0fdfa";
    border = "#2dd4bf";
  }

  return {
    impact: box.impact,
    sharePct: box.share_pct,
    unit: calculation.result.solution.impact_unit,
    bg,
    border,
  };
}

export function getEdgeHeatThickness(edge, calculation) {
  const flows = calculation?.result?.contributions?.by_flow || [];
  const match = flows.find(
    (f) => f.source_node === edge.from && f.target_node === edge.to && f.flow === edge.flow
  );
  if (!match) return { strokeWidth: 2.4, scaledAmount: edge.amount };

  const maxAmount = Math.max(1e-9, ...flows.map((f) => Math.abs(f.scaled_amount)));
  const maxImpact = Math.max(1e-9, ...flows.map((f) => Math.abs(f.impact)));
  const ratio = match.impact > 0
    ? Math.abs(match.impact) / maxImpact
    : Math.abs(match.scaled_amount) / maxAmount;

  return {
    strokeWidth: 2 + Math.sqrt(Math.max(0, ratio)) * 6.5,
    scaledAmount: match.scaled_amount,
  };
}
