from __future__ import annotations

from typing import Optional

from ecolens.agent.schemas import DataMode
from ecolens.api.schemas import CalculateResponse
from ecolens.api.services import execute_calculation, resolve_method_and_region
from ecolens.data_io import load_grid_factors, load_methods
from ecolens.databases import (
    DatabaseStore,
    DbProcessDetail,
    DbProcessSummary,
    ProcessToDiagramRequest,
    ProductSystemRequest,
    ProductSystemResult,
    build_provider_subdiagram,
    solve_database_process,
)
from ecolens.engine import MonteCarloResult, SensitivityResult, run_montecarlo, run_sensitivity
from ecolens.explain import MissingFactorsReport, report_missing_factors
from ecolens.graph import ValidationReport, validate_diagram
from ecolens.models import ProjectDiagram
from ecolens.quality import (
    DataQualityScore,
    QualityAssessmentResponse,
    compute_pedigree_uncertainty,
    load_pedigree_matrix,
)
from ecolens.scenarios import ScenarioComparison, compare_scenarios


class DatabaseDisabledError(PermissionError):
    """Raised if a database lookup is attempted while data_mode == 'no_database'."""


def validate_project(diagram: ProjectDiagram) -> ValidationReport:
    """Validate a ProjectDiagram against the selected LCIA method in-process."""
    methods = load_methods()
    method = methods.get(diagram.project.method)
    return validate_diagram(diagram, method=method)


def check_missing_factors(diagram: ProjectDiagram) -> MissingFactorsReport:
    """Run /api/missing-factors coverage check cleanly in-process."""
    scoped, method, _all_methods, region, _grid = resolve_method_and_region(diagram)
    return report_missing_factors(scoped, method, region=region)


def calculate_project(diagram: ProjectDiagram) -> CalculateResponse:
    """Validate and solve a ProjectDiagram through the existing calculation pipeline."""
    return execute_calculation(diagram)


def project_uncertainty(diagram: ProjectDiagram, iterations: int = 200, seed: int = 42) -> MonteCarloResult:
    """Run Monte Carlo uncertainty analysis cleanly in-process."""
    scoped, method, _all_methods, region, _grid = resolve_method_and_region(diagram)
    return run_montecarlo(scoped, method, iterations=iterations, seed=seed, region=region)


def project_sensitivity(
    diagram: ProjectDiagram,
    steps: int = 5,
    param_names: Optional[list[str]] = None,
) -> SensitivityResult:
    """Run one-at-a-time sensitivity sweeps across project parameters."""
    scoped, method, all_methods, region, _grid = resolve_method_and_region(diagram)
    return run_sensitivity(scoped, method, all_methods=all_methods, param_names=param_names, steps=steps, region=region)


def project_pedigree_quality(diagram: ProjectDiagram) -> QualityAssessmentResponse:
    """Assess pedigree/DQI uncertainty metrics for edges carrying optional DQI data."""
    scores: list[DataQualityScore] = []
    for edge in diagram.edges:
        dqi = getattr(edge.uncertainty, "dqi", None) if edge.uncertainty is not None else None
        if isinstance(dqi, DataQualityScore):
            scores.append(dqi.model_copy(update={"flow_label": edge.flow}))
        elif dqi is not None and hasattr(dqi, "model_dump"):
            scores.append(DataQualityScore(**dqi.model_dump(), flow_label=edge.flow))
    if not scores:
        scores.append(DataQualityScore(flow_label="model_default"))
    table = list(load_pedigree_matrix().values())
    results = [compute_pedigree_uncertainty(score) for score in scores]
    return QualityAssessmentResponse(results=results, pedigree_table=table)


def compare_project_scenarios(left: ProjectDiagram, right: ProjectDiagram) -> ScenarioComparison:
    """Compare two scenarios using EcoLens's existing deterministic comparator."""
    scoped_l, method_l, _m, region_l, _g = resolve_method_and_region(left)
    scoped_r, _m_r, _m2, _region_r, _g2 = resolve_method_and_region(right)
    return compare_scenarios(scoped_l, scoped_r, method_l, region=region_l)


def available_grid_regions() -> dict[str, float]:
    """Return known regional CO2 intensities (kg CO2/MWh) from starter grid_factors.csv."""
    return {k: g.co2_per_mwh for k, g in load_grid_factors().items()}


# --- Database wrappers (strictly blocked when data_mode == "no_database") ---


def _require_db_allowed(data_mode: DataMode) -> None:
    if data_mode == "no_database":
        raise DatabaseDisabledError(
            "Database access is disabled because session data_mode is 'no_database'."
        )


def search_db_processes(
    query: str,
    *,
    data_mode: DataMode = "hybrid",
    geography: Optional[str] = None,
    limit: int = 25,
    store: Optional[DatabaseStore] = None,
) -> list[DbProcessSummary]:
    """Search indexed LCA databases, strictly raising DatabaseDisabledError in no_database mode."""
    _require_db_allowed(data_mode)
    db_store = store or DatabaseStore()
    return db_store.search_processes(q=query, geography=geography, limit=limit)


def get_db_process(
    db_id: str,
    process_id: str,
    *,
    data_mode: DataMode = "hybrid",
    store: Optional[DatabaseStore] = None,
) -> DbProcessDetail:
    """Fetch full process exchanges from SQLite database store when DB mode is permitted."""
    _require_db_allowed(data_mode)
    db_store = store or DatabaseStore()
    return db_store.get_process(db_id, process_id)


def solve_db_reference(
    db_id: str,
    process_id: str,
    *,
    lcia_method_id: str,
    amount: float = 1.0,
    data_mode: DataMode = "hybrid",
    store: Optional[DatabaseStore] = None,
) -> ProductSystemResult:
    """Solve an openLCA recursive database product system for optional cross-checking."""
    _require_db_allowed(data_mode)
    db_store = store or DatabaseStore()
    return solve_database_process(
        db_store,
        ProductSystemRequest(
            db_id=db_id,
            process_id=process_id,
            amount=amount,
            lcia_method_id=lcia_method_id,
        ),
    )


def db_provider_subdiagram(
    db_id: str,
    process_id: str,
    *,
    data_mode: DataMode = "hybrid",
    store: Optional[DatabaseStore] = None,
) -> dict[str, object]:
    """Build a nested sub_diagram dict for a confirmed DB provider in hybrid mode."""
    _require_db_allowed(data_mode)
    db_store = store or DatabaseStore()
    return build_provider_subdiagram(db_store, ProcessToDiagramRequest(db_id=db_id, process_id=process_id))
