"""Independent cross-check of EcoLens matrix, allocation, credit, loop, and Monte Carlo math.

Verifies EcoLens (`run_lca`, `solve_lca`, `run_montecarlo`, `compute_ghg_scopes`) against:
1. Closed-form analytical values & an independent first-principles NumPy linear-algebra reference
   solver (using explicit sparse/dense textbook exchanges without calling `ecolens.engine`).
2. `bw2calc` (`bw2calc.LCA` + `bw_processing.create_datapackage`) whenever `bw2calc` is installed.

Covered systems (Section 6.1 verification suite):
- Urea supply chain (multi-tier DAG, IPCC/EF3.1 climate factors)
- Closed-loop carbamate recycle network (non-DAG cycle requiring matrix inversion)
- Multi-output co-product allocation (mass, energy, economic conservation & shares)
- Avoided-burden / substitution credit with negative scaling vector (`s < 0`)
- Physical unit conversion (`t`/`kg`, `MWh`/`Wh`/`kWh`) & Scope 1+2+3 additivity
- Monte Carlo lognormal propagation vs analytical distribution statistics

Usage:
    python scripts/crosscheck_brightway.py
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import math
from pathlib import Path
import sys
from typing import Optional

import numpy as np

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from ecolens.engine import run_lca, run_montecarlo
from ecolens.models import EdgeUncertainty, ImpactMethod, ProjectDiagram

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
    case: str
    ecolens_value: float
    reference_value: float
    bw2calc_value: Optional[float]
    rel_diff: float
    tolerance: float
    passed: bool
    unit: str


def _gwp_method() -> ImpactMethod:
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
    """Run identical LCA matrices through `bw2calc.LCA` when installed."""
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


def _case_urea_chain(method: ImpactMethod) -> CrosscheckRow:
    """Case 1: 3-stage Urea Chain (matches hand calc 2.14548 kg CO2e)."""
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Urea Chain", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": method.id},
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
    eco = run_lca(diag, method).solution.total_impact

    # Independent first-principles Leontief matrix solve (0:grid, 1:ammonia, 2:urea)
    A_ref = np.array(
        [
            [1.0, -1.2, -0.4],
            [0.0, 1.0, -0.58],
            [0.0, 0.0, 1.0],
        ],
        dtype=float,
    )
    B_ref = np.array(
        [
            [0.55, 1.60, 0.0],   # co2_fossil
            [0.0, 0.0, 0.01],    # ch4_fossil
            [0.0, 0.002, 0.0],   # n2o
        ],
        dtype=float,
    )
    c_vec = np.array([1.0, 29.8, 273.0], dtype=float)
    f_vec = np.array([0.0, 0.0, 1.0], dtype=float)
    ref = float(c_vec @ (B_ref @ np.linalg.solve(A_ref, f_vec)))

    # Hand calc: (1.2*0.58 + 0.4)*0.55 + 0.58*(1.60 + 0.002*273) + 0.01*29.8 = 2.14548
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
    bw_ok = True if bw_val is None else (abs(eco - bw_val) / max(abs(bw_val), 1e-12) < 1e-6)
    return CrosscheckRow("1. Urea supply chain", eco, ref, bw_val, diff, 1e-6, diff < 1e-6 and bw_ok, "kg CO2e")


def _case_recycle_loop(method: ImpactMethod) -> CrosscheckRow:
    """Case 2: Carbamate recycle loop requiring full A^-1 matrix inversion."""
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Recycle Loop", "functional_unit": {"node": "prod", "amount": 70.0, "unit": "t"}, "method": method.id},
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
    eco = run_lca(diag, method).solution.total_impact

    # 0:reactor, 1:stripper, 2:condenser (A[supplier, consumer] = -input)
    A_ref = np.array(
        [
            [100.0, -100.0, 0.0],
            [0.0, 100.0, -30.0],
            [-30.0, 0.0, 30.0],
        ],
        dtype=float,
    )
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
    bw_ok = True if bw_val is None else (abs(eco - bw_val) / max(abs(bw_val), 1e-12) < 1e-6)
    return CrosscheckRow("2. Carbamate recycle loop", eco, ref, bw_val, diff, 1e-6, diff < 1e-6 and bw_ok, "kg CO2e")


def _case_refinery_allocation(method: ImpactMethod, alloc_method: str, label: str, expected_a: float) -> CrosscheckRow:
    """Case 3: Refinery co-product allocation (diesel 100 kg = 4300 MJ = $200 vs naphtha 50 kg = 2200 MJ = $50)."""
    # Use energy/mass/economic-compatible co-products:
    # For energy allocation we pass MJ flows; for mass/economic we use kg with economic_value per unit.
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

    diag_a = ProjectDiagram.model_validate(
        {
            "project": {"name": f"Refinery {alloc_method}", "functional_unit": fu, "method": method.id},
            "nodes": [
                {"id": "refinery", "type": "process", "name": "Refinery", "allocation_method": alloc_method},
                {"id": "prod_a", "type": "product", "name": "Diesel"},
                {"id": "prod_b", "type": "product", "name": "Naphtha"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": edges,
        }
    )
    eco_a = run_lca(diag_a, method).solution.total_impact

    diag_b = diag_a.model_copy(deep=True)
    diag_b.project.functional_unit.node = "prod_b"
    diag_b.project.functional_unit.amount = 2200.0 if alloc_method == "energy" else 50.0
    eco_b = run_lca(diag_b, method).solution.total_impact

    total_em = 325.0 if alloc_method == "energy" else 300.0
    conservation_err = abs((eco_a + eco_b) - total_em) / total_em
    diff = abs(eco_a - expected_a) / max(abs(expected_a), 1e-12)
    return CrosscheckRow(label, eco_a, expected_a, None, max(diff, conservation_err), 1e-6, diff < 1e-6 and conservation_err < 1e-6, "kg CO2e")


def _case_avoided_credit(method: ImpactMethod) -> CrosscheckRow:
    """Case 4: Negative-scaling avoided virgin material substitution credit."""
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Substitution Credit", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": method.id},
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
    sol = run_lca(diag, method).solution
    eco = sol.total_impact
    # Negative off-diagonal with negated avoided entry: A = [[0.85, +0.85], [0, 1.0]], s = [-1.0, 1.0] -> -10 + 1.5 = -8.5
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
    bw_ok = True if bw_val is None else (abs(eco - bw_val) / max(abs(bw_val), 1e-12) < 1e-6)
    credit_ok = "Virgin Metal" in sol.credited_steps and abs(sol.scaling_vector["virgin"] + 1.0) < 1e-9
    return CrosscheckRow("4. Avoided substitution credit", eco, ref, bw_val, diff, 1e-6, diff < 1e-6 and bw_ok and credit_ok, "kg CO2e")


def _case_units_and_scopes(method: ImpactMethod) -> CrosscheckRow:
    """Case 5: Mixed SI units (`Wh` vs `kWh`, `kg` vs `t`) & Scope 1+2+3 additivity."""
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Mixed Units & Scopes", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "t"}, "method": method.id},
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
    res = run_lca(diag, method)
    scopes = res.scope_breakdown
    # 0.5 t raw = 1 * 200 = 200; 2500 Wh = 2.5 kWh * 0.8 = 2.0; 1000 kg = 1 t -> 0.15 t = 150 kg -> total = 352.0 kg CO2e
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
    bw_ok = True if bw_val is None else (abs(res.solution.total_impact - bw_val) / max(abs(bw_val), 1e-12) < 1e-6)
    return CrosscheckRow("5. SI units & Scope 1+2+3 sum", res.solution.total_impact, ref, bw_val, max(diff, scope_diff), 1e-6, diff < 1e-6 and scope_diff < 1e-6 and bw_ok, "kg CO2e")


def _case_montecarlo_statistics(method: ImpactMethod) -> CrosscheckRow:
    """Case 6: Lognormal Monte Carlo mean/variance convergence (N=1500, sd=20%)."""
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Monte Carlo Ref", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": method.id},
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
    mc = run_montecarlo(diag, method, iterations=1500, default_sd_pct=20.0, seed=1234)
    # Analytical lognormal expectation E[X] = 100.0, CV = 20%, median = 100 / sqrt(1 + 0.04) = 98.058
    ref_mean = 100.0
    rel = abs(mc.mean - ref_mean) / ref_mean
    # Analytical tolerance on 1500 draws of CV=20% -> ~3 sigma standard error ~ 3 * (0.20 / sqrt(1500)) ~= 1.55%
    stats_ok = mc.successful_runs == 1500 and mc.p5 < mc.p50 < mc.p95 and abs(mc.cv_pct - 20.0) < 2.5
    return CrosscheckRow("6. Monte Carlo (N=1500, CV=20%)", mc.mean, ref_mean, None, rel, 0.02, rel < 0.02 and stats_ok, "kg CO2e")


def run_crosscheck_suite() -> list[CrosscheckRow]:
    method = _gwp_method()
    return [
        _case_urea_chain(method),
        _case_recycle_loop(method),
        _case_refinery_allocation(method, "mass", "3a. Refinery mass allocation", 200.0),
        _case_refinery_allocation(method, "energy", "3b. Refinery energy allocation", 215.0),
        _case_refinery_allocation(method, "economic", "3c. Refinery economic alloc.", 240.0),
        _case_avoided_credit(method),
        _case_units_and_scopes(method),
        _case_montecarlo_statistics(method),
    ]


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-check EcoLens solver against reference & bw2calc.")
    parser.add_argument(
        "--require-brightway",
        action="store_true",
        help="Fail if bw2calc / bw_processing are not installed in the active environment.",
    )
    args = parser.parse_args(argv)
    if args.require_brightway and not _HAS_BRIGHTWAY:
        print("ERROR: --require-brightway passed, but bw2calc / bw_processing are not installed.", file=sys.stderr)
        return 2

    rows = run_crosscheck_suite()
    mode = "bw2calc + analytical/NumPy" if _HAS_BRIGHTWAY else "analytical/NumPy reference (bw2calc optional)"
    print(f"=== EcoLens Cross-Tool & Reference Verification ({mode}) ===")
    print(f"{'Case':<32} | {'EcoLens':>11} | {'Reference':>11} | {'Brightway':>11} | {'RelDiff':>10} | {'Status'}")
    print("-" * 98)
    all_passed = True
    for r in rows:
        bw_str = f"{r.bw2calc_value:>11.6g}" if r.bw2calc_value is not None else "    (not inst)"
        status = "PASS" if r.passed else "FAIL"
        all_passed = all_passed and r.passed
        print(f"{r.case:<32} | {r.ecolens_value:>11.6g} | {r.reference_value:>11.6g} | {bw_str} | {r.rel_diff:>10.2e} | {status}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
