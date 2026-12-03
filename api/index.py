from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

_SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from ecolens.data_io import (
    CalculateResponse,
    CompareRequest,
    TemplateEntry,
    data_notice_for_diagram,
    get_method,
    get_scope,
    get_template,
    load_flows,
    load_methods,
    load_processes,
    load_scopes,
    load_templates,
    load_units,
)
from ecolens.engine import MatrixBuildError, SolverError, run_lca
from ecolens.graph import ValidationReport, apply_boundary_scope, validate_diagram
from ecolens.models import ProjectDiagram
from ecolens.scenarios import ScenarioComparison, compare_scenarios

app = FastAPI(
    title="EcoLens API",
    version="0.1.0",
    description="Stateless Level 1 LCA calculation and validation API.",
)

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
    """Return starter processes, flows, units, or impact methods."""
    loaders = {
        "processes": load_processes,
        "flows": load_flows,
        "units": load_units,
        "methods": lambda: list(load_methods().values()),
        "scopes": load_scopes,
    }
    loader = loaders.get(kind)
    if loader is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown library kind '{kind}'. Choose processes, flows, units, methods, or scopes.",
        )
    try:
        return loader()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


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
        result = run_lca(scoped, method, all_methods=list(methods.values()))
    except (MatrixBuildError, SolverError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return CalculateResponse(
        validation=report,
        result=result,
        data_notice=data_notice_for_diagram(scoped),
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
        return compare_scenarios(scoped_base, scoped_alt, method)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (MatrixBuildError, SolverError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


_PUBLIC_DIR = Path(__file__).resolve().parent.parent / "public"
if _PUBLIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(_PUBLIC_DIR), html=True), name="static")
