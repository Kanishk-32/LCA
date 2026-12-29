from __future__ import annotations

import base64
from typing import Any, Optional

from fastapi import HTTPException

from ecolens.api.schemas import CalculateResponse
from ecolens.data_io import (
    data_notice_for_diagram,
    get_available_grid_regions,
    get_grid_region,
    get_scope,
    load_grid_factors,
    load_methods,
)
from ecolens.engine import MatrixBuildError, SolverError, run_lca
from ecolens.explain import report_missing_factors
from ecolens.graph import apply_boundary_scope, validate_diagram
from ecolens.models import ImpactMethod, ProjectDiagram
from ecolens.provenance import stamp_calculation


def resolve_scoped_diagram(diagram: ProjectDiagram) -> ProjectDiagram:
    """Apply system boundary filtering when project.scope is configured."""
    if not diagram.project.scope:
        return diagram
    scope = get_scope(diagram.project.scope)
    return apply_boundary_scope(
        diagram, set(scope.included_stages), loop_closure=scope.loop_closure
    )


def resolve_method_and_region(
    diagram: ProjectDiagram,
) -> tuple[ProjectDiagram, ImpactMethod, list[ImpactMethod], str, dict[str, Any]]:
    """Scope diagram, resolve LCIA method & grid region, raising uniform HTTP errors."""
    try:
        scoped = resolve_scoped_diagram(diagram)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        methods = load_methods()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if scoped.project.method not in methods:
        available = ", ".join(sorted(methods.keys())) or "none"
        raise HTTPException(
            status_code=404,
            detail=f"Unknown impact method '{scoped.project.method}'. Available methods: {available}.",
        )
    method = methods[scoped.project.method]

    grid_map = load_grid_factors()
    if scoped.project.custom_grid_co2_per_mwh is not None:
        region = scoped.project.grid_region or "custom"
    else:
        region = scoped.project.grid_region or get_grid_region()
        if scoped.project.grid_region and grid_map and scoped.project.grid_region not in grid_map:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown grid region '{scoped.project.grid_region}'. Choose one of: {', '.join(sorted(grid_map))}.",
            )
    return scoped, method, list(methods.values()), region, grid_map


def decode_upload_bytes(content_base64: Optional[str], text: Optional[str]) -> bytes:
    """Decode uploaded CSV/XLSX bytes from either base64 or plain text fields."""
    if content_base64:
        try:
            return base64.b64decode(content_base64)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid base64 payload: {exc}") from exc
    if text is not None:
        return text.encode("utf-8")
    raise HTTPException(status_code=422, detail="Provide either 'content_base64' or 'text'.")


def _warning_code_for_message(message: str) -> str:
    """Derive a specific ValidationIssue code for an engine calculation warning."""
    lower = message.lower()
    if "reconciliation mismatch" in lower:
        return "reconciliation_mismatch"
    if "0 scaling factor" in lower:
        return "zero_scaling_factor"
    if "0.0 characterization factor" in lower:
        return "explicit_zero_cf"
    if "no characterization factor" in lower or "scored 0" in lower:
        return "zero_scored_factors"
    return "calculation_warning"


def execute_calculation(diagram: ProjectDiagram) -> CalculateResponse:
    """Run scoped validation, full LCA solve, multi-category scoring, and provenance stamp."""
    scoped, method, all_methods, region, grid_map = resolve_method_and_region(diagram)

    report = validate_diagram(scoped, method=method)
    if not report.valid:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Diagram validation failed. Fix errors before calculating.",
                "validation": report.model_dump(),
            },
        )

    try:
        result = run_lca(scoped, method, all_methods=all_methods, region=region)
    except (MatrixBuildError, SolverError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    from ecolens.graph.validation import ValidationIssue

    for warn_msg in result.warnings:
        report.issues.append(
            ValidationIssue(
                severity="warning",
                code=_warning_code_for_message(warn_msg),
                message=warn_msg,
            )
        )

    grid_source = (
        scoped.project.custom_grid_source
        or (f"Custom electricity factor ({scoped.project.custom_grid_co2_per_mwh:g} kg CO2/MWh)" if scoped.project.custom_grid_co2_per_mwh is not None else None)
        or (grid_map[region].source if region in grid_map else None)
    )
    stamp = stamp_calculation(
        scoped,
        method,
        grid_region=region,
        grid_source=grid_source,
    )

    return CalculateResponse(
        validation=report,
        result=result,
        data_notice=data_notice_for_diagram(scoped),
        grid_region=region,
        available_grid_regions=get_available_grid_regions(),
        stamp=stamp,
    )


def _clean_text(value: Optional[str]) -> str:
    return (value or "").strip()


def build_report_payload(diagram: ProjectDiagram) -> dict[str, Any]:
    """Build calculation, missing-factor completeness, ISO interpretation & compliance checks."""
    calc_resp = execute_calculation(diagram)
    scoped, method, _, region, _ = resolve_method_and_region(diagram)
    missing = report_missing_factors(scoped, method, region=region)
    top_boxes = calc_resp.result.contributions.by_box[:5]

    checklist = [
        {
            "id": "significant_issues",
            "title": "Significant issues identified",
            "status": bool(top_boxes),
            "detail": (
                f"Top hotspot: {top_boxes[0].node_name} ({top_boxes[0].share_pct:.1f}%)"
                if top_boxes
                else "No hotspots available."
            ),
        },
        {
            "id": "completeness",
            "title": "Characterization completeness",
            "status": missing.missing_count == 0,
            "detail": f"{missing.characterized_count}/{missing.total_biosphere_flows} biosphere flows characterized ({missing.completeness_pct}%).",
        },
        {
            "id": "consistency",
            "title": "Mass balance & validation checks",
            "status": not calc_resp.validation.warnings and calc_resp.validation.valid,
            "detail": (
                "All validation and mass-balance tolerances passed."
                if not calc_resp.validation.warnings
                else f"{len(calc_resp.validation.warnings)} balance/model warning(s) flagged."
            ),
        },
        {
            "id": "sensitivity_uncertainty",
            "title": "Sensitivity & uncertainty readiness",
            "status": bool(diagram.parameters) or any(e.uncertainty is not None for e in diagram.edges),
            "detail": f"{len(diagram.parameters)} model parameter(s) declared; Monte Carlo available.",
        },
    ]

    proj = diagram.project
    app_txt = _clean_text(proj.intended_application)
    reason_txt = _clean_text(proj.reasons_for_study)
    aud_txt = _clean_text(proj.intended_audience)
    cutoff_txt = _clean_text(proj.cut_off_criteria)
    review_txt = _clean_text(proj.critical_review_type)
    assume_txt = _clean_text(proj.assumptions_limitations)
    concl_txt = _clean_text(proj.conclusions_recommendations)

    goal_defined = bool(app_txt and reason_txt and aud_txt)
    review_ok = (not proj.comparative_assertion) or bool(review_txt and review_txt.lower() != "none")
    interp_ok = bool(assume_txt and concl_txt)

    iso_compliance = [
        {
            "id": "goal_and_scope",
            "title": "ISO 14040 Goal (What / Why / Whom)",
            "status": goal_defined,
            "detail": (
                f"Application: {app_txt} | Audience: {aud_txt}"
                if goal_defined
                else "Fill intended application, reasons, and audience in Project Settings → ISO 14040 Goal."
            ),
        },
        {
            "id": "cut_off_criteria",
            "title": "Cut-off criteria documented",
            "status": bool(cutoff_txt),
            "detail": cutoff_txt or "No cut-off rule stated yet.",
        },
        {
            "id": "critical_review",
            "title": "Comparative assertion & critical review",
            "status": review_ok,
            "detail": (
                f"Critical review: {review_txt or 'Not required (internal study)'}"
                if review_ok
                else "Public comparative assertion enabled without critical review!"
            ),
        },
        {
            "id": "interpretation_written",
            "title": "Limitations & conclusions recorded",
            "status": interp_ok,
            "detail": (
                "Assumptions/limitations and conclusions documented."
                if interp_ok
                else "Document study limitations and recommendations before reporting."
            ),
        },
    ]

    data_quality_counts: dict[str, int] = {"measured": 0, "calculated": 0, "estimated": 0, "generic": 0}
    illustrative_flows: list[str] = []
    for edge in scoped.edges:
        dt = edge.data_type or "estimated"
        data_quality_counts[dt] = data_quality_counts.get(dt, 0) + 1
        if any(tok in (edge.source or "").lower() for tok in ("illustrative", "placeholder", "hypothetical")):
            illustrative_flows.append(edge.flow)

    sol = calc_resp.result.solution
    fu = scoped.project.functional_unit
    stamp = calc_resp.stamp
    warnings_list = [i.message for i in calc_resp.validation.issues if i.severity in {"error", "warning"}]
    report_sections = [
        {"number": 1, "title": "Executive Summary", "summary": f"Total impact: {sol.total_impact:.4g} {sol.impact_unit} ({calc_resp.result.impact_per_unit:.4g} {sol.impact_unit}/{fu.unit}) under {sol.method_name}."},
        {"number": 2, "title": "Goal & Scope", "summary": f"Application: {app_txt or 'Screening LCA'}; Audience: {aud_txt or 'Internal analysts'}; Scope: {proj.scope or 'all active stages'}; Grid: {region}."},
        {"number": 3, "title": "Functional Unit & Reference Flow", "summary": f"{fu.amount:g} {fu.unit} from node '{fu.node}'."},
        {"number": 4, "title": "System Boundary & Process Diagram", "summary": f"{len(scoped.nodes)} node(s) and {len(scoped.edges)} flow(s); Cut-off: {cutoff_txt or 'Not specified'}."},
        {"number": 5, "title": "Data Sources & Quality Assessment", "summary": f"Edge provenance: {data_quality_counts['measured']} measured, {data_quality_counts['calculated']} calculated, {data_quality_counts['estimated']} estimated, {data_quality_counts['generic']} generic; Illustrative: {len(illustrative_flows)}."},
        {"number": 6, "title": "Life Cycle Inventory Tables", "summary": f"{len(sol.inventory)} tracked biosphere inventory flow(s) and {len(calc_resp.result.contributions.by_flow)} scaled process/biosphere flow(s)."},
        {"number": 7, "title": "Formulas & Calculation Examples", "summary": f"Matrix solve s = A⁻¹f, g = Bs, h = Cg with {len(diagram.parameters)} declared parameter(s); reconciliation delta = {calc_resp.result.reconciliation_delta:.4g}."},
        {"number": 8, "title": "Impact Assessment Method & Results", "summary": f"Primary method: {sol.method_name} ({sol.method_id}); {len(calc_resp.result.category_impacts)} total LCIA indicator(s) evaluated."},
        {"number": 9, "title": "Contribution & Hotspot Analysis", "summary": checklist[0]["detail"]},
        {"number": 10, "title": "Sensitivity & Uncertainty Analysis", "summary": checklist[3]["detail"]},
        {"number": 11, "title": "Validation Results & Unresolved Warnings", "summary": f"{len(warnings_list)} warning/error(s); {missing.missing_count} uncharacterized flow(s)."},
        {"number": 12, "title": "Limitations & Exclusions", "summary": assume_txt or "Document exclusions, proxies, and boundary gaps before external distribution."},
        {"number": 13, "title": "Conclusions & Improvement Opportunities", "summary": concl_txt or "Focus reductions on top process hotspot and manufacturing electricity mix."},
        {"number": 14, "title": "References & Dataset Versions", "summary": f"EcoLens v{stamp.engine_version if stamp else '2.2.0'} | Data {stamp.data_version if stamp else 'starter'} | Method source: {stamp.method_source if stamp else sol.method_name}."},
        {"number": 15, "title": "Traceable Calculation Appendix", "summary": f"Project SHA-256 {(stamp.project_hash[:12] if stamp else 'n/a')}; all inputs, units, sources, and scaled flows recorded."},
    ]

    return {
        "calculation": calc_resp.model_dump(),
        "missing_factors": missing.model_dump(),
        "interpretation_checklist": checklist,
        "iso_compliance": iso_compliance,
        "data_quality_counts": data_quality_counts,
        "illustrative_flows": illustrative_flows,
        "report_sections": report_sections,
    }
