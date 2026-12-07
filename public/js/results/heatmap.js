export function getNodeHeatInfo(nodeId, calculation) {
  const boxes = calculation?.result?.contributions?.by_box || [];
  const box = boxes.find((b) => b.node_id === nodeId);
  if (!box) return null;

  const share = Math.max(0, Math.min(100, box.share_pct));
  const isLight = document.documentElement.dataset.theme === "light";
  let bg = isLight ? "#f0fdf4" : "rgba(52, 211, 153, 0.14)";
  let border = isLight ? "#86efac" : "#34d399";
  if (share >= 40) {
    bg = isLight ? "#fff1f2" : "rgba(251, 113, 133, 0.2)";
    border = "#fb7185";
  } else if (share >= 15) {
    bg = isLight ? "#fffbeb" : "rgba(251, 191, 36, 0.18)";
    border = "#fbbf24";
  } else if (share > 0) {
    bg = isLight ? "#f0fdfa" : "rgba(45, 212, 191, 0.15)";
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
