"""Independent cross-check of EcoLens matrix, allocation, credit, loop, and Monte Carlo math.

Verifies EcoLens (`run_lca`, `solve_lca`, `run_montecarlo`) against:
1. Closed-form analytical values & an independent first-principles NumPy linear-algebra reference
   solver (built from explicit textbook exchanges without calling `ecolens.engine`).
2. `bw2calc` (`bw2calc.LCA` + `bw_processing.create_datapackage`) whenever `bw2calc` is installed.

How to read this table:
- `EcoLens`: Total impact solved by `ecolens.engine.run_lca` on the full `ProjectDiagram`.
- `Reference`: Closed-form analytical / independent NumPy matrix solution.
- `Brightway`:
  - Cases 1, 2, 4, 5: Independent sparse matrix solve inside `bw2calc.LCA`.
  - Cases 3a, 3b, 3c: Brightway with pre-computed allocation factors (single-output allocated
    dataset built in `bw2calc` using the analytical allocation factor, verifying post-allocation
    scaling arithmetic).
  - Case 6 (Monte Carlo): `n/a (no Brightway equivalent)` because `bw2calc` RNG draws differ from
    EcoLens's `numpy.random.default_rng` sampler; Case 6 checks convergence to the analytical mean.
  - `(not installed)`: Shown only when `bw2calc` / `bw_processing` are not installed.
- `RelDiff` / `Tol`: Maximum relative error against the analytical/Brightway reference vs threshold.

Usage:
    python scripts/crosscheck_brightway.py [--require-brightway]
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Optional

import numpy as np

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from ecolens.engine import run_lca, run_montecarlo
from ecolens.models import ImpactMethod, ProjectDiagram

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
    """Case 1: 3-stage Urea Chain (matches hand calc 2.14548 kg CO2e)."""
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
    """Case 2: Carbamate recycle loop requiring full A^-1 matrix inversion."""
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
    alloc_method: str,
    label: str,
    expected_a: float,
    alloc_share_a: float,
    total_em: float,
    fu_amount_a: float,
    fu_amount_b: float,
) -> CrosscheckRow:
    """Case 3: Refinery co-product allocation vs closed form + Brightway with pre-computed allocation factors."""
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
    """Case 4: Negative-scaling avoided virgin material substitution credit."""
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
    """Case 5: Mixed SI units (`Wh` vs `kWh`, `kg` vs `t`) & Scope 1+2+3 additivity."""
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
    ref_mean = 100.0
    rel = abs(mc.mean - ref_mean) / ref_mean
    stats_ok = mc.successful_runs == 1500 and mc.p5 < mc.p50 < mc.p95 and abs(mc.cv_pct - 20.0) < 2.5
    return CrosscheckRow(
        "montecarlo",
        "6. Monte Carlo (N=1500, CV=20%)",
        mc.mean,
        ref_mean,
        None,
        "n/a (no Brightway equivalent)",
        rel,
        0.02,
        rel < 0.02 and stats_ok,
        "kg CO2e",
    )


def run_crosscheck_suite() -> list[CrosscheckRow]:
    method = gwp_method()
    diags = build_reference_diagrams(method)
    return [
        _case_urea_chain(method, diags["urea_chain"]),
        _case_recycle_loop(method, diags["carbamate_loop"]),
        _case_refinery_allocation(method, diags["refinery_mass"], "refinery_mass", "mass", "3a. Refinery mass allocation", 200.0, 100.0 / 150.0, 300.0, 100.0, 50.0),
        _case_refinery_allocation(method, diags["refinery_energy"], "refinery_energy", "energy", "3b. Refinery energy allocation", 215.0, 4300.0 / 6500.0, 325.0, 4300.0, 2200.0),
        _case_refinery_allocation(method, diags["refinery_economic"], "refinery_economic", "economic", "3c. Refinery economic alloc.", 240.0, 200.0 / 250.0, 300.0, 100.0, 50.0),
        _case_avoided_credit(method, diags["avoided_credit"]),
        _case_units_and_scopes(method, diags["units_scopes"]),
        _case_montecarlo_statistics(method),
    ]


def format_markdown_table(rows: list[CrosscheckRow]) -> str:
    """Format cross-check verification rows as a Markdown table."""
    lines = [
        "| Case | EcoLens | Reference | Brightway | Brightway Method / Status | RelDiff | Tol | Status | Unit |",
        "|---|---:|---:|---:|---|---:|---:|---|---|",
    ]
    for r in rows:
        bw_str = f"{r.bw2calc_value:.6g}" if r.bw2calc_value is not None else "n/a"
        lines.append(
            f"| {r.case} | {r.ecolens_value:.6g} | {r.reference_value:.6g} | {bw_str} | {r.bw2calc_note} | {r.rel_diff:.2e} | {r.tolerance:.1e} | {'PASS' if r.passed else 'FAIL'} | {r.unit} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-check EcoLens solver against reference & bw2calc.")
    parser.add_argument(
        "--require-brightway",
        action="store_true",
        help="Fail if bw2calc / bw_processing are not installed in the active environment.",
    )
    parser.add_argument(
        "--markdown",
        action="store_true",
        help="Print Markdown table format instead of plain terminal columns.",
    )
    parser.add_argument(
        "--write-markdown",
        type=Path,
        default=None,
        help="Write the generated Markdown benchmark table to PATH.",
    )
    args = parser.parse_args(argv)
    if args.require_brightway and not _HAS_BRIGHTWAY:
        print("ERROR: --require-brightway passed, but bw2calc / bw_processing are not installed.", file=sys.stderr)
        return 2

    rows = run_crosscheck_suite()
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

    mode = "bw2calc + analytical/NumPy" if _HAS_BRIGHTWAY else "analytical/NumPy reference (bw2calc not installed)"
    print(f"=== EcoLens Cross-Tool & Reference Verification ({mode}) ===")
    print(f"{'Case':<32} | {'EcoLens':>10} | {'Reference':>10} | {'Brightway':>27} | {'RelDiff':>9} | {'Tol':>7} | {'Status'}")
    print("-" * 124)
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
        print(f"{r.case:<32} | {r.ecolens_value:>10.6g} | {r.reference_value:>10.6g} | {bw_str:>27} | {r.rel_diff:>9.2e} | {r.tolerance:>7.1e} | {status}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
