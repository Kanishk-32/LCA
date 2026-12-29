from __future__ import annotations

from typing import Any, Optional

from ecolens.agent.bom import load_sector_priors
from ecolens.config import default_method_id, default_scope_id
from ecolens.agent.loader import load_agent_strings
from ecolens.agent.schemas import AgentSession, ArchetypeSpec, PlaybookSpec, QaSummary
from ecolens.api.schemas import CalculateResponse
from ecolens.data_io import load_background_lci, load_grid_factors
from ecolens.engine.pv_yield import compute_pv_lifetime_generation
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
                "unit": res.climate_scopes.impact_unit or unit,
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
    if any(h["impact"] > 0 for h in hotspots):
        top = next(h for h in hotspots if h["impact"] > 0)
        what_ifs.append(
            f"Primary hotspot lever: '{top['node_name']}' drives {top['share_pct']}% ({top['impact']:,.4g} {unit}) of total impact — prioritizing reduction or cleaner inputs here has the highest leverage."
        )
    scope2 = next((s for s in scopes if s["scope"] == "scope_2"), None)
    scope_unit = (res.climate_scopes.impact_unit if res.climate_scopes else "") or unit
    if scope2 and scope2["share_pct"] >= 15.0 and diagram.project.grid_region != "renewable":
        what_ifs.append(
            f"Electricity grid lever: Scope 2 energy contributes {scope2['share_pct']}% ({scope2['impact']:,.4g} {scope_unit}) under '{diagram.project.grid_region}' — switching to a renewable/low-carbon grid cuts electricity emissions sharply."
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

    scope_label = (diagram.project.scope or default_scope_id()).replace("_", "-")
    grid_label = diagram.project.grid_region or "default"
    method_label = diagram.project.method or default_method_id()
    detailed_points: list[str] = [
        f"Scope & Method: {scope_label} boundary | Grid: {grid_label} | Primary method: {method_label} | Site-specific share: {res.site_specific_share_pct:.1f}%",
    ]
    if hotspots:
        top3_str = "; ".join(f"{h['node_name']} ({h['impact']:,.4g} {unit}, {h['share_pct']}%)" for h in hotspots[:3])
        detailed_points.append(f"Top Hotspots: {top3_str}")
    if scopes:
        scope_str = " | ".join(f"{s['label']}: {s['impact']:,.4g} {scope_unit} ({s['share_pct']}%)" for s in scopes if s["impact"] != 0)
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
    if archetype is not None and session and session.data_mode == "hybrid" and "co2" in unit.lower():
        priors_map = (load_sector_priors().get("sectors") or {}).get(archetype.id)
        if (isinstance(priors_map, dict) and priors_map.get("sample_count")
                and priors_map.get("exemplars")
                and all(x.get("unit") == fu.unit for x in priors_map["exemplars"])
                and all(priors_map.get(k) is not None for k in ("p25_kg_co2e", "median_kg_co2e", "p75_kg_co2e"))):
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
    # Match background provenance by supplying flow AND emitted species. Many
    # unrelated factors emit CO2; looking it up by species alone misattributes them.
    background = load_background_lci()
    grid = load_grid_factors().get(diagram.project.grid_region or "")
    def background_source(node_id: str, emission: str) -> str:
        sources = set()
        for edge in edges_by_src.get(node_id, []):
            if edge.flow == "electricity_grid" and emission == "co2_fossil":
                if diagram.project.custom_grid_co2_per_mwh is not None:
                    sources.add(diagram.project.custom_grid_source or "Custom grid (source not recorded)")
                    continue
                if grid and grid.source:
                    sources.add(grid.source)
                    continue
            sources.update(row.source for row in background.get(edge.flow, []) if row.emission_flow == emission and row.source)
        return "; ".join(sorted(sources))
    sorted_flows = sorted(res.contributions.by_flow, key=lambda f: (abs(f.impact), abs(f.scaled_amount)), reverse=True)
    inventory_flows = []
    for sf in sorted_flows[:14]:
        matched_edge = edge_lookup.get((sf.source_node, sf.target_node, sf.flow))
        fallback_source = background_source(sf.source_node, sf.flow) if matched_edge is None else "Source not recorded"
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
    illustrative_count = 0
    zero_count = 0
    missing_prov_count = 0
    for e in diagram.edges:
        dt = e.data_type or "estimated"
        dtype_counts[dt] = dtype_counts.get(dt, 0) + 1
        if any(tok in (e.source or "").lower() for tok in ("illustrative", "placeholder", "hypothetical")):
            illustrative_count += 1
        if abs(float(e.amount)) <= 1e-18 and not e.formula:
            zero_count += 1
        if not e.source or not e.data_type:
            missing_prov_count += 1
    provenance_summary = {"edge_count": len(diagram.edges), "counts": dtype_counts}

    data_quality_register = {
        "measured": dtype_counts.get("measured", 0),
        "database_or_calculated": dtype_counts.get("calculated", 0),
        "estimated": dtype_counts.get("estimated", 0),
        "generic": dtype_counts.get("generic", 0),
        "illustrative_assumptions": illustrative_count + (len(high_assumptions) if diagram.project.data_status == "synthetic" else 0),
        "zero_or_missing_flows": zero_count + len(res.solution.uncharacterized_flows),
        "missing_provenance_edges": missing_prov_count,
    }

    box_sum = sum(float(b.impact) for b in res.contributions.by_box)
    reconciliation = {
        "box_sum": round(box_sum, 6),
        "total_impact": round(total, 6),
        "delta": round(float(getattr(res, "reconciliation_delta", abs(box_sum - total))), 8),
        "reconciled": bool(getattr(res, "reconciled", True)),
    }

    goal_scope_summary = {
        "intended_application": diagram.project.intended_application or "Internal screening & process LCA",
        "audience": diagram.project.intended_audience or "Engineering & sustainability analysts",
        "functional_unit": f"{fu.amount:g} {fu.unit}",
        "boundary_scope": scope_label,
        "grid_region": grid_label,
        "electricity_accounting": diagram.project.electricity_accounting or ("market_based" if grid_label == "renewable" else "location_based"),
        "method": method_label,
        "comparative_assertion": bool(diagram.project.comparative_assertion),
    }

    # Audit formulas: Grid electricity, Freight tkm, and Solar PV lifetime intensity (when PV parameters exist)
    formula_audit: list[dict[str, Any]] = []
    bg_lci = load_background_lci()
    grid_map = load_grid_factors()
    grid_info = grid_map.get(diagram.project.grid_region or "")
    elec_flows = [f for f in res.contributions.by_flow if f.flow == "electricity_grid" and f.scaled_amount > 0]
    if elec_flows:
        ef = elec_flows[0]
        elec_sources = {f.source_node for f in elec_flows}
        # The technosphere `electricity_grid` edge itself carries 0 impact; the solved grid
        # impact lives on the auto-LCI emission rows leaving those electricity source node(s).
        grid_lci_impact = sum(
            float(f.impact)
            for f in res.contributions.by_flow
            if f.source_node in elec_sources and f.kind == "emission"
        )
        if grid_lci_impact == 0.0:
            grid_lci_impact = float(ef.impact)
        bg_elec = next((r for r in bg_lci.get("electricity_grid", []) if r.emission_flow == "co2_fossil"), None)
        if diagram.project.custom_grid_co2_per_mwh is not None:
            g_factor_kg_per_mwh: Optional[float] = float(diagram.project.custom_grid_co2_per_mwh)
            g_src = diagram.project.custom_grid_source or "Custom electricity emission factor"
            g_label = f"{grid_label} (custom)"
        else:
            g_factor_kg_per_mwh = float(grid_info.co2_per_mwh) if grid_info else (float(bg_elec.factor) if bg_elec else None)
            g_src = (
                grid_info.source
                if (grid_info and grid_info.source)
                else (bg_elec.source if bg_elec and bg_elec.source else "data/starter/background_lci.csv")
            )
            g_label = grid_label
        total_kwh = sum(
            float(f.scaled_amount) * 1000.0 if f.unit.lower() == "mwh" else float(f.scaled_amount)
            for f in elec_flows
        )
        if g_factor_kg_per_mwh is not None:
            formula_audit.append(
                {
                    "label": "Grid Electricity CO2e",
                    "formula": f"{total_kwh:g} kWh × {(g_factor_kg_per_mwh / 1000.0):.4f} kg CO2/kWh = {(total_kwh * g_factor_kg_per_mwh / 1000.0):.4g} kg CO2 (direct; {grid_lci_impact:.4g} {unit} total grid LCI)",
                    "source": f"{g_label} ({g_src})",
                }
            )

    freight_flows = [f for f in res.contributions.by_flow if f.flow == "freight_transport" and f.scaled_amount > 0]
    if freight_flows:
        ff = freight_flows[0]
        freight_sources = {f.source_node for f in freight_flows}
        freight_lci_impact = sum(
            float(f.impact)
            for f in res.contributions.by_flow
            if f.source_node in freight_sources and f.kind == "emission"
        )
        if freight_lci_impact == 0.0:
            freight_lci_impact = float(ff.impact)
        bg_freight = next((r for r in bg_lci.get("freight_transport", []) if r.emission_flow == "co2_fossil"), None)
        if bg_freight is not None:
            formula_audit.append(
                {
                    "label": "Freight Transport Emissions",
                    "formula": f"{ff.scaled_amount:g} {ff.unit} × {float(bg_freight.factor):g} kg CO2/{bg_freight.flow_unit} = {(ff.scaled_amount * float(bg_freight.factor)):.4g} kg CO2 ({freight_lci_impact:.4g} {unit} solved)",
                    "source": bg_freight.source or "data/starter/background_lci.csv",
                }
            )

    param_map = {p.name: float(p.value) for p in diagram.parameters}
    if {"EFFICIENCY", "ACTIVE_AREA_FACTOR", "PERFORMANCE_RATIO", "IRRADIATION_KWH_M2_YR", "LIFETIME_YEARS"} <= set(param_map):
        try:
            pv_res = compute_pv_lifetime_generation(
                irradiation_kwh_m2_yr=param_map["IRRADIATION_KWH_M2_YR"],
                module_area_m2=float(fu.amount) if fu.unit.lower() == "m2" else 1.0,
                module_efficiency=param_map["EFFICIENCY"],
                active_area_factor=param_map["ACTIVE_AREA_FACTOR"],
                performance_ratio=param_map["PERFORMANCE_RATIO"],
                lifetime_years=param_map["LIFETIME_YEARS"],
                cradle_to_gate_gwp_kg_co2e=total if "co2" in unit.lower() else None,
            )
            formula_audit.append(
                {
                    "label": "PV Lifetime Generation & Manufacturing Intensity",
                    "formula": pv_res.formula_str,
                    "source": pv_res.boundary_note,
                }
            )
            detailed_points.append(
                f"PV Yield & Intensity: {pv_res.lifetime_kwh:,.1f} kWh/{fu.unit} over {pv_res.lifetime_years:g} yr"
                + (
                    f" → {pv_res.manufacturing_intensity_kg_co2e_per_kwh:.4e} kg CO2e/kWh ({pv_res.manufacturing_intensity_g_co2e_per_kwh:.2f} g CO2e/kWh, cradle-to-gate intensity)"
                    if pv_res.manufacturing_intensity_kg_co2e_per_kwh is not None
                    else ""
                )
            )
        except ValueError:
            pass

    limitations_register: list[str] = []
    if scope_label == "cradle-to-gate":
        limitations_register.append(
            "Cradle-to-gate boundary excludes downstream distribution, installation, use-phase maintenance, and end-of-life recycling unless switched to cradle-to-grave."
        )
    if data_quality_register["illustrative_assumptions"] > 0:
        limitations_register.append(
            "Contains illustrative/assumed parameter values; replace with site-specific measurements or supplier EPDs before external publication."
        )
    if res.solution.uncharacterized_flows:
        limitations_register.append(
            f"Uncharacterized flows in {method_label} score 0 ({', '.join(res.solution.uncharacterized_flows[:4])}); do not interpret 0 score as zero toxicity/impact."
        )
    if not diagram.project.comparative_assertion:
        limitations_register.append(
            "Not third-party critically reviewed under ISO 14040/14044; verify functional unit, boundary, allocation, and LCIA method before comparing against other studies."
        )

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
        "goal_scope_summary": goal_scope_summary,
        "reconciliation": reconciliation,
        "data_quality_register": data_quality_register,
        "formula_audit": formula_audit,
        "limitations_register": limitations_register,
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
