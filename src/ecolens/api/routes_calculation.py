from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ecolens.api.schemas import CalculateResponse, CompareRequest
from ecolens.api.services import execute_calculation, resolve_method_and_region, resolve_scoped_diagram
from ecolens.data_io import get_grid_region, get_method, load_methods
from ecolens.engine import MatrixBuildError, ParameterFormulaError, SolverError
from ecolens.explain import ExplainResult, MissingFactorsReport, explain_diagram, report_missing_factors
from ecolens.graph import ValidationReport, validate_diagram
from ecolens.models import ProjectDiagram
from ecolens.quality import (
    QualityAssessmentRequest,
    QualityAssessmentResponse,
    compute_pedigree_uncertainty,
    load_pedigree_matrix,
)
from ecolens.scenarios import ScenarioComparison, compare_scenarios

router = APIRouter()


@router.post("/api/check", response_model=ValidationReport)
def check_diagram(diagram: ProjectDiagram) -> ValidationReport:
    """Validate structure, units, connectivity, and process mass/energy balances."""
    try:
        scoped = resolve_scoped_diagram(diagram)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    method = load_methods().get(scoped.project.method) if scoped.project.method else None
    return validate_diagram(scoped, method=method)


@router.post("/api/calculate", response_model=CalculateResponse)
def calculate_diagram(diagram: ProjectDiagram) -> CalculateResponse:
    """Validate a diagram and calculate total impact, box hotspots, and scaled flows."""
    return execute_calculation(diagram)


@router.post("/api/compare", response_model=ScenarioComparison)
def compare(request: CompareRequest) -> ScenarioComparison:
    """Compare baseline and alternative diagrams using the baseline's impact method."""
    try:
        scoped_base = resolve_scoped_diagram(request.baseline)
        scoped_alt = resolve_scoped_diagram(request.alternative)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if scoped_base.project.method != scoped_alt.project.method:
        raise HTTPException(
            status_code=422,
            detail="Both scenarios must use the same impact method for comparison.",
        )

    try:
        method = get_method(scoped_base.project.method)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    base_report = validate_diagram(scoped_base, method=method)
    alt_report = validate_diagram(scoped_alt, method=method)
    if not base_report.valid or not alt_report.valid:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "One or both scenarios failed validation.",
                "baseline_validation": base_report.model_dump(),
                "alternative_validation": alt_report.model_dump(),
            },
        )

    try:
        fallback_region = request.grid_region or get_grid_region()
        return compare_scenarios(scoped_base, scoped_alt, method, region=fallback_region)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (MatrixBuildError, SolverError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/explain", response_model=ExplainResult)
def api_explain_diagram(diagram: ProjectDiagram) -> ExplainResult:
    """Return full A, B, C, f matrices, scaling vector s, and per-box impact derivation."""
    scoped, method, _, region, _ = resolve_method_and_region(diagram)
    try:
        return explain_diagram(scoped, method, region=region)
    except (MatrixBuildError, SolverError, ParameterFormulaError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/missing-factors", response_model=MissingFactorsReport)
def api_missing_factors(diagram: ProjectDiagram) -> MissingFactorsReport:
    """Return completeness metrics and every biosphere flow lacking a characterization factor."""
    scoped, method, _, region, _ = resolve_method_and_region(diagram)
    try:
        return report_missing_factors(scoped, method, region=region)
    except (MatrixBuildError, SolverError, ParameterFormulaError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/quality", response_model=QualityAssessmentResponse)
def api_assess_quality(request: QualityAssessmentRequest) -> QualityAssessmentResponse:
    """Evaluate 5-indicator DQI scores against the pedigree variance table CSV."""
    try:
        table = list(load_pedigree_matrix().values())
        results = [compute_pedigree_uncertainty(s) for s in request.scores]
        return QualityAssessmentResponse(results=results, pedigree_table=table)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
