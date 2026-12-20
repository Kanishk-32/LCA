"""Independent cross-check of EcoLens matrix, allocation, credit, loop, templates, and Monte Carlo math.

Verifies EcoLens (`run_lca`, `solve_lca`, `run_montecarlo`) against:
1. Closed-form analytical values & independent NumPy matrix solves (no `ecolens.engine` calls).
2. `bw2calc` (`bw2calc.LCA` + `bw_processing.create_datapackage`) whenever `bw2calc` is installed.
3. All six shipped case-study templates across all 24 LCIA methods (`crosscheck_templates.py`).
4. Seeded sparse random networks (`N = 50, 200, 1000` with loops, allocation, credits) with timings.
5. High-N (N = 20,000) Monte Carlo closed-form moments/quantiles (SE-based bounds) + 2-exchange
   `bw2calc(..., use_distributions=True)` statistical agreement.

How to read this table:
- `EcoLens`: Total impact solved by `ecolens.engine`.
- `Reference`: Closed-form analytical value or independent NumPy matrix solve.
- `Brightway`: `bw2calc.LCA` solve (Cases 3a–3c build single-output datasets using pre-computed
  allocation factors; MC Case 6a compares closed-form SE bounds -> `n/a (no Brightway equivalent)`;
  MC Case 6b runs live `bw2calc.LCA(..., use_distributions=True)`).
- `RelDiff` / `Tol`: Maximum relative difference (or sample mean relative error for MC) vs tolerance.

Usage:
    python scripts/crosscheck_brightway.py [--require-brightway] [--include-large] [--write-markdown PATH]
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import math
import os
from pathlib import Path
import sys
import time
from typing import Optional

import numpy as np

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from ecolens.engine import run_lca, run_montecarlo
from ecolens.models import EdgeUncertainty, ImpactMethod, ProjectDiagram
from scripts.crosscheck_templates import (
    _bw_pkg_versions,
    run_large_random_benchmarks,
    run_template_crosschecks,
)

try:
    import bw2calc  # type: ignore
    import bw_processing  # type: ignore

    _HAS_BRIGHTWAY = True
except ImportError:
    bw2calc = None
    bw_processing = None
    _HAS_BRIGHTWAY = False


@dataclass
class CrosscheckRow:
    case_id: str
    case: str
    ecolens_value: float
    reference_value: float
    bw2calc_value: Optional[float]
    bw2calc_note: str
    rel_diff: float
    tolerance: float
    passed: bool
    unit: str
    timing_note: str = ""
    mc_note: str = ""


def gwp_method() -> ImpactMethod:
    return ImpactMethod(
        id="ef31_climate_change",
        name="EF v3.1 Climate Change",
        category="climate_change",
        unit="kg CO2e",
        factors={"co2_fossil": 1.0, "ch4_fossil": 29.8, "n2o": 273.0},
        factor_units={"co2_fossil": "kg", "ch4_fossil": "kg", "n2o": "kg"},
    )


def _solve_brightway_if_available(
    t_indices: list[tuple[int, int]],
    t_data: np.ndarray,
    t_flip: np.ndarray,
    b_indices: list[tuple[int, int]],
    b_data: np.ndarray,
    c_indices: list[tuple[int, int]],
    c_data: np.ndarray,
    demand: dict[int, float],
) -> Optional[float]:
    if not _HAS_BRIGHTWAY:
        return None
    dp = bw_processing.create_datapackage()
    dp.add_persistent_vector(
        matrix="technosphere_matrix",
        indices_array=np.array(t_indices, dtype=bw_processing.INDICES_DTYPE),
        data_array=t_data.astype(float),
        flip_array=t_flip.astype(bool),
    )
    dp.add_persistent_vector(
        matrix="biosphere_matrix",
        indices_array=np.array(b_indices, dtype=bw_processing.INDICES_DTYPE),
        data_array=b_data.astype(float),
    )
    dp.add_persistent_vector(
        matrix="characterization_matrix",
        indices_array=np.array(c_indices, dtype=bw_processing.INDICES_DTYPE),
        data_array=c_data.astype(float),
    )
    lca = bw2calc.LCA(demand=demand, data_objs=[dp])
    lca.lci()
    lca.lcia()
    return float(lca.score)


def build_reference_diagrams(method: Optional[ImpactMethod] = None) -> dict[str, ProjectDiagram]:
    """Return canonical deterministic ProjectDiagram fixtures shared with openLCA export."""
    m = method or gwp_method()
    urea_chain = ProjectDiagram.model_validate(
        {
            "project": {"name": "Bench 1 - Urea Chain", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": m.id},
            "nodes": [
                {"id": "grid", "type": "source", "name": "Grid Electricity", "stage": "cradle", "reference_amount": 1.0, "reference_unit": "kWh"},
                {"id": "ammonia", "type": "process", "name": "Ammonia Synthesis", "stage": "gate", "reference_amount": 1.0, "reference_unit": "kg"},
                {"id": "urea", "type": "process", "name": "Urea Synthesis", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Granular Urea", "stage": "gate"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "grid", "to": "ammonia", "flow": "electricity_mv", "kind": "energy", "amount": 1.2, "unit": "kWh"},
                {"from": "grid", "to": "urea", "flow": "electricity_mv", "kind": "energy", "amount": 0.4, "unit": "kWh"},
                {"from": "grid", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 0.55, "unit": "kg"},
                {"from": "ammonia", "to": "urea", "flow": "ammonia_liq", "kind": "material", "amount": 0.58, "unit": "kg"},
                {"from": "ammonia", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 1.60, "unit": "kg"},
                {"from": "ammonia", "to": "env", "flow": "n2o", "kind": "emission", "amount": 0.002, "unit": "kg"},
                {"from": "urea", "to": "prod", "flow": "urea_granular", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "urea", "to": "env", "flow": "ch4_fossil", "kind": "emission", "amount": 0.01, "unit": "kg"},
            ],
        }
    )
    recycle_loop = ProjectDiagram.model_validate(
        {
            "project": {"name": "Bench 2 - Carbamate Recycle Loop", "functional_unit": {"node": "prod", "amount": 70.0, "unit": "t"}, "method": m.id},
            "nodes": [
                {"id": "reactor", "type": "process", "name": "Reactor"},
                {"id": "stripper", "type": "process", "name": "Stripper"},
                {"id": "condenser", "type": "process", "name": "Condenser"},
                {"id": "prod", "type": "product", "name": "Urea"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "reactor", "to": "stripper", "flow": "melt", "kind": "material", "amount": 100.0, "unit": "t"},
                {"from": "stripper", "to": "prod", "flow": "urea", "kind": "material", "amount": 70.0, "unit": "t"},
                {"from": "stripper", "to": "condenser", "flow": "nh3_rec", "kind": "material", "amount": 30.0, "unit": "t"},
                {"from": "condenser", "to": "reactor", "flow": "carbamate", "kind": "material", "amount": 30.0, "unit": "t"},
                {"from": "reactor", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 700.0, "unit": "kg"},
            ],
        }
    )

    def _refinery(alloc_method: str) -> ProjectDiagram:
        if alloc_method == "energy":
            edges = [
                {"from": "refinery", "to": "prod_a", "flow": "diesel", "kind": "energy", "amount": 4300.0, "unit": "MJ"},
                {"from": "refinery", "to": "prod_b", "flow": "naphtha", "kind": "energy", "amount": 2200.0, "unit": "MJ"},
                {"from": "refinery", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 325.0, "unit": "kg"},
            ]
            fu = {"node": "prod_a", "amount": 4300.0, "unit": "MJ"}
        else:
            edges = [
                {"from": "refinery", "to": "prod_a", "flow": "diesel", "kind": "material", "amount": 100.0, "unit": "kg", "economic_value": 2.0},
                {"from": "refinery", "to": "prod_b", "flow": "naphtha", "kind": "material", "amount": 50.0, "unit": "kg", "economic_value": 1.0},
                {"from": "refinery", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 300.0, "unit": "kg"},
            ]
            fu = {"node": "prod_a", "amount": 100.0, "unit": "kg"}
        return ProjectDiagram.model_validate(
            {
                "project": {"name": f"Bench 3 - Refinery ({alloc_method})", "functional_unit": fu, "method": m.id},
                "nodes": [
                    {"id": "refinery", "type": "process", "name": "Refinery", "allocation_method": alloc_method},
                    {"id": "prod_a", "type": "product", "name": "Diesel"},
                    {"id": "prod_b", "type": "product", "name": "Naphtha"},
                    {"id": "env", "type": "environment", "name": "Env"},
                ],
                "edges": edges,
            }
        )

    avoided_credit = ProjectDiagram.model_validate(
        {
            "project": {"name": "Bench 4 - Substitution Credit", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": m.id},
            "nodes": [
                {"id": "virgin", "type": "source", "name": "Virgin Metal", "stage": "cradle"},
                {"id": "recycler", "type": "process", "name": "Secondary Recovery", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Recycled Ingot", "stage": "gate"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "virgin", "to": "recycler", "flow": "raw_metal", "kind": "material", "amount": 0.85, "unit": "kg", "avoided": True},
                {"from": "virgin", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 10.0, "unit": "kg"},
                {"from": "recycler", "to": "prod", "flow": "recycled_ingot", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "recycler", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 1.5, "unit": "kg"},
            ],
        }
    )

    units_scopes = ProjectDiagram.model_validate(
        {
            "project": {"name": "Bench 5 - Mixed Units & Scopes", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "t"}, "method": m.id},
            "nodes": [
                {"id": "raw", "type": "source", "name": "Raw Material", "stage": "cradle"},
                {"id": "grid", "type": "source", "name": "Electricity Grid", "stage": "cradle", "reference_amount": 1.0, "reference_unit": "kWh"},
                {"id": "plant", "type": "process", "name": "Manufacturing Plant", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Finished Part", "stage": "gate"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "raw", "to": "plant", "flow": "feedstock", "kind": "material", "amount": 0.5, "unit": "t"},
                {"from": "raw", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 200.0, "unit": "kg"},
                {"from": "grid", "to": "plant", "flow": "electricity_grid", "kind": "energy", "amount": 2500.0, "unit": "Wh"},
                {"from": "grid", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 0.8, "unit": "kg"},
                {"from": "plant", "to": "prod", "flow": "part", "kind": "material", "amount": 1000.0, "unit": "kg"},
                {"from": "plant", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 0.15, "unit": "t"},
            ],
        }
    )

    return {
        "urea_chain": urea_chain,
        "carbamate_loop": recycle_loop,
        "refinery_mass": _refinery("mass"),
        "refinery_energy": _refinery("energy"),
        "refinery_economic": _refinery("economic"),
        "avoided_credit": avoided_credit,
        "units_scopes": units_scopes,
    }


def _case_urea_chain(method: ImpactMethod, diag: ProjectDiagram) -> CrosscheckRow:
    eco = run_lca(diag, method).solution.total_impact
    A_ref = np.array([[1.0, -1.2, -0.4], [0.0, 1.0, -0.58], [0.0, 0.0, 1.0]], dtype=float)
    B_ref = np.array([[0.55, 1.60, 0.0], [0.0, 0.0, 0.01], [0.0, 0.002, 0.0]], dtype=float)
    c_vec = np.array([1.0, 29.8, 273.0], dtype=float)
    f_vec = np.array([0.0, 0.0, 1.0], dtype=float)
    ref = float(c_vec @ (B_ref @ np.linalg.solve(A_ref, f_vec)))
    assert abs(ref - 2.14548) < 1e-12

    bw_val = _solve_brightway_if_available(
        t_indices=[(0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2)],
        t_data=np.array([1.0, 1.0, 1.0, 1.2, 0.4, 0.58]),
        t_flip=np.array([False, False, False, True, True, True]),
        b_indices=[(10, 0), (10, 1), (11, 2), (12, 1)],
        b_data=np.array([0.55, 1.60, 0.01, 0.002]),
        c_indices=[(10, 10), (11, 11), (12, 12)],
        c_data=np.array([1.0, 29.8, 273.0]),
        demand={2: 1.0},
    )
    diff = abs(eco - ref) / max(abs(ref), 1e-12)
    bw_diff = 0.0 if bw_val is None else abs(eco - bw_val) / max(abs(bw_val), 1e-12)
    note = "bw2calc.LCA" if bw_val is not None else "(not installed)"
    return CrosscheckRow("urea_chain", "1. Urea supply chain", eco, ref, bw_val, note, max(diff, bw_diff), 1e-6, max(diff, bw_diff) < 1e-6, "kg CO2e")


def _case_recycle_loop(method: ImpactMethod, diag: ProjectDiagram) -> CrosscheckRow:
    eco = run_lca(diag, method).solution.total_impact
    A_ref = np.array([[100.0, -100.0, 0.0], [0.0, 100.0, -30.0], [-30.0, 0.0, 30.0]], dtype=float)
    B_ref = np.array([[700.0, 0.0, 0.0]], dtype=float)
    f_vec = np.array([0.0, 70.0, 0.0], dtype=float)
    ref = float((B_ref @ np.linalg.solve(A_ref, f_vec)).item())

    bw_val = _solve_brightway_if_available(
        t_indices=[(0, 0), (1, 1), (2, 2), (0, 1), (1, 2), (2, 0)],
        t_data=np.array([100.0, 100.0, 30.0, 100.0, 30.0, 30.0]),
        t_flip=np.array([False, False, False, True, True, True]),
        b_indices=[(10, 0)],
        b_data=np.array([700.0]),
        c_indices=[(10, 10)],
        c_data=np.array([1.0]),
        demand={1: 70.0},
    )
    diff = abs(eco - ref) / max(abs(ref), 1e-12)
    bw_diff = 0.0 if bw_val is None else abs(eco - bw_val) / max(abs(bw_val), 1e-12)
    note = "bw2calc.LCA" if bw_val is not None else "(not installed)"
    return CrosscheckRow("carbamate_loop", "2. Carbamate recycle loop", eco, ref, bw_val, note, max(diff, bw_diff), 1e-6, max(diff, bw_diff) < 1e-6, "kg CO2e")


def _case_refinery_allocation(
    method: ImpactMethod,
    diag_a: ProjectDiagram,
    case_id: str,
    label: str,
    expected_a: float,
    alloc_share_a: float,
    total_em: float,
    fu_amount_a: float,
    fu_amount_b: float,
) -> CrosscheckRow:
    eco_a = run_lca(diag_a, method).solution.total_impact
    diag_b = diag_a.model_copy(deep=True)
    diag_b.project.functional_unit.node = "prod_b"
    diag_b.project.functional_unit.amount = fu_amount_b
    eco_b = run_lca(diag_b, method).solution.total_impact

    bw_val = _solve_brightway_if_available(
        t_indices=[(0, 0)],
        t_data=np.array([fu_amount_a]),
        t_flip=np.array([False]),
        b_indices=[(10, 0)],
        b_data=np.array([total_em * alloc_share_a]),
        c_indices=[(10, 10)],
        c_data=np.array([1.0]),
        demand={0: fu_amount_a},
    )
    conservation_err = abs((eco_a + eco_b) - total_em) / total_em
    diff = abs(eco_a - expected_a) / max(abs(expected_a), 1e-12)
    bw_diff = 0.0 if bw_val is None else abs(eco_a - bw_val) / max(abs(bw_val), 1e-12)
    err = max(diff, conservation_err, bw_diff)
    note = "Brightway with pre-computed allocation factors" if bw_val is not None else "(not installed)"
    return CrosscheckRow(case_id, label, eco_a, expected_a, bw_val, note, err, 1e-6, err < 1e-6, "kg CO2e")


def _case_avoided_credit(method: ImpactMethod, diag: ProjectDiagram) -> CrosscheckRow:
    sol = run_lca(diag, method).solution
    eco = sol.total_impact
    A_ref = np.array([[0.85, 0.85], [0.0, 1.0]], dtype=float)
    B_ref = np.array([[10.0, 1.5]], dtype=float)
    ref = float((B_ref @ np.linalg.solve(A_ref, np.array([0.0, 1.0]))).item())

    bw_val = _solve_brightway_if_available(
        t_indices=[(0, 0), (1, 1), (0, 1)],
        t_data=np.array([0.85, 1.0, -0.85]),
        t_flip=np.array([False, False, True]),
        b_indices=[(10, 0), (10, 1)],
        b_data=np.array([10.0, 1.5]),
        c_indices=[(10, 10)],
        c_data=np.array([1.0]),
        demand={1: 1.0},
    )
    diff = abs(eco - ref) / max(abs(ref), 1e-12)
    bw_diff = 0.0 if bw_val is None else abs(eco - bw_val) / max(abs(bw_val), 1e-12)
    err = max(diff, bw_diff)
    credit_ok = "Virgin Metal" in sol.credited_steps and abs(sol.scaling_vector["virgin"] + 1.0) < 1e-9
    note = "bw2calc.LCA" if bw_val is not None else "(not installed)"
    return CrosscheckRow("avoided_credit", "4. Avoided substitution credit", eco, ref, bw_val, note, err, 1e-6, err < 1e-6 and credit_ok, "kg CO2e")


def _case_units_and_scopes(method: ImpactMethod, diag: ProjectDiagram) -> CrosscheckRow:
    res = run_lca(diag, method)
    scopes = res.scope_breakdown
    ref = 200.0 + 2.0 + 150.0
    scope_sum = (scopes.scope_1_impact + scopes.scope_2_impact + scopes.scope_3_impact) if scopes else 0.0

    bw_val = _solve_brightway_if_available(
        t_indices=[(0, 0), (1, 1), (2, 2), (0, 2), (1, 2)],
        t_data=np.array([1.0, 1.0, 1.0, 1.0, 2.5]),
        t_flip=np.array([False, False, False, True, True]),
        b_indices=[(10, 0), (10, 1), (10, 2)],
        b_data=np.array([200.0, 0.8, 150.0]),
        c_indices=[(10, 10)],
        c_data=np.array([1.0]),
        demand={2: 1.0},
    )
    diff = abs(res.solution.total_impact - ref) / ref
    scope_diff = abs(scope_sum - ref) / ref
    bw_diff = 0.0 if bw_val is None else abs(res.solution.total_impact - bw_val) / max(abs(bw_val), 1e-12)
    err = max(diff, scope_diff, bw_diff)
    note = "bw2calc.LCA" if bw_val is not None else "(not installed)"
    return CrosscheckRow("units_scopes", "5. SI units & Scope 1+2+3 sum", res.solution.total_impact, ref, bw_val, note, err, 1e-6, err < 1e-6, "kg CO2e")


def _with_mc_limit(n_iter: int, fn):
    prev = os.environ.get("ECOLENS_MC_MAX_ITERATIONS")
    os.environ["ECOLENS_MC_MAX_ITERATIONS"] = str(max(n_iter, 2000))
    try:
        return fn()
    finally:
        if prev is None:
            os.environ.pop("ECOLENS_MC_MAX_ITERATIONS", None)
        else:
            os.environ["ECOLENS_MC_MAX_ITERATIONS"] = prev


def _case_montecarlo_single_moments(method: ImpactMethod, n_iter: int = 20000, seed: int = 202612) -> CrosscheckRow:
    """Case 6a: N=20,000 lognormal validation against closed-form moments & 2.5/50/97.5 percentiles.

    Standard error formulas:
    - Mean tolerance:     4 * sigma / sqrt(N)
    - Std tolerance:      5 * sigma * sqrt((kurtosis - 1) / (4 * N))
    - Quantile Q_p tol:   5 * sqrt(p * (1 - p)) / (f_LN(Q_p) * sqrt(N))
    """
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Monte Carlo Analytical", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": method.id},
            "nodes": [
                {"id": "step", "type": "process", "name": "Single Step"},
                {"id": "prod", "type": "product", "name": "Product"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "step", "to": "prod", "flow": "product", "kind": "material", "amount": 1.0, "unit": "kg"},
                {
                    "from": "step",
                    "to": "env",
                    "flow": "co2_fossil",
                    "kind": "emission",
                    "amount": 100.0,
                    "unit": "kg",
                    "uncertainty": {"distribution": "lognormal", "sd_pct": 20.0},
                },
            ],
        }
    )
    t0 = time.perf_counter()
    mc1 = _with_mc_limit(n_iter, lambda: run_montecarlo(diag, method, iterations=n_iter, default_sd_pct=20.0, seed=seed))
    eco_t = time.perf_counter() - t0
    mc2 = _with_mc_limit(n_iter, lambda: run_montecarlo(diag, method, iterations=n_iter, default_sd_pct=20.0, seed=seed))

    det_exact = (mc1.mean == mc2.mean) and (mc1.std == mc2.std) and (mc1.p50 == mc2.p50)

    cv = 0.20
    mu_theo = 100.0
    sigma_theo = mu_theo * cv
    sigma_ln = math.sqrt(math.log(1.0 + cv * cv))
    mu_ln = math.log(mu_theo) - 0.5 * sigma_ln * sigma_ln

    se_mean = sigma_theo / math.sqrt(n_iter)
    tol_mean_rel = (4.0 * se_mean) / mu_theo

    # Lognormal kurtosis kappa = exp(4 s^2) + 2 exp(3 s^2) + 3 exp(2 s^2) - 3
    s2 = sigma_ln * sigma_ln
    kappa = math.exp(4 * s2) + 2 * math.exp(3 * s2) + 3 * math.exp(2 * s2) - 3.0
    se_std = sigma_theo * math.sqrt(max(kappa - 1.0, 1.0) / (4.0 * n_iter))

    # Closed-form quantiles and PDF densities
    z_map = {0.025: -1.959963984540054, 0.50: 0.0, 0.975: 1.959963984540054}

    def _q_check(p: float, obs: float) -> bool:
        z = z_map[p]
        q_theo = math.exp(mu_ln + sigma_ln * z)
        phi = math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)
        pdf_ln = phi / (q_theo * sigma_ln)
        se_q = math.sqrt(p * (1.0 - p)) / (pdf_ln * math.sqrt(n_iter))
        return abs(obs - q_theo) <= 5.0 * se_q

    mean_ok = abs(mc1.mean - mu_theo) <= 4.0 * se_mean
    std_ok = abs(mc1.std - sigma_theo) <= 5.0 * se_std
    q_ok = _q_check(0.025, mc1.p2_5) and _q_check(0.50, mc1.p50) and _q_check(0.975, mc1.p97_5)
    rel_err = abs(mc1.mean - mu_theo) / mu_theo

    return CrosscheckRow(
        "montecarlo_moments",
        f"6a. Monte Carlo moments (N={n_iter}, seed={seed})",
        mc1.mean,
        mu_theo,
        None,
        "n/a (no Brightway equivalent)",
        rel_err,
        tol_mean_rel,
        bool(det_exact and mean_ok and std_ok and q_ok and mc1.successful_runs == n_iter),
        "kg CO2e",
        timing_note=f"eco={eco_t:.2f}s",
        mc_note=f"std={mc1.std:.3f}/{sigma_theo:.2f}, p2.5={mc1.p2_5:.2f}, p50={mc1.p50:.2f}, p97.5={mc1.p97_5:.2f}",
    )


def _case_montecarlo_two_exchange_bw(method: ImpactMethod, n_iter: int = 5000, seed: int = 202612) -> CrosscheckRow:
    """Case 6b: Two-exchange lognormal product system vs bw2calc(use_distributions=True)."""
    ch4_amt = 40.0 / 29.8  # -> 40.0 kg CO2e mean, + 60.0 kg CO2 = 100.0 kg CO2e
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "MC Two-Exchange", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": method.id},
            "nodes": [
                {"id": "step", "type": "process", "name": "Plant"},
                {"id": "prod", "type": "product", "name": "Product"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "step", "to": "prod", "flow": "product", "kind": "material", "amount": 1.0, "unit": "kg"},
                {
                    "from": "step",
                    "to": "env",
                    "flow": "co2_fossil",
                    "kind": "emission",
                    "amount": 60.0,
                    "unit": "kg",
                    "uncertainty": {"distribution": "lognormal", "sd_pct": 15.0},
                },
                {
                    "from": "step",
                    "to": "env",
                    "flow": "ch4_fossil",
                    "kind": "emission",
                    "amount": ch4_amt,
                    "unit": "kg",
                    "uncertainty": {"distribution": "lognormal", "sd_pct": 25.0},
                },
            ],
        }
    )
    t0 = time.perf_counter()
    mc_eco = _with_mc_limit(n_iter, lambda: run_montecarlo(diag, method, iterations=n_iter, default_sd_pct=10.0, seed=seed))
    eco_t = time.perf_counter() - t0

    mu_theo = 100.0
    sigma_theo = math.sqrt((60.0 * 0.15) ** 2 + (40.0 * 0.25) ** 2)
    se_single = sigma_theo / math.sqrt(n_iter)
    se_two = sigma_theo * math.sqrt(2.0 / n_iter)
    tol_rel = (4.0 * se_two) / mu_theo

    bw_mean: Optional[float] = None
    bw_std: Optional[float] = None
    bw_t = 0.0
    if _HAS_BRIGHTWAY:
        def _ln(m: float, cv: float) -> tuple[float, float]:
            s = math.sqrt(math.log(1.0 + cv * cv))
            return math.log(m) - 0.5 * s * s, s

        m1, s1 = _ln(60.0, 0.15)
        m2, s2 = _ln(ch4_amt, 0.25)
        dp = bw_processing.create_datapackage(seed=seed)
        dp.add_persistent_vector(
            matrix="technosphere_matrix",
            indices_array=np.array([(0, 0)], dtype=bw_processing.INDICES_DTYPE),
            data_array=np.array([1.0]),
            flip_array=np.array([False]),
        )
        dist = np.array(
            [
                (2, m1, s1, np.nan, np.nan, np.nan, False),
                (2, m2, s2, np.nan, np.nan, np.nan, False),
            ],
            dtype=bw_processing.UNCERTAINTY_DTYPE,
        )
        dp.add_persistent_vector(
            matrix="biosphere_matrix",
            indices_array=np.array([(10, 0), (11, 0)], dtype=bw_processing.INDICES_DTYPE),
            data_array=np.array([60.0, ch4_amt]),
            distributions_array=dist,
        )
        dp.add_persistent_vector(
            matrix="characterization_matrix",
            indices_array=np.array([(10, 10), (11, 11)], dtype=bw_processing.INDICES_DTYPE),
            data_array=np.array([1.0, 29.8]),
        )
        t1 = time.perf_counter()
        lca = bw2calc.LCA(demand={0: 1.0}, data_objs=[dp], use_distributions=True, seed_override=seed)
        lca.lci()
        lca.lcia()
        draws = [float(lca.score)]
        for _ in range(n_iter - 1):
            next(lca)
            draws.append(float(lca.score))
        bw_t = time.perf_counter() - t1
        arr = np.array(draws, dtype=float)
        bw_mean = float(np.mean(arr))
        bw_std = float(np.std(arr, ddof=1))

    mean_vs_theo = abs(mc_eco.mean - mu_theo) <= 4.0 * se_single
    diff_bw = abs(mc_eco.mean - bw_mean) / mu_theo if bw_mean is not None else abs(mc_eco.mean - mu_theo) / mu_theo
    bw_ok = True
    if bw_mean is not None and bw_std is not None:
        std_se_two = sigma_theo * math.sqrt(2.0 / (2.0 * n_iter))
        bw_ok = (abs(mc_eco.mean - bw_mean) <= 4.0 * se_two) and (abs(mc_eco.std - bw_std) <= 5.0 * std_se_two)

    note = "bw2calc.LCA(use_distributions=True)" if bw_mean is not None else "(not installed)"
    mc_note = f"std={mc_eco.std:.3f}" + (f" vs bw={bw_std:.3f}" if bw_std is not None else f" (theo={sigma_theo:.3f})")
    return CrosscheckRow(
        "montecarlo_two_exchange",
        f"6b. 2-exchange MC vs Brightway (N={n_iter}, seed={seed})",
        mc_eco.mean,
        mu_theo,
        bw_mean,
        note,
        diff_bw,
        tol_rel,
        bool(mean_vs_theo and bw_ok),
        "kg CO2e",
        timing_note=f"eco={eco_t:.2f}s" + (f", bw={bw_t:.2f}s" if bw_mean is not None else ""),
        mc_note=mc_note,
    )


def run_crosscheck_suite(include_large: bool = False) -> list[CrosscheckRow]:
    method = gwp_method()
    diags = build_reference_diagrams(method)
    rows: list[CrosscheckRow] = [
        _case_urea_chain(method, diags["urea_chain"]),
        _case_recycle_loop(method, diags["carbamate_loop"]),
        _case_refinery_allocation(method, diags["refinery_mass"], "refinery_mass", "3a. Refinery mass allocation", 200.0, 100.0 / 150.0, 300.0, 100.0, 50.0),
        _case_refinery_allocation(method, diags["refinery_energy"], "refinery_energy", "3b. Refinery energy allocation", 215.0, 4300.0 / 6500.0, 325.0, 4300.0, 2200.0),
        _case_refinery_allocation(method, diags["refinery_economic"], "refinery_economic", "3c. Refinery economic alloc.", 240.0, 200.0 / 250.0, 300.0, 100.0, 50.0),
        _case_avoided_credit(method, diags["avoided_credit"]),
        _case_units_and_scopes(method, diags["units_scopes"]),
        _case_montecarlo_single_moments(method),
        _case_montecarlo_two_exchange_bw(method),
    ]

    for tr in run_template_crosschecks():
        rows.append(
            CrosscheckRow(
                f"tmpl_{tr.template_id}",
                f"Template: {tr.template_id} ({tr.methods_checked} LCIA)",
                tr.ecolens_value,
                tr.brightway_value if tr.brightway_value is not None else tr.ecolens_value,
                tr.brightway_value,
                f"bw2calc ({tr.method_id} + {tr.methods_checked - 1} others)",
                tr.max_rel_diff,
                tr.tolerance,
                tr.passed,
                tr.unit,
                timing_note=f"eco={tr.ecolens_s:.3f}s, bw={tr.bw2calc_s:.3f}s",
            )
        )

    sizes = (50, 200, 1000) if include_large else (50, 200)
    for rr in run_large_random_benchmarks(sizes):
        rows.append(
            CrosscheckRow(
                f"rand_{rr.n_processes}",
                f"Random sparse N={rr.n_processes} (seed={rr.seed})",
                rr.ecolens_value,
                rr.numpy_value,
                rr.bw2calc_value,
                "bw2calc.LCA + NumPy",
                rr.rel_diff,
                rr.tolerance,
                rr.passed,
                "kg CO2e",
                timing_note=f"eco={rr.ecolens_s:.3f}s, np={rr.numpy_s:.4f}s, bw={rr.bw2calc_s:.3f}s",
            )
        )

    return rows


def format_markdown_table(rows: list[CrosscheckRow]) -> str:
    """Format cross-check verification rows + installed tool versions as Markdown."""
    vers = _bw_pkg_versions()
    ver_line = "Tested dependency versions: " + ", ".join(f"`{k}=={v}`" for k, v in vers.items()) + "."
    lines = [
        ver_line,
        "",
        "| Case | EcoLens | Reference | Brightway | Method / Notes | RelDiff | Tol | Wall-Clock Timing | Status | Unit |",
        "|---|---:|---:|---:|---|---:|---:|---|---|---|",
    ]
    for r in rows:
        bw_str = f"{r.bw2calc_value:.6g}" if r.bw2calc_value is not None else "n/a"
        note_parts = [r.bw2calc_note]
        if r.mc_note:
            note_parts.append(r.mc_note)
        notes = "; ".join(note_parts)
        lines.append(
            f"| {r.case} | {r.ecolens_value:.6g} | {r.reference_value:.6g} | {bw_str} | {notes} | {r.rel_diff:.2e} | {r.tolerance:.2e} | {r.timing_note or '-'} | {'PASS' if r.passed else 'FAIL'} | {r.unit} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-check EcoLens solver against reference & bw2calc.")
    parser.add_argument("--require-brightway", action="store_true", help="Fail if bw2calc / bw_processing are missing.")
    parser.add_argument("--include-large", action="store_true", help="Include 1,000-process sparse benchmark.")
    parser.add_argument("--markdown", action="store_true", help="Print Markdown table format.")
    parser.add_argument("--write-markdown", type=Path, default=None, help="Write Markdown table to PATH.")
    args = parser.parse_args(argv)
    if args.require_brightway and not _HAS_BRIGHTWAY:
        print("ERROR: --require-brightway passed, but bw2calc / bw_processing are not installed.", file=sys.stderr)
        return 2

    rows = run_crosscheck_suite(include_large=args.include_large)
    if args.write_markdown is not None:
        args.write_markdown.parent.mkdir(parents=True, exist_ok=True)
        mode_note = "bw2calc + analytical/NumPy" if _HAS_BRIGHTWAY else "analytical/NumPy reference"
        header = (
            "# EcoLens Cross-Check Benchmark Results\n\n"
            f"Generated automatically by `scripts/crosscheck_brightway.py` (`{mode_note}`). Do not edit by hand.\n\n"
        )
        args.write_markdown.write_text(header + format_markdown_table(rows), encoding="utf-8")
        print(f"Wrote benchmark table -> {args.write_markdown}")
    if args.markdown:
        print(format_markdown_table(rows), end="")
        return 0 if all(r.passed for r in rows) else 1

    vers = _bw_pkg_versions()
    print("=== EcoLens Cross-Tool & Reference Verification ===")
    print("Packages:", ", ".join(f"{k}={v}" for k, v in vers.items()))
    print(f"{'Case':<44} | {'EcoLens':>11} | {'Reference':>11} | {'Brightway':>27} | {'RelDiff':>9} | {'Tol':>8} | {'Status'}")
    print("-" * 136)
    all_passed = True
    for r in rows:
        if r.bw2calc_value is not None:
            bw_str = f"{r.bw2calc_value:.6g} ({'pre-alloc' if 'pre-computed' in r.bw2calc_note else 'bw2calc'})"
        elif r.bw2calc_note == "(not installed)":
            bw_str = "(not installed)"
        else:
            bw_str = r.bw2calc_note
        status = "PASS" if r.passed else "FAIL"
        all_passed = all_passed and r.passed
        print(f"{r.case:<44} | {r.ecolens_value:>11.6g} | {r.reference_value:>11.6g} | {bw_str:>27} | {r.rel_diff:>9.2e} | {r.tolerance:>8.2e} | {status}")
        if r.timing_note or r.mc_note:
            print(f"   {r.timing_note} {r.mc_note}".rstrip())
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
