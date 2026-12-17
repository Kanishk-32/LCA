import { downloadTextFile, formatNumber, slugifyId } from "./utils.js?v=20261206";

export function buildMarkdownReport(diagram, calculation, comparison = null, extra = null) {
  const { solution, contributions } = calculation.result;
  const stamp = calculation.stamp;
  const fu = diagram.project.functional_unit;
  const fuNode = diagram.nodes.find((n) => n.id === fu.node);
  const lines = [];

  lines.push(`# EcoLens LCA Report: ${diagram.project.name}`);
  lines.push("");
  const p = diagram.project;
  lines.push(`- **Functional Unit:** ${formatNumber(fu.amount)} ${fu.unit} (${fuNode ? fuNode.name : fu.node})`);
  lines.push(`- **System Scope:** ${p.scope || "All active nodes"}`);
  lines.push(`- **Impact Method:** ${solution.method_name} (\`${solution.method_id}\`)`);
  if (p.intended_application) lines.push(`- **Intended Application:** ${p.intended_application}`);
  if (p.reasons_for_study) lines.push(`- **Reason for Study:** ${p.reasons_for_study}`);
  if (p.intended_audience) lines.push(`- **Intended Audience:** ${p.intended_audience}`);
  if (p.comparative_assertion) {
    lines.push(`- **Comparative Assertion:** Yes (public assertion declared; Critical Review: ${p.critical_review_type || "none declared"})`);
  } else if (p.critical_review_type) {
    lines.push(`- **Critical Review:** ${p.critical_review_type.replace(/_/g, " ")}`);
  }
  if (p.cut_off_criteria) lines.push(`- **Cut-off Criteria:** ${p.cut_off_criteria}`);
  if (calculation.grid_region) {
    lines.push(`- **Grid Region:** \`${calculation.grid_region}\``);
  }
  lines.push(`- **Total Impact:** **${formatNumber(solution.total_impact)} ${solution.impact_unit}**`);
  if (calculation.result.impact_per_unit !== undefined && fu.amount !== 1) {
    lines.push(`- **Intensity per Unit:** ${formatNumber(calculation.result.impact_per_unit)} ${solution.impact_unit} / ${fu.unit}`);
  }
  if (calculation.result.site_specific_share_pct !== undefined) {
    lines.push(`- **Site-Specific Impact Share:** ${calculation.result.site_specific_share_pct.toFixed(1)}%`);
  }
  if (calculation.result.reconciled !== undefined) {
    lines.push(
      `- **Reconciliation Check:** ${calculation.result.reconciled ? "PASS" : "MISMATCH"} (box-sum delta = ${formatNumber(calculation.result.reconciliation_delta || 0)})`
    );
  }
  if (extra?.data_quality_counts) {
    const dq = extra.data_quality_counts;
    lines.push(
      `- **Data Quality Classification:** ${dq.measured || 0} measured, ${dq.calculated || 0} calculated/literature, ${dq.estimated || 0} estimated, ${dq.generic || 0} generic`
    );
  }
  lines.push(`- **Data Notice:** ${calculation.data_notice}`);
  if (stamp) {
    lines.push(`- **Version Stamp:** EcoLens v${stamp.engine_version} | Data \`${stamp.data_version}\` | Project SHA-256 \`${(stamp.project_hash || "").slice(0, 12)}\` | ${stamp.calculated_at_utc}`);
    if (stamp.method_source) {
      lines.push(`- **Method Reference:** ${stamp.method_source}`);
    }
  }
  lines.push("");

  lines.push("## 1. Hotspot Contributions by Step");
  lines.push("");
  lines.push(`| Step | Type | Scope | Scaling Factor | Impact (${solution.impact_unit}) | Share (%) |`);
  lines.push("|---|---|---|---:|---:|---:|");
  for (const box of contributions.by_box) {
    lines.push(
      `| ${box.node_name} | ${box.node_type} | ${box.scope_detail || box.ghg_scope || ""} | ${formatNumber(box.scaling_factor, 4)} | ${formatNumber(box.impact)} | ${box.share_pct.toFixed(1)}% |`
    );
  }
  lines.push("");

  const scopes = calculation.result.climate_scopes || calculation.result.scope_breakdown;
  if (scopes) {
    lines.push(`## 2. GHG Scope 1 / 2 / 3 Breakdown (${scopes.impact_unit})`);
    lines.push("");
    lines.push(`- **Scope 1 (Direct On-Site):** ${formatNumber(scopes.scope_1_impact)} ${scopes.impact_unit} (${(scopes.scope_1_share_pct || 0).toFixed(1)}%)`);
    lines.push(`- **Scope 2 (Purchased Energy):** ${formatNumber(scopes.scope_2_impact)} ${scopes.impact_unit} (${(scopes.scope_2_share_pct || 0).toFixed(1)}%)`);
    lines.push(`- **Scope 1 + 2 Operational Total:** ${formatNumber(scopes.scope_1_2_impact)} ${scopes.impact_unit} (${(scopes.scope_1_2_share_pct || 0).toFixed(1)}%)`);
    lines.push(`- **Scope 3 (Value Chain):** ${formatNumber(scopes.scope_3_impact)} ${scopes.impact_unit} (${(scopes.scope_3_share_pct || 0).toFixed(1)}%) — Upstream: ${formatNumber(scopes.scope_3_upstream_impact)}, Downstream: ${formatNumber(scopes.scope_3_downstream_impact)}`);
    lines.push("");
  }

  const categories = calculation.result.category_impacts || [];
  const nw = calculation.result.normalization_weighting;
  if (categories.length > 1 || nw?.active) {
    lines.push("## LCIA Multi-Category Profile & Weighting");
    lines.push("");
    if (nw?.active) {
      lines.push(`- **LCIA Basis:** ${nw.basis} (${nw.normalized_count} normalized, ${nw.weighted_count} weighted)`);
      if (nw.total_weighted_score != null) {
        lines.push(`- **Total Weighted Score (TNEB):** **${formatNumber(nw.total_weighted_score)}**`);
      }
      lines.push("");
    }
    lines.push("| Category | Impact | Unit | Group | Norm. Ref (N) | Normalized (NEB) | Weight (W) | Weighted Score |");
    lines.push("|---|---:|---|---|---:|---:|---:|---:|");
    for (const c of categories) {
      lines.push(
        `| ${c.method_name} | ${formatNumber(c.total_impact)} | ${c.impact_unit} | ${c.group_label || "—"} | ${c.normalization_ref != null ? formatNumber(c.normalization_ref) : "—"} | ${c.normalized_impact != null ? formatNumber(c.normalized_impact) : "—"} | ${c.weight_factor != null ? formatNumber(c.weight_factor) : "—"} | ${c.weighted_score != null ? formatNumber(c.weighted_score) : "—"} |`
      );
    }
    lines.push("");
  }

  lines.push("## Inventory Totals");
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
    lines.push(`- **Compatibility Check:** ${comparison.comparable === false ? "INDICATIVE ONLY — boundaries/units differ" : "Compatible"}`);
    for (const cw of comparison.compatibility_warnings || []) {
      lines.push(`  - ⚠ ${cw}`);
    }
    for (const ch of comparison.change_summary || []) {
      lines.push(`  - Δ ${ch}`);
    }
    lines.push("");
  }

  if (extra?.report_sections?.length) {
    lines.push("## ISO 14040/14044 15-Section Structured Audit Summary");
    lines.push("");
    for (const sec of extra.report_sections) {
      lines.push(`${sec.number}. **${sec.title}:** ${sec.summary}`);
    }
    lines.push("");
  }

  const unchar = solution.uncharacterized_flows || [];
  lines.push("## Interpretation, Completeness & Compliance");
  lines.push("");
  if (diagram.project.assumptions_limitations) {
    lines.push(`- **Assumptions & Limitations:** ${diagram.project.assumptions_limitations}`);
  }
  if (diagram.project.conclusions_recommendations) {
    lines.push(`- **Conclusions & Recommendations:** ${diagram.project.conclusions_recommendations}`);
  }
  if (unchar.length) {
    lines.push(`- **Uncharacterized Biosphere Flows in ${solution.method_id}:** ${unchar.join(", ")}`);
  } else {
    lines.push("- **Missing Characterization Factors:** None (100% of active biosphere flows characterized).");
  }
  for (const item of extra?.interpretation_checklist || []) {
    lines.push(`- **${item.title} (${item.status ? "PASS" : "REVIEW"}):** ${item.detail}`);
  }
  for (const item of extra?.iso_compliance || []) {
    lines.push(`- **ISO 14040 — ${item.title} (${item.status ? "PASS" : "REVIEW"}):** ${item.detail}`);
  }
  lines.push("");
  lines.push(`> **Methodological Disclaimer:** ${stamp?.disclaimer || "LCIA results indicate relative, potential environmental impacts and are not automatically ISO 14040/44 compliant without critical review."}`);
  lines.push("");

  return lines.join("\n");
}

export function exportMarkdownReport(diagram, calculation, comparison = null, extra = null) {
  const md = buildMarkdownReport(diagram, calculation, comparison, extra);
  const filename = `${slugifyId(diagram.project.name, "ecolens_report")}_report.md`;
  downloadTextFile(filename, md, "text/markdown");
  return filename;
}
