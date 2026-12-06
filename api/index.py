from __future__ import annotations

import base64
import os
import sys
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field

_SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from ecolens.data_io import (
    CalculateResponse,
    CompareRequest,
    ImportActivityResult,
    TemplateEntry,
    data_notice_for_diagram,
    export_diagram_jsonld,
    export_results_csv,
    get_available_grid_regions,
    get_blueprint,
    get_grid_region,
    get_method,
    get_scope,
    get_template,
    load_blueprints,
    load_flows,
    load_grid_factors,
    load_methods,
    load_processes,
    load_scopes,
    load_templates,
    load_units,
    parse_tabular_activity_bytes,
)
from ecolens.databases import (
    DatabaseStore,
    DbProcessDetail,
    DbProcessSummary,
    ProcessToDiagramRequest,
    ProductSystemRequest,
    ProductSystemResult,
    build_provider_subdiagram,
    process_to_diagram,
    solve_database_process,
)
from ecolens.engine import (
    MatrixBuildError,
    MonteCarloResult,
    ParameterFormulaError,
    SensitivityResult,
    SolverError,
    run_lca,
    run_montecarlo,
    run_sensitivity,
)
from ecolens.explain import ExplainResult, MissingFactorsReport, explain_diagram, report_missing_factors
from ecolens.graph import ValidationReport, apply_boundary_scope, validate_diagram
from ecolens.models import ProjectDiagram
from ecolens.provenance import stamp_calculation
from ecolens.quality import (
    QualityAssessmentRequest,
    QualityAssessmentResponse,
    compute_pedigree_uncertainty,
    load_pedigree_matrix,
)
from ecolens.scenarios import ScenarioComparison, compare_scenarios

app = FastAPI(
    title="EcoLens API",
    version="0.1.0",
    description="Stateless Level 1 LCA calculation and validation API.",
)


@app.middleware("http")
async def _no_cache_static_assets(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if not path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response

_raw_origins = os.environ.get("ECOLENS_CORS_ORIGINS", "*")
_cors_origins = [origin.strip() for origin in _raw_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness check for local development and serverless deployment."""
    return {"status": "ok"}


@app.get("/api/library/{kind}")
def read_library(kind: str) -> Any:
    """Return starter processes, flows, units, impact methods, scopes, or grid regions."""
    loaders = {
        "processes": load_processes,
        "flows": load_flows,
        "units": load_units,
        "blueprints": load_blueprints,
        "methods": lambda: list(load_methods().values()),
        "scopes": load_scopes,
        "grid_regions": lambda: [
            {"region": g.region, "co2_per_mwh": g.co2_per_mwh, "source": g.source}
            for g in load_grid_factors().values()
        ],
    }
    loader = loaders.get(kind)
    if loader is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Unknown library kind '{kind}'. Choose processes, flows, units, "
                "blueprints, methods, scopes, or grid_regions."
            ),
        )
    try:
        return loader()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/blueprints", response_model=list[TemplateEntry])
def read_blueprints() -> list[TemplateEntry]:
    """Return generic lifecycle starting blueprints for any LCA use case."""
    return load_blueprints()


@app.get("/api/blueprints/{blueprint_id}", response_model=TemplateEntry)
def read_blueprint(blueprint_id: str) -> TemplateEntry:
    """Return a single generic starting blueprint by ID."""
    try:
        return get_blueprint(blueprint_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/templates", response_model=list[TemplateEntry])
def read_templates() -> list[TemplateEntry]:
    """Return available starter project templates."""
    return load_templates()


@app.get("/api/templates/{template_id}", response_model=TemplateEntry)
def read_template(template_id: str) -> TemplateEntry:
    """Return a single starter project template by ID."""
    try:
        return get_template(template_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _resolve_scoped_diagram(diagram: ProjectDiagram) -> ProjectDiagram:
    if not diagram.project.scope:
        return diagram
    scope = get_scope(diagram.project.scope)
    return apply_boundary_scope(diagram, set(scope.included_stages))


@app.post("/api/check", response_model=ValidationReport)
def check_diagram(diagram: ProjectDiagram) -> ValidationReport:
    """Validate structure, units, connectivity, and process mass balances."""
    try:
        scoped = _resolve_scoped_diagram(diagram)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    method = load_methods().get(scoped.project.method) if scoped.project.method else None
    return validate_diagram(scoped, method=method)


@app.post("/api/calculate", response_model=CalculateResponse)
def calculate_diagram(diagram: ProjectDiagram) -> CalculateResponse:
    """Validate a diagram and calculate total impact, box hotspots, and scaled flows."""
    try:
        scoped = _resolve_scoped_diagram(diagram)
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
        region = scoped.project.grid_region or get_grid_region()
        result = run_lca(
            scoped, method, all_methods=list(methods.values()), region=region
        )
    except (MatrixBuildError, SolverError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    grid_map = load_grid_factors()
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


@app.post("/api/compare", response_model=ScenarioComparison)
def compare(request: CompareRequest) -> ScenarioComparison:
    """Compare baseline and alternative diagrams using the baseline's impact method."""
    try:
        scoped_base = _resolve_scoped_diagram(request.baseline)
        scoped_alt = _resolve_scoped_diagram(request.alternative)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    base_report = validate_diagram(scoped_base)
    alt_report = validate_diagram(scoped_alt)
    if not base_report.valid or not alt_report.valid:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "One or both scenarios failed validation.",
                "baseline_validation": base_report.model_dump(),
                "alternative_validation": alt_report.model_dump(),
            },
        )

    if scoped_base.project.method != scoped_alt.project.method:
        raise HTTPException(
            status_code=422,
            detail="Both scenarios must use the same impact method for comparison.",
        )

    try:
        method = get_method(scoped_base.project.method)
        fallback_region = request.grid_region or get_grid_region()
        return compare_scenarios(scoped_base, scoped_alt, method, region=fallback_region)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (MatrixBuildError, SolverError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


_db_store: Optional[DatabaseStore] = None


def _get_db_store() -> DatabaseStore:
    """Return a lazily initialized singleton DatabaseStore."""
    global _db_store
    if _db_store is None:
        _db_store = DatabaseStore()
    return _db_store


@app.get("/api/databases")
def api_list_databases() -> dict[str, Any]:
    """List indexed LCA databases, .zolca status, and available process filters."""
    store = _get_db_store()
    dbs = store.list_databases()
    return {
        "databases": [db.model_dump() for db in dbs],
        "geographies": store.list_geographies(),
        "categories": store.list_categories(),
        "methods": [m.model_dump() for m in store.list_lcia_methods()],
    }


@app.get("/api/databases/processes", response_model=list[DbProcessSummary])
def api_search_database_processes(
    q: str = "",
    db_id: Optional[str] = None,
    geography: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 40,
    offset: int = 0,
) -> list[DbProcessSummary]:
    """Search indexed database unit processes with geography and category filters."""
    store = _get_db_store()
    return store.search_processes(
        q=q,
        db_id=db_id or None,
        geography=geography or None,
        category=category or None,
        limit=max(1, min(limit, 200)),
        offset=max(0, offset),
    )


@app.get("/api/databases/processes/{db_id}/{process_id}", response_model=DbProcessDetail)
def api_get_database_process(db_id: str, process_id: str) -> DbProcessDetail:
    """Return full exchanges and benchmarks for a single database unit process."""
    store = _get_db_store()
    try:
        return store.get_process(db_id, process_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/databases/methods")
def api_list_database_methods() -> list[dict[str, Any]]:
    """List indexed ecoinvent / openLCA JSON-LD LCIA methods and their categories."""
    store = _get_db_store()
    return [m.model_dump() for m in store.list_lcia_methods()]


@app.post("/api/databases/calculate", response_model=ProductSystemResult)
def api_calculate_database_process(request: ProductSystemRequest) -> ProductSystemResult:
    """Solve an openLCA-style recursive product system (A^-1 f, Bs, Cg) from indexed databases."""
    store = _get_db_store()
    try:
        return solve_database_process(store, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/databases/to-diagram", response_model=ProjectDiagram)
def api_database_process_to_diagram(request: ProcessToDiagramRequest) -> ProjectDiagram:
    """Convert a database unit process and its immediate upstream chain into an editable EcoLens ProjectDiagram."""
    store = _get_db_store()
    try:
        return process_to_diagram(store, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/databases/provider-subdiagram")
def api_database_provider_subdiagram(request: ProcessToDiagramRequest) -> dict[str, Any]:
    """Return a per-unit nested sub_diagram payload for linking a real DB provider onto a canvas node."""
    store = _get_db_store()
    try:
        return build_provider_subdiagram(store, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class SensitivityRequest(BaseModel):
    diagram: ProjectDiagram
    param_names: Optional[list[str]] = None
    steps: int = Field(default=7, ge=2, le=25)


class MonteCarloRequest(BaseModel):
    diagram: ProjectDiagram
    iterations: int = Field(default=250, ge=10, le=2000)
    default_sd_pct: float = Field(default=10.0, ge=0.0, le=200.0)
    seed: Optional[int] = None


class TabularImportRequest(BaseModel):
    filename: str = Field(..., min_length=1)
    content_base64: Optional[str] = None
    text: Optional[str] = None
    diagram: Optional[ProjectDiagram] = None


@app.post("/api/sensitivity", response_model=SensitivityResult)
def api_run_sensitivity(request: SensitivityRequest) -> SensitivityResult:
    """Evaluate one-at-a-time sensitivity across model parameters."""
    try:
        scoped = _resolve_scoped_diagram(request.diagram)
        methods = load_methods()
        method = methods[scoped.project.method]
        return run_sensitivity(
            scoped,
            method,
            all_methods=list(methods.values()),
            param_names=request.param_names,
            steps=request.steps,
            region=scoped.project.grid_region or get_grid_region(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (MatrixBuildError, SolverError, ParameterFormulaError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/montecarlo", response_model=MonteCarloResult)
def api_run_montecarlo(request: MonteCarloRequest) -> MonteCarloResult:
    """Run Monte Carlo stochastic uncertainty propagation on diagram flows."""
    try:
        scoped = _resolve_scoped_diagram(request.diagram)
        methods = load_methods()
        method = methods[scoped.project.method]
        return run_montecarlo(
            scoped,
            method,
            iterations=request.iterations,
            default_sd_pct=request.default_sd_pct,
            seed=request.seed,
            region=scoped.project.grid_region or get_grid_region(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (MatrixBuildError, SolverError, ParameterFormulaError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/import", response_model=ImportActivityResult)
def api_import_activity_table(request: TabularImportRequest) -> ImportActivityResult:
    """Parse a CSV or XLSX plant activity table and merge or build a ProjectDiagram."""
    if request.content_base64:
        try:
            raw_bytes = base64.b64decode(request.content_base64)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid base64 payload: {exc}") from exc
    elif request.text is not None:
        raw_bytes = request.text.encode("utf-8")
    else:
        raise HTTPException(status_code=422, detail="Provide either 'content_base64' or 'text'.")
    try:
        return parse_tabular_activity_bytes(
            request.filename,
            raw_bytes,
            existing_diagram=request.diagram,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/explain", response_model=ExplainResult)
def api_explain_diagram(diagram: ProjectDiagram) -> ExplainResult:
    """Return full A, B, C, f matrices, scaling vector s, and per-box impact derivation."""
    try:
        scoped = _resolve_scoped_diagram(diagram)
        methods = load_methods()
        method = methods[scoped.project.method]
        return explain_diagram(
            scoped,
            method,
            region=scoped.project.grid_region or get_grid_region(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (MatrixBuildError, SolverError, ParameterFormulaError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/missing-factors", response_model=MissingFactorsReport)
def api_missing_factors(diagram: ProjectDiagram) -> MissingFactorsReport:
    """Return completeness metrics and every biosphere flow lacking a characterization factor."""
    try:
        scoped = _resolve_scoped_diagram(diagram)
        methods = load_methods()
        method = methods[scoped.project.method]
        return report_missing_factors(
            scoped,
            method,
            region=scoped.project.grid_region or get_grid_region(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (MatrixBuildError, SolverError, ParameterFormulaError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/quality", response_model=QualityAssessmentResponse)
def api_assess_quality(request: QualityAssessmentRequest) -> QualityAssessmentResponse:
    """Evaluate 5-indicator DQI scores against the pedigree variance table CSV."""
    try:
        table = list(load_pedigree_matrix().values())
        results = [compute_pedigree_uncertainty(s) for s in request.scores]
        return QualityAssessmentResponse(results=results, pedigree_table=table)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/export/jsonld")
def api_export_jsonld(diagram: ProjectDiagram) -> dict[str, Any]:
    """Export an EcoLens ProjectDiagram as openLCA olca-schema JSON-LD."""
    return export_diagram_jsonld(diagram)


class CsvExportRequest(BaseModel):
    diagram: ProjectDiagram
    calculation: dict[str, Any]


@app.post("/api/export/csv")
def api_export_csv(request: CsvExportRequest) -> dict[str, str]:
    """Export solved LCA hotspots, scopes, inventory, and scaled flows as CSV."""
    slug = "".join(c.lower() if c.isalnum() else "_" for c in request.diagram.project.name).strip("_") or "ecolens"
    return {
        "filename": f"{slug}_results.csv",
        "csv": export_results_csv(request.diagram, request.calculation),
    }


@app.post("/api/report")
def api_generate_report(diagram: ProjectDiagram) -> dict[str, Any]:
    """Generate structured goal-and-scope report, math summary, missing factors, and ISO checklist."""
    calc_resp = calculate_diagram(diagram)
    scoped = _resolve_scoped_diagram(diagram)
    method = load_methods()[scoped.project.method]
    region = scoped.project.grid_region or get_grid_region()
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
            "detail": (
                f"{len(diagram.parameters)} model parameter(s) declared; Monte Carlo available."
            ),
        },
    ]
    return {
        "calculation": calc_resp.model_dump(),
        "missing_factors": missing.model_dump(),
        "interpretation_checklist": checklist,
    }


@app.get("/api/docs/glossary")
def api_get_glossary() -> list[dict[str, str]]:
    """Return LCA glossary terms parsed directly from docs/glossary.md."""
    glossary_path = Path(__file__).resolve().parent.parent / "docs" / "glossary.md"
    if not glossary_path.exists():
        return []
    entries: list[dict[str, str]] = []
    for raw_line in glossary_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line.startswith("|") or line.startswith("| Term") or line.startswith("|---"):
            continue
        cells = [c.strip().strip("*") for c in line.strip("|").split("|")]
        if len(cells) >= 3 and cells[0]:
            entries.append({"term": cells[0], "meaning": cells[1], "mapping": cells[2]})
    return entries


_PUBLIC_DIR = Path(__file__).resolve().parent.parent / "public"
if _PUBLIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(_PUBLIC_DIR), html=True), name="static")


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    root_dir = str(Path(__file__).resolve().parent.parent)
    uvicorn.run("api.index:app", host="127.0.0.1", port=port, reload=True, app_dir=root_dir)
