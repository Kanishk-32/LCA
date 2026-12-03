import { downloadTextFile, formatNumber, slugifyId } from "./utils.js";

export function buildMarkdownReport(diagram, calculation, comparison = null) {
  const { solution, contributions } = calculation.result;
  const fu = diagram.project.functional_unit;
  const fuNode = diagram.nodes.find((n) => n.id === fu.node);
  const lines = [];

  lines.push(`# EcoLens LCA Report: ${diagram.project.name}`);
  lines.push("");
  lines.push(`- **Functional Unit:** ${formatNumber(fu.amount)} ${fu.unit} (${fuNode ? fuNode.name : fu.node})`);
  lines.push(`- **Impact Method:** ${solution.method_name} (\`${solution.method_id}\`)`);
  lines.push(`- **Total Impact:** **${formatNumber(solution.total_impact)} ${solution.impact_unit}**`);
  lines.push(`- **Data Notice:** ${calculation.data_notice}`);
  lines.push("");

  lines.push("## 1. Hotspot Contributions by Step");
  lines.push("");
  lines.push(`| Step | Type | Scaling Factor | Impact (${solution.impact_unit}) | Share (%) |`);
  lines.push("|---|---|---:|---:|---:|");
  for (const box of contributions.by_box) {
    lines.push(
      `| ${box.node_name} | ${box.node_type} | ${formatNumber(box.scaling_factor, 4)} | ${formatNumber(box.impact)} | ${box.share_pct.toFixed(1)}% |`
    );
  }
  lines.push("");

  lines.push("## 2. Inventory Totals");
  lines.push("");
  const invEntries = Object.entries(solution.inventory || {});
  if (invEntries.length) {
    lines.push("| Emission / Resource Flow | Total | Unit |");
    lines.push("|---|---:|---|");
    for (const [flowId, amount] of invEntries) {
      const unit = solution.inventory_units?.[flowId] || "";
      lines.push(`| ${flowId} | ${formatNumber(amount)} | ${unit} |`);
    }
  } else {
    lines.push("_No biosphere flows recorded._");
  }
  lines.push("");

  lines.push("## 3. Scaled Process Flows");
  lines.push("");
  lines.push(`| Flow | Kind | From | To | Scaled Amount | Unit | Impact (${solution.impact_unit}) |`);
  lines.push("|---|---|---|---|---:|---|---:|");
  for (const f of contributions.by_flow) {
    lines.push(
      `| ${f.flow} | ${f.kind} | ${f.source_node} | ${f.target_node} | ${formatNumber(f.scaled_amount)} | ${f.unit} | ${formatNumber(f.impact)} |`
    );
  }
  lines.push("");

  if (comparison) {
    lines.push("## 4. Scenario Comparison");
    lines.push("");
    lines.push(`- **Baseline (${comparison.baseline_name}):** ${formatNumber(comparison.baseline_impact)} ${comparison.impact_unit}`);
    lines.push(`- **Current (${comparison.alternative_name}):** ${formatNumber(comparison.alternative_impact)} ${comparison.impact_unit}`);
    lines.push(`- **Difference:** ${formatNumber(comparison.delta_impact)} ${comparison.impact_unit}`);
    lines.push("");
  }

  return lines.join("\n");
}

export function exportMarkdownReport(diagram, calculation, comparison = null) {
  const md = buildMarkdownReport(diagram, calculation, comparison);
  const filename = `${slugifyId(diagram.project.name, "ecolens_report")}_report.md`;
  downloadTextFile(filename, md, "text/markdown");
  return filename;
}
