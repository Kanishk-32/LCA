from __future__ import annotations

from typing import Any
import xml.etree.ElementTree as ET
import zipfile

from fastapi import APIRouter, HTTPException

from ecolens.api.schemas import (
    CsvExportRequest,
    InfrastructureAmortizationRequest,
    MonteCarloRequest,
    ParameterImportRequest,
    ParameterImportResponse,
    SensitivityRequest,
    TabularImportRequest,
)
from ecolens.api.services import build_report_payload, decode_upload_bytes, resolve_method_and_region
from ecolens.data_io import (
    ImportActivityResult,
    apply_parameter_rows,
    export_diagram_jsonld,
    export_results_csv,
    parse_tabular_activity_bytes,
    read_parameter_rows_bytes,
)
from ecolens.engine import (
    MatrixBuildError,
    MonteCarloResult,
    ParameterFormulaError,
    SensitivityResult,
    SolverError,
    run_montecarlo,
    run_sensitivity,
)
from ecolens.models import ProjectDiagram

router = APIRouter()


@router.post("/api/sensitivity", response_model=SensitivityResult)
def api_run_sensitivity(request: SensitivityRequest) -> SensitivityResult:
    """Evaluate one-at-a-time sensitivity across model parameters."""
    scoped, method, all_methods, region, _ = resolve_method_and_region(request.diagram)
    try:
        return run_sensitivity(
            scoped,
            method,
            all_methods=all_methods,
            param_names=request.param_names,
            steps=request.steps,
            region=region,
        )
    except (MatrixBuildError, SolverError, ParameterFormulaError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/montecarlo", response_model=MonteCarloResult)
def api_run_montecarlo(request: MonteCarloRequest) -> MonteCarloResult:
    """Run Monte Carlo stochastic uncertainty propagation on diagram flows."""
    scoped, method, _, region, _ = resolve_method_and_region(request.diagram)
    try:
        return run_montecarlo(
            scoped,
            method,
            iterations=request.iterations,
            default_sd_pct=request.default_sd_pct,
            seed=request.seed,
            region=region,
        )
    except (MatrixBuildError, SolverError, ParameterFormulaError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/import", response_model=ImportActivityResult)
def api_import_activity_table(request: TabularImportRequest) -> ImportActivityResult:
    """Parse a CSV or XLSX plant activity table and merge or build a ProjectDiagram."""
    raw_bytes = decode_upload_bytes(request.content_base64, request.text)
    try:
        return parse_tabular_activity_bytes(
            request.filename,
            raw_bytes,
            existing_diagram=request.diagram,
        )
    except (ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/import/parameters", response_model=ParameterImportResponse)
def api_import_parameters(request: ParameterImportRequest) -> ParameterImportResponse:
    """Apply CSV/XLSX parameter values to a diagram and return the updated project."""
    raw_bytes = decode_upload_bytes(request.content_base64, request.text)
    try:
        rows = read_parameter_rows_bytes(request.filename, raw_bytes)
    except (ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    existing = {p.name for p in request.diagram.parameters}
    incoming = {row.name for row in rows}
    try:
        diagram, warnings = apply_parameter_rows(request.diagram, rows)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return ParameterImportResponse(
        diagram=diagram,
        parameters_read=len(rows),
        parameters_updated=len(existing & incoming),
        parameters_added=len(incoming - existing),
        warnings=warnings,
    )


@router.post("/api/export/jsonld")
def api_export_jsonld(diagram: ProjectDiagram) -> dict[str, Any]:
    """Export an EcoLens ProjectDiagram as openLCA olca-schema JSON-LD."""
    return export_diagram_jsonld(diagram)


@router.post("/api/export/csv")
def api_export_csv(request: CsvExportRequest) -> dict[str, str]:
    """Export solved LCA hotspots, scopes, inventory, and scaled flows as CSV."""
    slug = "".join(c.lower() if c.isalnum() else "_" for c in request.diagram.project.name).strip("_") or "ecolens"
    return {
        "filename": f"{slug}_results.csv",
        "csv": export_results_csv(request.diagram, request.calculation),
    }


@router.post("/api/helpers/infrastructure-amortization")
def api_infrastructure_amortization(request: InfrastructureAmortizationRequest) -> dict[str, Any]:
    """Compute amortized capital facility demand per unit of product output (ISO LCI capital allocation)."""
    total_output = request.annual_production * request.lifetime_years
    amortized = request.facilities / total_output
    return {
        "amortized_per_unit": amortized,
        "total_lifetime_output": total_output,
        "production_unit": request.production_unit,
        "formula_note": (
            f"{request.facilities:g} facility / ({request.annual_production:g} {request.production_unit}/yr * "
            f"{request.lifetime_years:g} yr) = {amortized:.4e} facility/{request.production_unit}"
        ),
    }


@router.post("/api/report")
def api_generate_report(diagram: ProjectDiagram) -> dict[str, Any]:
    """Generate structured goal-and-scope report, math summary, missing factors, and ISO checklist."""
    return build_report_payload(diagram)
