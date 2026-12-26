export function getNodeHeatInfo(nodeId, calculation) {
  const boxes = calculation?.result?.contributions?.by_box || [];
  const box = boxes.find((b) => b.node_id === nodeId);
  if (!box) return null;

  const share = Math.max(0, Math.min(100, box.share_pct));
  let bg = "var(--heat-neutral-bg)";
  let border = "var(--heat-neutral-border)";
  if (share >= 40) {
    bg = "var(--heat-high-bg)";
    border = "var(--heat-high-border)";
  } else if (share >= 15) {
    bg = "var(--heat-mid-bg)";
    border = "var(--heat-mid-border)";
  } else if (share > 0) {
    bg = "var(--heat-low-bg)";
    border = "var(--heat-low-border)";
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
  const matches = flows.filter(
    (f) => f.source_node === edge.from && f.target_node === edge.to && f.flow === edge.flow
  );
  if (!matches.length) return { strokeWidth: 2.4, scaledAmount: edge.amount };

  const scaledAmount = matches.reduce((sum, f) => sum + Number(f.scaled_amount || 0), 0);
  const scaledImpact = matches.reduce((sum, f) => sum + Number(f.impact || 0), 0);
  const maxAmount = Math.max(1e-9, ...flows.map((f) => Math.abs(f.scaled_amount)));
  const maxImpact = Math.max(1e-9, ...flows.map((f) => Math.abs(f.impact)));
  const ratio = Math.abs(scaledImpact) > 0
    ? Math.abs(scaledImpact) / maxImpact
    : Math.abs(scaledAmount) / maxAmount;

  return {
    strokeWidth: 2 + Math.sqrt(Math.max(0, ratio)) * 6.5,
    scaledAmount,
  };
}
