"""Independent Brightway converter & benchmark suite for all templates and large sparse systems.

Converts any `ProjectDiagram` directly from raw graph exchanges, Pint physical units,
starter CSV tables (`background_lci.csv`, `grid_factors.csv`, `flows.csv`), and LCIA
methods into a `bw_processing` datapackage solved by `bw2calc.LCA` — without calling
`ecolens.engine` (`matrices.py` or `solver.py`) for the reference solution.

Also benchmarks seeded sparse random networks (N = 50, 200, 1,000 processes) containing
recycle loops, multi-output mass allocations, and negative-scaling avoided credits,
recording wall-clock timings for EcoLens, independent NumPy solve, and `bw2calc.LCA`.

Usage:
    python scripts/crosscheck_templates.py [--include-large]
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import sys
import time
from typing import Any, Optional

import numpy as np

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from ecolens.config import natural_gas_lhv_mj_per_m3
from ecolens.data_io import (
    get_template,
    load_background_lci,
    load_flow_densities,
    load_methods,
)
from ecolens.data_io.grid import (
    GridFactor,
    default_grid_factor,
    get_grid_region,
    grid_factor_for_region,
)
from ecolens.engine import run_lca
from ecolens.graph import is_waste_treatment_edge, parse_diagram
from ecolens.models import Edge, ImpactMethod, Node, ProjectDiagram
from ecolens.units import UnitError, are_compatible, convert, get_dimension_label

try:
    import bw2calc  # type: ignore
    import bw_processing  # type: ignore

    _HAS_BRIGHTWAY = True
except ImportError:
    bw2calc = None
    bw_processing = None
    _HAS_BRIGHTWAY = False


@dataclass
class TemplateCheckRow:
    template_id: str
    method_id: str
    methods_checked: int
    ecolens_value: float
    brightway_value: Optional[float]
    max_rel_diff: float
    tolerance: float
    ecolens_s: float
    bw2calc_s: float
    passed: bool
    unit: str
    note: str = ""


@dataclass
class RandomSystemRow:
    n_processes: int
    seed: int
    ecolens_value: float
    numpy_value: float
    bw2calc_value: Optional[float]
    rel_diff: float
    tolerance: float
    ecolens_s: float
    numpy_s: float
    bw2calc_s: float
    passed: bool


def _bw_pkg_versions() -> dict[str, str]:
    import importlib.metadata

    out: dict[str, str] = {}
    for pkg in ("bw2calc", "bw_processing", "bw2data", "matrix_utils", "numpy"):
        try:
            out[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            out[pkg] = "not installed"
    return out


def _alloc_shares_independent(node: Node, out_edges: list[Edge], densities: dict[str, float]) -> Optional[dict[int, float]]:
    if not out_edges:
        return None
    has_explicit = any(e.allocation_factor is not None for e in out_edges)
    if node.allocation_method == "none" and not has_explicit:
        return None
    if len(out_edges) == 1 and out_edges[0].allocation_factor is not None:
        return {id(out_edges[0]): float(out_edges[0].allocation_factor)}

    econ_unit = out_edges[0].unit if (
        node.allocation_method == "economic" and all(are_compatible(e.unit, out_edges[0].unit) for e in out_edges)
    ) else None

    def _w(edge: Edge) -> float:
        if edge.allocation_factor is not None:
            return max(0.0, float(edge.allocation_factor))
        if node.allocation_method == "economic":
            qty = convert(edge.amount, edge.unit, econ_unit) if econ_unit else edge.amount
            return max(0.0, qty * (edge.economic_value if edge.economic_value is not None else 1.0))
        if node.allocation_method == "energy":
            return max(0.0, convert(edge.amount, edge.unit, "MJ"))
        try:
            return max(0.0, convert(edge.amount, edge.unit, "kg"))
        except UnitError:
            dens = densities.get(edge.flow)
            if dens and are_compatible(edge.unit, "m3"):
                return max(0.0, convert(edge.amount, edge.unit, "m3") * dens)
            raise

    weights = [_w(e) for e in out_edges]
    total = sum(weights)
    if total <= 0.0:
        raise ValueError(f"Zero total allocation weight on {node.id}")
    return {id(e): w / total for e, w in zip(out_edges, weights)}


def diagram_to_brightway_arrays(
    diagram: ProjectDiagram,
    method: ImpactMethod,
) -> dict[str, Any]:
    """Independently compile a ProjectDiagram + CSV library inputs into Brightway arrays.

    Does NOT call `ecolens.engine` (`matrices.py` or `solver.py`).
    """
    parsed = parse_diagram(diagram)
    tech_nodes = parsed.technosphere_nodes
    node_idx = {n.id: i for i, n in enumerate(tech_nodes)}
    n = len(tech_nodes)
    densities = load_flow_densities()
    bg_lci = load_background_lci()

    supply_edges: list[Edge] = []
    waste_edges: list[Edge] = []
    waste_ids: set[int] = set()
    for e in parsed.technosphere_edges:
        if is_waste_treatment_edge(e, parsed.nodes_by_id):
            waste_edges.append(e)
            waste_ids.add(id(e))
        else:
            supply_edges.append(e)

    supply_out: dict[str, list[Edge]] = defaultdict(list)
    supply_in: dict[str, list[Edge]] = defaultdict(list)
    waste_in: dict[str, list[Edge]] = defaultdict(list)
    for e in supply_edges:
        supply_out[e.source_node].append(e)
        supply_in[e.target_node].append(e)
    for e in waste_edges:
        waste_in[e.target_node].append(e)

    proc_units: list[str] = []
    for node in tech_nodes:
        if node.reference_unit:
            proc_units.append(node.reference_unit)
        elif supply_out[node.id]:
            proc_units.append(supply_out[node.id][0].unit)
        elif waste_in[node.id]:
            proc_units.append(waste_in[node.id][0].unit)
        else:
            prod_in = [e for e in supply_in[node.id] if parsed.nodes_by_id.get(e.source_node) and parsed.nodes_by_id[e.source_node].type == "product"]
            if prod_in:
                proc_units.append(prod_in[0].unit)
            else:
                mat_in = [e for e in supply_in[node.id] if e.kind == "material"]
                proc_units.append((mat_in or supply_in[node.id])[0].unit)

    # Accumulate matrix A entries in textbook Leontief form: A[i,j]
    A_dense = np.zeros((n, n), dtype=float)
    alloc_by_node: dict[str, dict[int, float]] = {}

    for idx, node in enumerate(tech_nodes):
        outs = supply_out[node.id]
        shares = _alloc_shares_independent(node, outs, densities)
        if shares is not None:
            alloc_by_node[node.id] = shares

        if node.reference_amount is not None and shares is None:
            A_dense[idx, idx] = convert(node.reference_amount, node.reference_unit or proc_units[idx], proc_units[idx])

        if outs:
            if shares is not None:
                A_dense[idx, idx] = 1.0
                for e in outs:
                    if e.target_node in node_idx:
                        j = node_idx[e.target_node]
                        A_dense[idx, j] += (1.0 if e.avoided else -1.0) * shares[id(e)]
            elif all(are_compatible(e.unit, proc_units[idx]) for e in outs):
                if node.reference_amount is None:
                    A_dense[idx, idx] += sum(convert(e.amount, e.unit, proc_units[idx]) for e in outs)
                for e in outs:
                    if e.target_node in node_idx:
                        j = node_idx[e.target_node]
                        amt = convert(e.amount, e.unit, proc_units[idx])
                        A_dense[idx, j] += amt if e.avoided else -amt
            else:
                groups: dict[str, list[tuple[Edge, float]]] = defaultdict(list)
                for e in outs:
                    dim = get_dimension_label(e.unit)
                    u0 = groups[dim][0][0].unit if groups[dim] else e.unit
                    groups[dim].append((e, convert(e.amount, e.unit, u0)))
                diag_scale = A_dense[idx, idx] if node.reference_amount is not None else 1.0
                if node.reference_amount is None:
                    A_dense[idx, idx] = diag_scale
                active = {k: v for k, v in groups.items() if sum(a for _, a in v) > 0.0}
                if active:
                    gw = 1.0 / len(active)
                    for items in active.values():
                        gtot = sum(a for _, a in items)
                        for e, a in items:
                            if e.target_node in node_idx:
                                j = node_idx[e.target_node]
                                delta = diag_scale * gw * (a / gtot)
                                A_dense[idx, j] += delta if e.avoided else -delta
            continue

        w_in = waste_in[node.id]
        if w_in:
            for e in w_in:
                amt = convert(e.amount, e.unit, proc_units[idx])
                if node.reference_amount is None:
                    A_dense[idx, idx] += amt
                if e.source_node in node_idx:
                    j = node_idx[e.source_node]
                    A_dense[idx, j] += amt if e.avoided else -amt
            continue

        if node.reference_amount is None:
            s_in = supply_in[node.id]
            prod_in = [e for e in s_in if parsed.nodes_by_id.get(e.source_node) and parsed.nodes_by_id[e.source_node].type == "product"]
            refs = prod_in or [e for e in s_in if are_compatible(e.unit, proc_units[idx])]
            for e in refs:
                A_dense[idx, idx] += convert(e.amount, e.unit, proc_units[idx])

    # Build demand dictionary
    demand: dict[int, float] = {}
    fu = diagram.project.functional_unit
    if fu.node in node_idx:
        demand[node_idx[fu.node]] = convert(fu.amount, fu.unit, proc_units[node_idx[fu.node]])
    else:
        suppliers = [e for e in parsed.inputs_of(fu.node) if e.source_node in node_idx]
        shares_in = [(node_idx[e.source_node], convert(e.amount, e.unit, fu.unit)) for e in suppliers]
        tot_sup = sum(a for _, a in shares_in)
        if tot_sup == 0.0 and len(shares_in) == 1:
            si = shares_in[0][0]
            se = suppliers[0]
            sh = alloc_by_node.get(se.source_node)
            demand[si] = sh[id(se)] if sh is not None else convert(fu.amount, fu.unit, proc_units[si])
        else:
            for se, (si, sa) in zip(suppliers, shares_in):
                alloc_fu = fu.amount * (sa / tot_sup)
                sh = alloc_by_node.get(se.source_node)
                if sh is not None:
                    ratio = convert(alloc_fu, fu.unit, se.unit) / (se.amount or 1.0)
                    demand[si] = demand.get(si, 0.0) + ratio * sh[id(se)]
                else:
                    demand[si] = demand.get(si, 0.0) + convert(alloc_fu, fu.unit, proc_units[si])

    # Downstream propagation (product -> use/grave)
    visited: set[str] = set()
    queue: list[tuple[str, float, str]] = [(fu.node, fu.amount, fu.unit)]
    while queue:
        cid, camt, cunit = queue.pop(0)
        if cid in visited:
            continue
        visited.add(cid)
        out_t = [e for e in parsed.technosphere_outputs_of(cid) if e.target_node in node_idx and id(e) not in waste_ids]
        if not out_t:
            if cid != fu.node and cid in node_idx:
                ci = node_idx[cid]
                demand[ci] = demand.get(ci, 0.0) + convert(camt, cunit, proc_units[ci])
            continue
        tot_out = sum(convert(e.amount, e.unit, cunit) for e in out_t)
        for e in out_t:
            ea = convert(e.amount, e.unit, cunit)
            queue.append((e.target_node, (ea / tot_out) * camt if tot_out > 0 else camt / len(out_t), cunit))

    # Background emissions from starter CSVs for source nodes without explicit emissions
    if diagram.project.custom_grid_co2_per_mwh is not None:
        grid_region = diagram.project.grid_region or "custom"
        grid_factor = GridFactor(
            region=grid_region,
            co2_per_mwh=float(diagram.project.custom_grid_co2_per_mwh),
            source=diagram.project.custom_grid_source or "custom",
            data_type="measured",
        )
    else:
        grid_region = diagram.project.grid_region or get_grid_region()
        grid_factor = grid_factor_for_region(grid_region)
    baseline_grid = default_grid_factor()
    ng_lhv = natural_gas_lhv_mj_per_m3()

    bio_edges = list(parsed.biosphere_edges)
    for idx, node in enumerate(tech_nodes):
        if node.type != "source" or parsed.emissions_of(node.id):
            continue
        scale_adj = 1.0
        if node.reference_amount is not None:
            outs = supply_out.get(node.id, [])
            if outs and are_compatible(outs[0].unit, proc_units[idx]):
                tot = sum(convert(e.amount, e.unit, proc_units[idx]) for e in outs if are_compatible(e.unit, proc_units[idx]))
                if tot > 0.0 and A_dense[idx, idx] > 0.0:
                    scale_adj = float(A_dense[idx, idx] / tot)

        for e in supply_out.get(node.id, []):
            for bf in bg_lci.get(e.flow, []):
                try:
                    qty = convert(e.amount, e.unit, bf.flow_unit)
                except UnitError:
                    dens = densities.get(e.flow)
                    if dens and are_compatible(e.unit, "m3") and are_compatible(bf.flow_unit, "kg"):
                        qty = convert(convert(e.amount, e.unit, "m3") * dens, "kg", bf.flow_unit)
                    elif dens and are_compatible(e.unit, "kg") and are_compatible(bf.flow_unit, "m3"):
                        qty = convert(convert(e.amount, e.unit, "kg") / dens, "m3", bf.flow_unit)
                    elif e.flow in {"natural_gas", "sweetened_natural_gas"} and are_compatible(e.unit, "MJ") and are_compatible(bf.flow_unit, "m3"):
                        qty = convert(convert(e.amount, e.unit, "MJ") / ng_lhv, "m3", bf.flow_unit)
                    else:
                        raise
                if e.flow == "electricity_grid":
                    if bf.emission_flow == "co2_fossil":
                        amt = qty * grid_factor.co2_per_mwh * scale_adj
                    else:
                        rf = grid_factor.emission_factor_per_mwh(bf.emission_flow)
                        if rf is not None:
                            amt = qty * rf * scale_adj
                        else:
                            ratio = (grid_factor.co2_per_mwh / baseline_grid.co2_per_mwh) if baseline_grid.co2_per_mwh else 1.0
                            amt = qty * bf.factor * ratio * scale_adj
                else:
                    amt = qty * bf.factor * scale_adj
                if amt != 0.0:
                    bio_edges.append(
                        Edge.model_validate(
                            {"from": node.id, "to": "environment", "flow": bf.emission_flow, "kind": "emission", "amount": amt, "unit": bf.emission_unit}
                        )
                    )

    bio_flows: list[str] = []
    bio_units: list[str] = []
    bio_idx: dict[str, int] = {}
    for e in bio_edges:
        if e.flow not in bio_idx:
            bio_idx[e.flow] = len(bio_flows)
            bio_flows.append(e.flow)
            bio_units.append(method.get_factor_unit(e.flow) or e.unit)

    B_dense = np.zeros((len(bio_flows), n), dtype=float)
    for e in bio_edges:
        if e.source_node not in node_idx:
            continue
        r = bio_idx[e.flow]
        c = node_idx[e.source_node]
        amt = convert(e.amount, e.unit, bio_units[r])
        B_dense[r, c] += -amt if e.avoided else amt

    C_vec = np.array([method.get_factor(fid) for fid in bio_flows], dtype=float)

    # Convert dense matrices into Brightway sparse coordinate arrays
    # Brightway stores off-diagonals as positive entries with flip=True for negative inputs (`A[r, c] < 0`)
    t_rows, t_cols = np.nonzero(A_dense)
    t_indices = [(int(r), int(c)) for r, c in zip(t_rows, t_cols)]
    t_vals = A_dense[t_rows, t_cols]
    t_flip = np.array([False if r == c else True for r, c in t_indices], dtype=bool)
    t_data = np.array([v if r == c else -v for (r, c), v in zip(t_indices, t_vals)], dtype=float)

    b_rows, b_cols = np.nonzero(B_dense)
    b_indices = [(n + int(r), int(c)) for r, c in zip(b_rows, b_cols)]
    b_data = B_dense[b_rows, b_cols].astype(float)

    c_indices = [(n + r, n + r) for r in range(len(bio_flows)) if C_vec[r] != 0.0]
    c_data = np.array([C_vec[r] for r in range(len(bio_flows)) if C_vec[r] != 0.0], dtype=float)

    return {
        "A_dense": A_dense,
        "B_dense": B_dense,
        "C_vec": C_vec,
        "demand": demand,
        "t_indices": t_indices,
        "t_data": t_data,
        "t_flip": t_flip,
        "b_indices": b_indices,
        "b_data": b_data,
        "c_indices": c_indices,
        "c_data": c_data,
    }


def solve_arrays_with_brightway(arrs: dict[str, Any]) -> Optional[float]:
    if not _HAS_BRIGHTWAY:
        return None
    dp = bw_processing.create_datapackage()
    dp.add_persistent_vector(
        matrix="technosphere_matrix",
        indices_array=np.array(arrs["t_indices"], dtype=bw_processing.INDICES_DTYPE),
        data_array=arrs["t_data"],
        flip_array=arrs["t_flip"],
    )
    if arrs["b_indices"]:
        dp.add_persistent_vector(
            matrix="biosphere_matrix",
            indices_array=np.array(arrs["b_indices"], dtype=bw_processing.INDICES_DTYPE),
            data_array=arrs["b_data"],
        )
    else:
        dp.add_persistent_vector(
            matrix="biosphere_matrix",
            indices_array=np.array([(999999, 0)], dtype=bw_processing.INDICES_DTYPE),
            data_array=np.array([0.0]),
        )
    if arrs["c_indices"]:
        dp.add_persistent_vector(
            matrix="characterization_matrix",
            indices_array=np.array(arrs["c_indices"], dtype=bw_processing.INDICES_DTYPE),
            data_array=arrs["c_data"],
        )
    else:
        dp.add_persistent_vector(
            matrix="characterization_matrix",
            indices_array=np.array([(999999, 999999)], dtype=bw_processing.INDICES_DTYPE),
            data_array=np.array([0.0]),
        )
    lca = bw2calc.LCA(demand=arrs["demand"], data_objs=[dp])
    lca.lci()
    lca.lcia()
    return float(lca.score)


def run_template_crosschecks(tol: float = 1e-9) -> list[TemplateCheckRow]:
    """Compare EcoLens against Brightway across every shipped template and all 24 built-in LCIA methods."""
    methods = load_methods()
    rows: list[TemplateCheckRow] = []
    for path in sorted((_ROOT / "data" / "templates").glob("*.json")):
        tid = path.stem
        diag = get_template(tid).diagram
        primary_id = diag.project.method
        primary_method = methods[primary_id]

        t0 = time.perf_counter()
        eco_primary = run_lca(diag, primary_method, list(methods.values()))
        eco_t = time.perf_counter() - t0

        arrs = diagram_to_brightway_arrays(diag, primary_method)
        t1 = time.perf_counter()
        bw_primary = solve_arrays_with_brightway(arrs)
        bw_t = time.perf_counter() - t1

        # Also check every LCIA category returned by EcoLens (all 24 methods)
        max_rel = 0.0
        for mid, mobj in methods.items():
            eco_m = run_lca(diag, mobj).solution.total_impact
            m_arrs = diagram_to_brightway_arrays(diag, mobj)
            bw_m = solve_arrays_with_brightway(m_arrs)
            if bw_m is not None:
                rel = abs(eco_m - bw_m) / max(abs(bw_m), 1.0 if abs(bw_m) < 1e-12 else abs(bw_m))
                if abs(bw_m) <= 1e-12 and abs(eco_m) <= 1e-12:
                    rel = 0.0
                max_rel = max(max_rel, rel)

        eco_v = eco_primary.solution.total_impact
        if bw_primary is not None:
            p_rel = 0.0 if (abs(eco_v) <= 1e-12 and abs(bw_primary) <= 1e-12) else abs(eco_v - bw_primary) / max(abs(bw_primary), 1e-12)
            max_rel = max(max_rel, p_rel)

        passed = (max_rel <= tol) and (_HAS_BRIGHTWAY)
        rows.append(
            TemplateCheckRow(
                template_id=tid,
                method_id=primary_id,
                methods_checked=len(methods),
                ecolens_value=eco_v,
                brightway_value=bw_primary,
                max_rel_diff=max_rel,
                tolerance=tol,
                ecolens_s=eco_t,
                bw2calc_s=bw_t,
                passed=passed,
                unit=primary_method.unit,
                note=f"all {len(methods)} LCIA methods verified",
            )
        )
    return rows


def generate_random_sparse_diagram(n_processes: int, seed: int) -> tuple[ProjectDiagram, ImpactMethod, dict[str, Any]]:
    """Build a seeded sparse network with recycle loops, mass allocation, and avoided credits."""
    rng = np.random.default_rng(seed)
    method = ImpactMethod(
        id="bench_gwp",
        name="Benchmark GWP100",
        category="climate_change",
        unit="kg CO2e",
        factors={"co2_fossil": 1.0, "ch4_fossil": 29.8, "n2o": 273.0},
        factor_units={"co2_fossil": "kg", "ch4_fossil": "kg", "n2o": "kg"},
    )

    # Identify special roles cleanly inside the n_processes indices:
    # - final product comes from process n_processes - 1
    # - recycle loops: small backward supply links (k -> k-1, amount <= 0.08) keeping spectral radius << 1
    # - avoided credits: every 25th edge (minor negative substitution credit)
    # - mass allocation: up to 3 intermediate co-product nodes splitting output between consumer and dummy product sink
    alloc_nodes = {min(n_processes - 3, 5 + i * max(5, n_processes // 8)) for i in range(min(3, max(1, n_processes // 15)))}

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    for i in range(n_processes):
        nd: dict[str, Any] = {
            "id": f"p_{i}",
            "type": "process",
            "name": f"Process {i}",
            "reference_amount": 1.0,
            "reference_unit": "kg",
        }
        if i in alloc_nodes:
            nd["allocation_method"] = "mass"
            nd.pop("reference_amount")
            nd.pop("reference_unit")
        nodes.append(nd)

    nodes.append({"id": "final_prod", "type": "product", "name": "Final Product"})
    for a_idx in sorted(alloc_nodes):
        nodes.append({"id": f"coprod_{a_idx}", "type": "product", "name": f"Co-Product {a_idx}"})
    nodes.append({"id": "env", "type": "environment", "name": "Environment"})

    A_ref = np.eye(n_processes, dtype=float)
    B_ref = np.zeros((3, n_processes), dtype=float)
    credit_budget = 0

    for j in range(n_processes):
        # Connect 1..3 upstream suppliers per process j
        n_in = min(j, int(rng.integers(1, 4))) if j > 0 else 0
        if n_in > 0:
            chosen = rng.choice(j, size=n_in, replace=False)
            for idx_k, i in enumerate(chosen):
                i_int = int(i)
                if i_int in alloc_nodes:
                    # Allocate 0.7 kg to consumer + 0.3 kg to co-product sink
                    # Single consumer link gets fixed 0.7 share when alloc_node splits once
                    continue
                amt = float(np.round(rng.uniform(0.05, 0.25), 4))
                is_avoided = (idx_k == n_in - 1) and (j % 23 == 7) and (credit_budget < 3) and (amt <= 0.12)
                if is_avoided:
                    credit_budget += 1
                edges.append(
                    {
                        "from": f"p_{i_int}",
                        "to": f"p_{j}",
                        "flow": f"mat_{i_int}",
                        "kind": "material",
                        "amount": amt,
                        "unit": "kg",
                        "avoided": is_avoided,
                    }
                )
                A_ref[i_int, j] += amt if is_avoided else -amt

        # Spine chain ensuring connectivity to downstream process
        if j < n_processes - 1:
            if j in alloc_nodes:
                edges.append({"from": f"p_{j}", "to": f"p_{j + 1}", "flow": f"mat_{j}_main", "kind": "material", "amount": 0.7, "unit": "kg"})
                edges.append({"from": f"p_{j}", "to": f"coprod_{j}", "flow": f"mat_{j}_co", "kind": "material", "amount": 0.3, "unit": "kg"})
                A_ref[j, j + 1] -= 0.7
            else:
                amt_sp = float(np.round(rng.uniform(0.88, 0.97) if n_processes > 80 else rng.uniform(0.25, 0.45), 4))
                edges.append({"from": f"p_{j}", "to": f"p_{j + 1}", "flow": f"mat_{j}", "kind": "material", "amount": amt_sp, "unit": "kg"})
                A_ref[j, j + 1] -= amt_sp

        # Recycle loops: every 12th process sends a tiny fraction back upstream (j -> j - 3)
        if j >= 4 and j % 12 == 0 and j not in alloc_nodes and (j - 3) not in alloc_nodes:
            rec_amt = 0.04
            edges.append({"from": f"p_{j}", "to": f"p_{j - 3}", "flow": f"rec_{j}", "kind": "material", "amount": rec_amt, "unit": "kg"})
            A_ref[j, j - 3] -= rec_amt

        # Elementary emissions (CO2, sparse CH4 / N2O)
        co2_amt = float(np.round(rng.uniform(0.5, 5.0), 4))
        edges.append({"from": f"p_{j}", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": co2_amt, "unit": "kg"})
        B_ref[0, j] += co2_amt
        if j % 5 == 0:
            ch4_amt = float(np.round(rng.uniform(0.002, 0.02), 5))
            edges.append({"from": f"p_{j}", "to": "env", "flow": "ch4_fossil", "kind": "emission", "amount": ch4_amt, "unit": "kg"})
            B_ref[1, j] += ch4_amt
        if j % 9 == 0:
            n2o_amt = float(np.round(rng.uniform(0.0005, 0.005), 5))
            edges.append({"from": f"p_{j}", "to": "env", "flow": "n2o", "kind": "emission", "amount": n2o_amt, "unit": "kg"})
            B_ref[2, j] += n2o_amt

    edges.append({"from": f"p_{n_processes - 1}", "to": "final_prod", "flow": "final_out", "kind": "material", "amount": 1.0, "unit": "kg"})

    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": f"Random Sparse {n_processes}", "functional_unit": {"node": "final_prod", "amount": 1.0, "unit": "kg"}, "method": method.id},
            "nodes": nodes,
            "edges": edges,
        }
    )

    f_ref = np.zeros(n_processes, dtype=float)
    f_ref[n_processes - 1] = 1.0
    c_ref = np.array([1.0, 29.8, 273.0], dtype=float)
    t_rows, t_cols = np.nonzero(A_ref)
    t_idx = [(int(r), int(c)) for r, c in zip(t_rows, t_cols)]
    t_flip = np.array([False if r == c else True for r, c in t_idx], dtype=bool)
    t_data = np.array([A_ref[r, c] if r == c else -A_ref[r, c] for r, c in t_idx], dtype=float)
    b_rows, b_cols = np.nonzero(B_ref)
    b_idx = [(n_processes + int(r), int(c)) for r, c in zip(b_rows, b_cols)]
    b_data = B_ref[b_rows, b_cols].astype(float)
    c_idx = [(n_processes + r, n_processes + r) for r in range(3)]
    bw_arrs = {
        "demand": {n_processes - 1: 1.0},
        "t_indices": t_idx,
        "t_data": t_data,
        "t_flip": t_flip,
        "b_indices": b_idx,
        "b_data": b_data,
        "c_indices": c_idx,
        "c_data": c_ref,
    }
    return diag, method, {"A_ref": A_ref, "B_ref": B_ref, "c_ref": c_ref, "f_ref": f_ref, "bw_arrs": bw_arrs}


def benchmark_random_system(n_processes: int, seed: int, tol: float = 1e-9) -> RandomSystemRow:
    diag, method, ref_pack = generate_random_sparse_diagram(n_processes, seed)

    t0 = time.perf_counter()
    eco_val = run_lca(diag, method).solution.total_impact
    eco_s = time.perf_counter() - t0

    t1 = time.perf_counter()
    s_np = np.linalg.solve(ref_pack["A_ref"], ref_pack["f_ref"])
    np_val = float(ref_pack["c_ref"] @ (ref_pack["B_ref"] @ s_np))
    np_s = time.perf_counter() - t1

    t2 = time.perf_counter()
    bw_val = solve_arrays_with_brightway(ref_pack["bw_arrs"])
    bw_s = time.perf_counter() - t2

    rel_np = abs(eco_val - np_val) / max(abs(np_val), 1e-12)
    rel_bw = 0.0 if bw_val is None else abs(eco_val - bw_val) / max(abs(bw_val), 1e-12)
    rel = max(rel_np, rel_bw)
    return RandomSystemRow(
        n_processes=n_processes,
        seed=seed,
        ecolens_value=eco_val,
        numpy_value=np_val,
        bw2calc_value=bw_val,
        rel_diff=rel,
        tolerance=tol,
        ecolens_s=eco_s,
        numpy_s=np_s,
        bw2calc_s=bw_s,
        passed=(rel <= tol) and _HAS_BRIGHTWAY,
    )


def run_large_random_benchmarks(sizes: tuple[int, ...] = (50, 200, 1000)) -> list[RandomSystemRow]:
    seeds = {30: 3001, 50: 5001, 200: 20001, 1000: 100001}
    return [benchmark_random_system(n, seeds.get(n, 42 + n)) for n in sizes]


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-check all templates & random sparse systems with Brightway.")
    parser.add_argument("--include-large", action="store_true", help="Include 50, 200, and 1,000-process benchmarks.")
    args = parser.parse_args(argv)

    vers = _bw_pkg_versions()
    print(
        "Versions:",
        ", ".join(f"{k}={v}" for k, v in vers.items()),
    )
    t_rows = run_template_crosschecks()
    print("\n=== Shipped Templates (All 24 LCIA Methods vs Brightway) ===")
    for r in t_rows:
        print(
            f"  {r.template_id:<26} | {r.method_id:<14} | EcoLens={r.ecolens_value:>12.6g} | bw2calc={r.brightway_value or 0:>12.6g} | max_rel={r.max_rel_diff:.2e} | eco={r.ecolens_s:.3f}s bw={r.bw2calc_s:.3f}s | {'PASS' if r.passed else 'FAIL'}"
        )

    sizes = (50, 200, 1000) if args.include_large else (50, 200)
    r_rows = run_large_random_benchmarks(sizes)
    print("\n=== Seeded Sparse Random Systems (Loops + Allocation + Credits) ===")
    for r in r_rows:
        print(
            f"  N={r.n_processes:<4} (seed={r.seed:<6}) | EcoLens={r.ecolens_value:>10.6g} | NumPy={r.numpy_value:>10.6g} | bw2calc={r.bw2calc_value or 0:>10.6g} | rel={r.rel_diff:.2e} | eco={r.ecolens_s:.3f}s np={r.numpy_s:.4f}s bw={r.bw2calc_s:.3f}s | {'PASS' if r.passed else 'FAIL'}"
        )

    ok = all(r.passed for r in t_rows) and all(r.passed for r in r_rows)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
