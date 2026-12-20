from __future__ import annotations

import math
from typing import Optional

import numpy as np
from pydantic import BaseModel, Field

from ecolens.config import (
    default_mc_iterations,
    default_uncertainty_sd_pct,
    max_mc_iterations,
    min_mc_iterations,
)
from ecolens.engine.matrices import MatrixBuildError, build_matrices
from ecolens.engine.parameters import resolve_diagram_parameters
from ecolens.engine.solver import SolverError, solve_lca
from ecolens.graph import expand_sub_diagrams
from ecolens.models import Edge, EdgeUncertainty, ImpactMethod, ProjectDiagram


class HistogramBin(BaseModel):
    """Single frequency bin for Monte Carlo impact distribution."""

    start: float
    end: float
    count: int


class MonteCarloResult(BaseModel):
    """Summary percentiles and histogram from Monte Carlo LCA propagation."""

    method_id: str
    method_name: str
    impact_unit: str
    iterations: int
    successful_runs: int
    uncertain_edges: int
    deterministic_impact: float
    mean: float
    std: float
    cv_pct: float
    min: float
    p2_5: float = 0.0
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float
    p97_5: float = 0.0
    max: float
    histogram: list[HistogramBin] = Field(default_factory=list)


def _sample_edge_amount(
    edge: Edge,
    rng: np.random.Generator,
    default_sd_pct: float,
    use_default: bool,
) -> float:
    base = edge.amount
    if base <= 0.0:
        return base

    unc = edge.uncertainty
    if unc is None:
        if not use_default or default_sd_pct <= 0.0:
            return base
        dist = "lognormal"
        sd_pct = default_sd_pct
        lo = None
        hi = None
    else:
        if isinstance(unc, dict):
            unc = EdgeUncertainty.model_validate(unc)
        dist = unc.distribution
        sd_pct = unc.sd_pct if unc.sd_pct is not None else default_sd_pct
        lo = unc.min_amount
        hi = unc.max_amount

    if dist == "uniform":
        a = lo if lo is not None else max(0.0, base * (1.0 - sd_pct / 100.0))
        b = hi if hi is not None else base * (1.0 + sd_pct / 100.0)
        if b < a:
            a, b = b, a
        return float(rng.uniform(a, b))

    if dist == "triangular":
        a = lo if lo is not None else max(0.0, base * (1.0 - sd_pct / 100.0))
        b = hi if hi is not None else base * (1.0 + sd_pct / 100.0)
        if b <= a:
            return base
        mode = min(max(base, a), b)
        return float(rng.triangular(a, mode, b))

    if dist == "normal":
        sigma = base * (sd_pct / 100.0)
        if sigma <= 0.0:
            return base
        return max(0.0, float(rng.normal(base, sigma)))

    # Default: lognormal with mean approximately equal to base
    rel_cv = max(0.0, sd_pct / 100.0)
    if rel_cv <= 0.0:
        return base
    sigma_ln = math.sqrt(math.log(1.0 + rel_cv * rel_cv))
    mu_ln = math.log(base) - 0.5 * sigma_ln * sigma_ln
    return float(rng.lognormal(mu_ln, sigma_ln))


def run_montecarlo(
    diagram: ProjectDiagram,
    method: ImpactMethod,
    iterations: Optional[int] = None,
    default_sd_pct: Optional[float] = None,
    seed: Optional[int] = None,
    region: Optional[str] = None,
) -> MonteCarloResult:
    """Propagate flow uncertainty across N stochastic matrix solves (s = A^-1 f, g = Bs, h = Cg)."""
    if iterations is None:
        iterations = default_mc_iterations()
    if default_sd_pct is None:
        default_sd_pct = default_uncertainty_sd_pct()

    expanded = expand_sub_diagrams(diagram)
    resolved = resolve_diagram_parameters(expanded)
    base_matrices = build_matrices(resolved, method, region=region)
    base_sol = solve_lca(base_matrices)
    deterministic = base_sol.total_impact

    n_iter = max(min_mc_iterations(), min(iterations, max_mc_iterations()))
    has_explicit_unc = any(e.uncertainty is not None for e in resolved.edges)
    use_default = not has_explicit_unc
    uncertain_count = sum(
        1
        for e in resolved.edges
        if e.amount > 0.0 and (e.uncertainty is not None or (use_default and default_sd_pct > 0.0))
    )

    rng = np.random.default_rng(seed)
    samples: list[float] = []

    for _ in range(n_iter):
        sampled_edges = [
            e.model_copy(
                update={
                    "amount": _sample_edge_amount(e, rng, default_sd_pct, use_default),
                    "formula": None,
                }
            )
            for e in resolved.edges
        ]
        sampled_diag = resolved.model_copy(update={"edges": sampled_edges})
        try:
            mats = build_matrices(sampled_diag, method, region=region)
            sol = solve_lca(mats)
            samples.append(sol.total_impact)
        except (MatrixBuildError, SolverError):
            continue

    if not samples:
        raise SolverError("All Monte Carlo iterations failed during matrix build or solve.")

    arr = np.array(samples, dtype=float)
    mean_v = float(np.mean(arr))
    std_v = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
    cv_pct = (std_v / abs(mean_v) * 100.0) if abs(mean_v) > 1e-18 else 0.0

    counts, edges_arr = np.histogram(arr, bins=min(12, max(4, len(arr) // 10)))
    histogram = [
        HistogramBin(start=float(edges_arr[i]), end=float(edges_arr[i + 1]), count=int(counts[i]))
        for i in range(len(counts))
    ]

    return MonteCarloResult(
        method_id=method.id,
        method_name=method.name,
        impact_unit=method.unit,
        iterations=n_iter,
        successful_runs=len(samples),
        uncertain_edges=uncertain_count,
        deterministic_impact=deterministic,
        mean=mean_v,
        std=std_v,
        cv_pct=cv_pct,
        min=float(np.min(arr)),
        p2_5=float(np.percentile(arr, 2.5)),
        p5=float(np.percentile(arr, 5)),
        p25=float(np.percentile(arr, 25)),
        p50=float(np.percentile(arr, 50)),
        p75=float(np.percentile(arr, 75)),
        p95=float(np.percentile(arr, 95)),
        p97_5=float(np.percentile(arr, 97.5)),
        max=float(np.max(arr)),
        histogram=histogram,
    )
