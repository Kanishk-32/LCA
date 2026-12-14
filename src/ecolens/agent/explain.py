from __future__ import annotations

from typing import Any, Optional

from ecolens.agent.bom import load_sector_priors
from ecolens.agent.loader import load_agent_strings
from ecolens.agent.schemas import AgentSession, ArchetypeSpec, PlaybookSpec, QaSummary
from ecolens.api.schemas import CalculateResponse
from ecolens.data_io.library import load_background_lci
from ecolens.models import ProjectDiagram


def explain_calculation(
    session: Optional[AgentSession],
    diagram: ProjectDiagram,
    calculation: CalculateResponse,
    qa: QaSummary,
    *,
    archetype: Optional[ArchetypeSpec] = None,
    playbook: Optional[PlaybookSpec] = None,
) -> dict[str, Any]:
    """Produce a comprehensive, transparent LCA explanation with stage/flow math, scopes, categories, and levers."""
    strings = load_agent_strings("en")
    grades_map = strings.get("grades", {})

    fu = diagram.project.functional_unit
    res = calculation.result
    total = float(res.solution.total_impact)
    per_unit = float(res.impact_per_unit)
    unit = res.solution.impact_unit

    node_by_id = {n.id: n for n in diagram.nodes}
    edges_by_src: dict[str, list[Any]] = {}
    for e in diagram.edges:
        edges_by_src.setdefault(e.source_node, []).append(e)

    boxes = sorted(res.contributions.by_box, key=lambda b: abs(b.impact), reverse=True)
    hotspots = [
        {
            "node_id": b.node_id,
            "node_name": b.node_name,
            "node_type": b.node_type,
            "ghg_scope": b.ghg_scope,
            "impact": round(float(b.impact), 4),
            "share_pct": round(float(b.share_pct), 1),
        }
        for b in boxes[:6]
    ]

    stage_breakdown: list[dict[str, Any]] = []
    for b in boxes[:10]:
        node_obj = node_by_id.get(b.node_id)
        node_flows = sorted(
            [f for f in res.contributions.by_flow if f.source_node == b.node_id],
            key=lambda f: (abs(f.impact), abs(f.scaled_amount)),
            reverse=True,
        )
        edge_sources = {
            (e.flow, e.target_node): (e.source or "", e.data_type or "estimated", bool(e.avoided))
            for e in edges_by_src.get(b.node_id, [])
        }
        flow_details = []
        for sf in node_flows[:4]:
            src_txt, dtype, avoided = edge_sources.get((sf.flow, sf.target_node), ("", "estimated", False))
            flow_details.append(
                {
                    "flow": sf.flow,
                    "kind": sf.kind,
                    "amount": round(float(sf.scaled_amount), 4),
                    "unit": sf.unit,
                    "impact": round(float(sf.impact), 4),
                    "share_pct": round(float(sf.share_pct), 1),
                    "data_type": dtype,
                    "avoided": avoided,
                    "source": src_txt,
                }
            )
        stage_breakdown.append(
            {
                "node_id": b.node_id,
                "node_name": b.node_name,
                "node_type": b.node_type,
                "stage": node_obj.stage if node_obj else "gate",
                "ghg_scope": b.ghg_scope,
                "impact": round(float(b.impact), 4),
                "share_pct": round(float(b.share_pct), 1),
                "scaling_factor": round(float(b.scaling_factor), 4),
                "top_flows": flow_details,
            }
        )

    scopes = []
    if res.climate_scopes and res.climate_scopes.categories:
        scopes = [
            {
                "scope": c.scope,
                "label": c.label,
                "impact": round(float(c.impact), 4),
                "share_pct": round(float(c.share_pct), 1),
            }
            for c in res.climate_scopes.categories
        ]

    # Select distinct representative environmental impact categories across EF/ReCiPe/CML
    seen_cats: set[str] = set()
    category_impacts: list[dict[str, Any]] = []
    for ci in res.category_impacts:
        cat_key = ci.category.strip().lower()
        if cat_key in seen_cats:
            continue
        seen_cats.add(cat_key)
        category_impacts.append(
            {
                "method_name": ci.method_name,
                "category": ci.category,
                "impact": round(float(ci.total_impact), 6),
                "unit": ci.impact_unit,
            }
        )
        if len(category_impacts) >= 8:
            break

    uncert_gate = next((g for g in qa.gates if g.id == "G-UNCERT" and g.details), None)
    uncertainty = (
        {
            "mean": round(float(uncert_gate.details.get("mean", total)), 4),
            "p5": round(float(uncert_gate.details.get("p5", total)), 4),
            "p95": round(float(uncert_gate.details.get("p95", total)), 4),
            "cv_pct": round(float(uncert_gate.details.get("cv_pct", 0.0)), 2),
        }
        if uncert_gate and uncert_gate.details
        else None
    )

    xcheck_gate = next((g for g in qa.gates if g.id == "G-XCHECK" and g.details), None)
    db_reference = None
    if session and session.data_mode == "hybrid" and session.selected_db_ref is not None:
        db_reference = {
            "db_id": session.selected_db_ref.db_id,
            "process_id": session.selected_db_ref.process_id,
            "name": session.selected_db_ref.name,
            "geography": session.selected_db_ref.geography,
            "unit": session.selected_db_ref.unit,
            "score": session.selected_db_ref.score,
            "xcheck": dict(xcheck_gate.details) if (xcheck_gate and xcheck_gate.details) else None,
        }

    high_assumptions = [
        {
            "id": a.id,
            "text": a.text,
            "value": a.value,
            "unit": a.unit,
            "source": a.source,
        }
        for a in (session.assumptions if session else [])
        if a.effect == "high"
    ]

    what_ifs: list[str] = []
    if hotspots:
        top = hotspots[0]
        what_ifs.append(
            f"Primary hotspot lever: '{top['node_name']}' drives {top['share_pct']}% ({top['impact']:,.4g} {unit}) of total impact — prioritizing reduction or cleaner inputs here has the highest leverage."
        )
    scope2 = next((s for s in scopes if "2" in s["scope"]), None)
    if scope2 and scope2["share_pct"] >= 15.0 and diagram.project.grid_region != "renewable":
        what_ifs.append(
            f"Electricity grid lever: Scope 2 energy contributes {scope2['share_pct']}% ({scope2['impact']:,.4g} {unit}) under '{diagram.project.grid_region}' — switching to a renewable/low-carbon grid cuts electricity emissions sharply."
        )
    if playbook and playbook.advice:
        what_ifs.extend(playbook.advice[:2])
    elif archetype and archetype.advice:
        what_ifs.extend(archetype.advice[:2])
    # Deduplicate cleanly while preserving order
    what_ifs = list(dict.fromkeys(what_ifs))[:4]

    mode_note = (
        "Built strictly without external database lookups (No Database mode)."
        if (session and session.data_mode == "no_database")
        else (
            f"Linked to database benchmark '{session.selected_db_ref.name}' ({session.selected_db_ref.db_id})."
            if (session and session.selected_db_ref is not None)
            else "Built from guided inputs and EcoLens lifecycle factors."
        )
    )
    headline = (
        f"Total impact for {fu.amount:g} {fu.unit} is {total:,.4g} {unit} "
        f"({per_unit:,.4g} {unit} per {fu.unit}; Grade {qa.grade}). {mode_note}"
    )

    scope_label = (diagram.project.scope or "cradle_to_gate").replace("_", "-")
    grid_label = diagram.project.grid_region or "default"
    method_label = diagram.project.method or "gwp100_ar6"
    detailed_points: list[str] = [
        f"Scope & Method: {scope_label} boundary | Grid: {grid_label} | Primary method: {method_label} | Site-specific share: {res.site_specific_share_pct:.1f}%",
    ]
    if hotspots:
        top3_str = "; ".join(f"{h['node_name']} ({h['impact']:,.4g} {unit}, {h['share_pct']}%)" for h in hotspots[:3])
        detailed_points.append(f"Top Hotspots: {top3_str}")
    if scopes:
        scope_str = " | ".join(f"{s['label']}: {s['impact']:,.4g} {unit} ({s['share_pct']}%)" for s in scopes if s["impact"] != 0)
        if scope_str:
            detailed_points.append(f"GHG Scopes: {scope_str}")
    if uncertainty:
        detailed_points.append(
            f"Monte Carlo 90% CI: {uncertainty['p5']:,.4g} to {uncertainty['p95']:,.4g} {unit} (mean {uncertainty['mean']:,.4g}, CV {uncertainty['cv_pct']}%)"
        )
    if db_reference and db_reference.get("xcheck"):
        xc = db_reference["xcheck"]
        detailed_points.append(
            f"Database Benchmark ({db_reference['name']}): {xc.get('db_value', 0):,.4g} kg CO2e/unit (delta {xc.get('delta_pct', 0)}%)"
        )

    sector_benchmark = None
    if archetype is not None:
        priors_map = (load_sector_priors().get("sectors") or {}).get(archetype.id)
        if isinstance(priors_map, dict) and priors_map.get("sample_count"):
            sector_benchmark = {
                "sector": archetype.title,
                "method": priors_map.get("method", "EF v3.1"),
                "sample_count": int(priors_map.get("sample_count", 0)),
                "p25_kg_co2e": priors_map.get("p25_kg_co2e", 0.0),
                "median_kg_co2e": priors_map.get("median_kg_co2e", 0.0),
                "p75_kg_co2e": priors_map.get("p75_kg_co2e", 0.0),
            }

    edge_lookup = {(e.source_node, e.target_node, e.flow): e for e in diagram.edges}
    # Background-LCI expansion edges live inside sub-diagrams, so the top-level edge lookup
    # cannot see their provenance. Resolve the emission/supply factor back to its starter row.
    bg_factor_source: dict[str, str] = {}
    for factors in load_background_lci().values():
        for factor in factors:
            source = factor.source or f"starter background LCI ({factor.flow_id})"
            bg_factor_source.setdefault(factor.emission_flow, source)
            bg_factor_source.setdefault(factor.flow_id, source)
    sorted_flows = sorted(res.contributions.by_flow, key=lambda f: (abs(f.impact), abs(f.scaled_amount)), reverse=True)
    inventory_flows = []
    for sf in sorted_flows[:14]:
        matched_edge = edge_lookup.get((sf.source_node, sf.target_node, sf.flow))
        fallback_source = bg_factor_source.get(sf.flow, "")
        if not fallback_source and matched_edge is None:
            from_name = node_by_id[sf.source_node].name if sf.source_node in node_by_id else sf.source_node
            fallback_source = f"background LCI expansion from '{from_name}'"
        inventory_flows.append(
            {
                "flow": sf.flow,
                "kind": sf.kind,
                "from": node_by_id[sf.source_node].name if sf.source_node in node_by_id else sf.source_node,
                "to": node_by_id[sf.target_node].name if sf.target_node in node_by_id else sf.target_node,
                "amount": round(float(sf.scaled_amount), 4),
                "unit": sf.unit,
                "impact": round(float(sf.impact), 4),
                "share_pct": round(float(sf.share_pct), 1),
                "data_type": matched_edge.data_type if matched_edge else "estimated",
                "source": matched_edge.source if matched_edge and matched_edge.source else fallback_source,
            }
        )

    dtype_counts = {"measured": 0, "calculated": 0, "estimated": 0, "generic": 0}
    for e in diagram.edges:
        dt = e.data_type or "estimated"
        dtype_counts[dt] = dtype_counts.get(dt, 0) + 1
    provenance_summary = {"edge_count": len(diagram.edges), "counts": dtype_counts}

    return {
        "headline": headline,
        "total_impact": round(total, 6),
        "impact_per_unit": round(per_unit, 6),
        "impact_unit": unit,
        "grade": qa.grade,
        "grade_explanation": grades_map.get(qa.grade, ""),
        "completeness_pct": qa.completeness_pct,
        "site_specific_share_pct": round(float(res.site_specific_share_pct), 1),
        "generic_share_pct": round(float(res.generic_share_pct), 1),
        "hotspots": hotspots,
        "stage_breakdown": stage_breakdown,
        "scopes": scopes,
        "category_impacts": category_impacts,
        "uncertainty": uncertainty,
        "db_reference": db_reference,
        "sector_benchmark": sector_benchmark,
        "inventory_flows": inventory_flows,
        "provenance_summary": provenance_summary,
        "detailed_points": detailed_points,
        "high_effect_assumptions": high_assumptions,
        "what_ifs": what_ifs,
        "reasons": list(qa.reasons),
    }
