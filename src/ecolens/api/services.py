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
    return apply_boundary_scope(diagram, set(scope.included_stages))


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
                code="zero_scored_factors",
                message=warn_msg,
            )
        )

    grid_source = grid_map[region].source if region in grid_map else None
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

    return {
        "calculation": calc_resp.model_dump(),
        "missing_factors": missing.model_dump(),
        "interpretation_checklist": checklist,
        "iso_compliance": iso_compliance,
    }
