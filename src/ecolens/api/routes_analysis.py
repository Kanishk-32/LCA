from __future__ import annotations

from typing import Any
import xml.etree.ElementTree as ET
import zipfile

from fastapi import APIRouter, HTTPException

from ecolens.api.schemas import (
    CsvExportRequest,
    FreightCalculationRequest,
    InfrastructureAmortizationRequest,
    MonteCarloRequest,
    ParameterImportRequest,
    ParameterImportResponse,
    PvGenerationRequest,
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
    FreightCalculationResult,
    MatrixBuildError,
    MonteCarloResult,
    ParameterFormulaError,
    PvGenerationResult,
    SensitivityResult,
    SolverError,
    compute_freight_emissions,
    compute_pv_lifetime_generation,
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


@router.post("/api/helpers/pv-generation", response_model=PvGenerationResult)
def api_pv_generation(request: PvGenerationRequest) -> PvGenerationResult:
    """Compute PV annual and lifetime electricity output and manufacturing carbon intensity."""
    try:
        return compute_pv_lifetime_generation(
            irradiation_kwh_m2_yr=request.irradiation_kwh_m2_yr,
            module_area_m2=request.module_area_m2,
            module_efficiency=request.module_efficiency,
            active_area_factor=request.active_area_factor,
            performance_ratio=request.performance_ratio,
            lifetime_years=request.lifetime_years,
            degradation_pct_per_yr=request.degradation_pct_per_yr,
            cradle_to_gate_gwp_kg_co2e=request.cradle_to_gate_gwp_kg_co2e,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/helpers/freight", response_model=FreightCalculationResult)
def api_freight_emissions(request: FreightCalculationRequest) -> FreightCalculationResult:
    """Compute freight emissions using tonne-km or vehicle-km basis with explicit route metadata."""
    basis = "vehicle_km" if request.basis == "vehicle_km" else "tonne_km"
    direction = request.direction if request.direction in {"inbound", "internal", "outbound"} else "outbound"
    try:
        return compute_freight_emissions(
            distance_km=request.distance_km,
            emission_factor=request.emission_factor,
            basis=basis,  # type: ignore[arg-type]
            mass_tonnes=request.mass_tonnes,
            mode=request.mode,
            direction=direction,  # type: ignore[arg-type]
            origin=request.origin,
            destination=request.destination,
            includes_packaging=request.includes_packaging,
            load_factor=request.load_factor,
            empty_return_factor=request.empty_return_factor,
            is_estimate=request.is_estimate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/report")
def api_generate_report(diagram: ProjectDiagram) -> dict[str, Any]:
    """Generate structured goal-and-scope report, math summary, missing factors, and ISO checklist."""
    return build_report_payload(diagram)
