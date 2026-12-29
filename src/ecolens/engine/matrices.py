from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from ecolens.engine.parameters import ParameterFormulaError, resolve_diagram_parameters
from ecolens.graph import ParsedGraph, expand_sub_diagrams, is_waste_treatment_edge, parse_diagram
from ecolens.models import BackgroundLciFactor, Edge, ImpactMethod, Node, ProjectDiagram
from ecolens.units import UnitError, are_compatible, convert, get_dimension_label


class MatrixBuildError(ValueError):
    """Raised when a diagram cannot be converted into valid LCA matrices."""


@dataclass
class LcaMatrices:
    """Standard LCA matrix system (A, B, C, f) derived from a flow diagram."""

    process_ids: list[str]
    process_names: list[str]
    process_units: list[str]
    biosphere_flows: list[str]
    biosphere_units: list[str]
    A: np.ndarray
    B: np.ndarray
    C: np.ndarray
    f: np.ndarray
    method: ImpactMethod
    auto_background_edges: list[Edge] = field(default_factory=list)


def _convert_edge_amount(edge: Edge, target_unit: str, context: str) -> float:
    try:
        return convert(edge.amount, edge.unit, target_unit)
    except UnitError as exc:
        raise MatrixBuildError(f"{context}: {exc}") from exc


def _safe_compatible(unit_a: str, unit_b: str, context: str) -> bool:
    try:
        return are_compatible(unit_a, unit_b)
    except UnitError as exc:
        raise MatrixBuildError(f"{context}: {exc}") from exc


def _resolve_process_unit(
    node: Node,
    supply_outputs: list[Edge],
    waste_inputs: list[Edge],
    supply_inputs: list[Edge],
    nodes_by_id: dict[str, Node],
) -> str:
    if node.reference_unit:
        return node.reference_unit
    if supply_outputs:
        return supply_outputs[0].unit
    if waste_inputs:
        return waste_inputs[0].unit
    product_inputs = [
        e for e in supply_inputs if nodes_by_id.get(e.source_node) and nodes_by_id[e.source_node].type == "product"
    ]
    if product_inputs:
        return product_inputs[0].unit
    if supply_inputs:
        material_inputs = [e for e in supply_inputs if e.kind == "material"]
        return (material_inputs or supply_inputs)[0].unit
    raise MatrixBuildError(
        f"Step '{node.name}' has no outgoing product or energy flow and no reference unit."
    )


def _allocation_weight(
    node: Node,
    edge: Edge,
    econ_base_unit: Optional[str],
    densities: dict[str, float],
) -> float:
    """Compute a consistent physical or economic allocation weight for one output edge."""
    if node.allocation_method == "economic":
        price = edge.economic_value if edge.economic_value is not None else 1.0
        qty = edge.amount
        if econ_base_unit and _safe_compatible(edge.unit, econ_base_unit, f"Allocation on '{node.name}'"):
            qty = convert(edge.amount, edge.unit, econ_base_unit)
        return max(0.0, qty * price)
    if node.allocation_method == "energy":
        try:
            return max(0.0, convert(edge.amount, edge.unit, "MJ"))
        except UnitError as exc:
            raise MatrixBuildError(f"Energy allocation on '{node.name}' requires energy units: {exc}") from exc
    # Mass allocation (with density conversion for volumetric flows)
    try:
        return max(0.0, convert(edge.amount, edge.unit, "kg"))
    except UnitError as exc:
        density = densities.get(edge.flow)
        if density and _safe_compatible(edge.unit, "m3", f"Mass allocation on '{node.name}'"):
            return max(0.0, convert(edge.amount, edge.unit, "m3") * density)
        raise MatrixBuildError(f"Mass allocation on '{node.name}' requires mass units: {exc}") from exc


def _compute_allocation_shares(node: Node, out_edges: list[Edge]) -> Optional[dict[int, float]]:
    """Return {id(edge): allocation_share} when allocation is active on a process node."""
    if not out_edges:
        return None
    has_explicit = any(e.allocation_factor is not None for e in out_edges)
    if node.allocation_method == "none" and not has_explicit:
        return None

    if len(out_edges) == 1 and out_edges[0].allocation_factor is not None:
        return {id(out_edges[0]): float(out_edges[0].allocation_factor)}

    from ecolens.data_io.library import load_flow_densities

    densities = load_flow_densities()
    econ_base_unit = out_edges[0].unit if node.allocation_method == "economic" and all(
        _safe_compatible(e.unit, out_edges[0].unit, f"Allocation on '{node.name}'") for e in out_edges
    ) else None

    if has_explicit and not all(e.allocation_factor is not None for e in out_edges):
        explicit_map = {id(e): max(0.0, float(e.allocation_factor)) for e in out_edges if e.allocation_factor is not None}
        explicit_sum = sum(explicit_map.values())
        remaining = max(0.0, 1.0 - explicit_sum)
        rem_edges = [e for e in out_edges if e.allocation_factor is None]
        rem_weights = [_allocation_weight(node, e, econ_base_unit, densities) for e in rem_edges]
        rem_total = sum(rem_weights)
        shares: dict[int, float] = dict(explicit_map)
        for edge, rw in zip(rem_edges, rem_weights):
            shares[id(edge)] = (remaining * (rw / rem_total)) if rem_total > 0.0 else (remaining / len(rem_edges))
        total_share = sum(shares.values())
        if total_share <= 0.0:
            raise MatrixBuildError(f"Allocation weights on '{node.name}' sum to zero.")
        if explicit_sum > 1.0:
            return {k: v / total_share for k, v in shares.items()}
        return shares

    weights: list[float] = []
    for edge in out_edges:
        if edge.allocation_factor is not None:
            w = max(0.0, float(edge.allocation_factor))
        else:
            w = _allocation_weight(node, edge, econ_base_unit, densities)
        weights.append(w)

    total_w = sum(weights)
    if total_w <= 0.0:
        raise MatrixBuildError(f"Allocation weights on '{node.name}' sum to zero.")
    return {id(edge): w / total_w for edge, w in zip(out_edges, weights)}


def _populate_supply_row(
    A: np.ndarray,
    src_idx: int,
    node: Node,
    src_unit: str,
    out_edges: list[Edge],
    node_index: dict[str, int],
    alloc_shares: Optional[dict[int, float]] = None,
) -> None:
    """Populate row src_idx of technosphere matrix A from outgoing supply edges."""
    if not out_edges:
        return

    if alloc_shares is not None:
        A[src_idx, src_idx] = 1.0
        for edge in out_edges:
            if edge.target_node in node_index:
                dst_idx = node_index[edge.target_node]
                sign = 1.0 if edge.avoided else -1.0
                A[src_idx, dst_idx] += sign * alloc_shares[id(edge)]
        return

    all_compatible = True
    for edge in out_edges:
        try:
            if not are_compatible(edge.unit, src_unit):
                all_compatible = False
                break
        except UnitError as exc:
            raise MatrixBuildError(f"Flow '{edge.flow}' from '{node.name}': {exc}") from exc

    if all_compatible:
        if node.reference_amount is None:
            for edge in out_edges:
                amount = _convert_edge_amount(edge, src_unit, f"Flow '{edge.flow}' from '{node.name}'")
                A[src_idx, src_idx] += amount
        for edge in out_edges:
            if edge.target_node in node_index:
                amount = _convert_edge_amount(edge, src_unit, f"Flow '{edge.flow}' from '{node.name}'")
                dst_idx = node_index[edge.target_node]
                if edge.avoided:
                    A[src_idx, dst_idx] += amount
                else:
                    A[src_idx, dst_idx] -= amount
        return

    # Multi-output node with incompatible physical dimensions (e.g. MWh + ton, or Nm3 + kg).
    # Group by physical dimension and normalize each group so baseline scaling stays 1.0 without unit errors.
    groups: dict[str, list[tuple[Edge, float]]] = defaultdict(list)
    for edge in out_edges:
        try:
            dim = get_dimension_label(edge.unit)
        except UnitError as exc:
            raise MatrixBuildError(f"Flow '{edge.flow}' from '{node.name}': {exc}") from exc
        groups[dim].append((edge, 0.0))
        first_unit = groups[dim][0][0].unit
        amt = _convert_edge_amount(edge, first_unit, f"Flow '{edge.flow}' from '{node.name}'")
        groups[dim][-1] = (edge, amt)

    diag_scale = A[src_idx, src_idx] if node.reference_amount is not None else 1.0
    if node.reference_amount is None:
        A[src_idx, src_idx] = diag_scale

    active_groups = {
        dim: items for dim, items in groups.items() if sum(amt for _, amt in items) > 0.0
    }
    if not active_groups:
        return

    group_weight = 1.0 / len(active_groups)
    for items in active_groups.values():
        group_total = sum(amt for _, amt in items)
        for edge, amt in items:
            if edge.target_node in node_index:
                dst_idx = node_index[edge.target_node]
                delta = diag_scale * group_weight * (amt / group_total)
                if edge.avoided:
                    A[src_idx, dst_idx] += delta
                else:
                    A[src_idx, dst_idx] -= delta


def _build_demand_vector(
    parsed: ParsedGraph,
    node_index: dict[str, int],
    process_units: list[str],
    waste_edge_ids: set[int],
    alloc_by_node: Optional[dict[str, dict[int, float]]] = None,
) -> np.ndarray:
    n = len(parsed.technosphere_nodes)
    f = np.zeros(n, dtype=float)
    fu = parsed.diagram.project.functional_unit

    if fu.node in node_index:
        idx = node_index[fu.node]
        try:
            f[idx] = convert(fu.amount, fu.unit, process_units[idx])
        except UnitError as exc:
            raise MatrixBuildError(f"Functional unit error: {exc}") from exc
    else:
        target = parsed.nodes_by_id.get(fu.node)
        if target is None:
            raise MatrixBuildError(f"Functional unit references unknown node '{fu.node}'.")

        suppliers = [
            edge for edge in parsed.inputs_of(fu.node) if edge.source_node in node_index
        ]
        if not suppliers:
            raise MatrixBuildError(
                f"Final product '{target.name}' has no incoming flow from any process step."
            )

        converted_shares: list[tuple[int, float]] = []
        for edge in suppliers:
            converted = _convert_edge_amount(
                edge,
                fu.unit,
                f"Flow '{edge.flow}' into '{target.name}'",
            )
            converted_shares.append((node_index[edge.source_node], converted))

        total_supplied = sum(amount for _, amount in converted_shares)
        if total_supplied == 0.0:
            if len(converted_shares) == 1:
                sup_idx = converted_shares[0][0]
                sup_edge = suppliers[0]
                sup_shares = (alloc_by_node or {}).get(sup_edge.source_node)
                if sup_shares is not None:
                    f[sup_idx] = sup_shares[id(sup_edge)]
                else:
                    try:
                        f[sup_idx] = convert(fu.amount, fu.unit, process_units[sup_idx])
                    except UnitError as exc:
                        raise MatrixBuildError(f"Functional unit error: {exc}") from exc
            else:
                raise MatrixBuildError(
                    f"Incoming flows to '{target.name}' sum to zero, so demand cannot be allocated."
                )
        else:
            for sup_edge, (sup_idx, share_amount) in zip(suppliers, converted_shares):
                allocated_in_fu_unit = fu.amount * (share_amount / total_supplied)
                sup_shares = (alloc_by_node or {}).get(sup_edge.source_node)
                if sup_shares is not None:
                    try:
                        demanded_edge_amt = convert(allocated_in_fu_unit, fu.unit, sup_edge.unit)
                    except UnitError as exc:
                        raise MatrixBuildError(f"Functional unit error: {exc}") from exc
                    ratio = demanded_edge_amt / (sup_edge.amount or 1.0)
                    f[sup_idx] += ratio * sup_shares[id(sup_edge)]
                    continue
                try:
                    f[sup_idx] += convert(allocated_in_fu_unit, fu.unit, process_units[sup_idx])
                except UnitError as exc:
                    raise MatrixBuildError(f"Functional unit error: {exc}") from exc

    _add_downstream_demand(
        parsed,
        node_index,
        process_units,
        f,
        fu.node,
        fu.amount,
        fu.unit,
        waste_edge_ids,
    )
    return f


def _downstream_components(
    node_order: list[str],
    share_map: dict[str, dict[str, float]],
) -> list[list[str]]:
    """Return strongly connected components in topological (source-first) order."""
    visited: set[str] = set()
    finish_order: list[str] = []
    for root in node_order:
        if root in visited:
            continue
        visited.add(root)
        stack: list[tuple[str, list[str], int]] = [(root, list(share_map.get(root, {})), 0)]
        while stack:
            node_id, neighbors, idx = stack[-1]
            if idx < len(neighbors):
                stack[-1] = (node_id, neighbors, idx + 1)
                nxt = neighbors[idx]
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append((nxt, list(share_map.get(nxt, {})), 0))
            else:
                stack.pop()
                finish_order.append(node_id)

    reverse: dict[str, list[str]] = {nid: [] for nid in node_order}
    for src, targets in share_map.items():
        for dst in targets:
            reverse.setdefault(dst, []).append(src)

    component_of: dict[str, int] = {}
    components: list[list[str]] = []
    for root in reversed(finish_order):
        if root in component_of:
            continue
        cid = len(components)
        component: list[str] = []
        component_of[root] = cid
        dfs_stack = [root]
        while dfs_stack:
            cur = dfs_stack.pop()
            component.append(cur)
            for prev in reverse.get(cur, ()):
                if prev not in component_of:
                    component_of[prev] = cid
                    dfs_stack.append(prev)
        components.append(component)
    return components


def _add_downstream_demand(
    parsed: ParsedGraph,
    node_index: dict[str, int],
    process_units: list[str],
    f: np.ndarray,
    start_node_id: str,
    amount: float,
    unit: str,
    waste_edge_ids: set[int],
) -> None:
    """Propagate functional-unit demand to terminal downstream use/grave steps.

    Demand balances (d = inflow from the functional unit and from upstream
    downstream nodes) are solved in topological order over the condensation of
    the reachable downstream subgraph. Acyclic regions propagate directly;
    feedback loops (e.g. a reuse loop returning material to an earlier step) are
    solved as a linear system so every path and recycle flow contributes its
    full demand. A closed loop with no exit has no finite demand balance and is
    rejected with MatrixBuildError.
    """
    # Follow non-waste downstream technosphere flows (e.g. product -> use_phase).
    # Waste-treatment edges out of use_phase are already linked via A[grave, use_phase].
    reachable_order: list[str] = [start_node_id]
    seen: set[str] = {start_node_id}
    outgoing_map: dict[str, list[Edge]] = {}
    bfs: deque[str] = deque([start_node_id])
    while bfs:
        cur_id = bfs.popleft()
        outgoing_tech = [
            e
            for e in parsed.technosphere_outputs_of(cur_id)
            if e.target_node in node_index and id(e) not in waste_edge_ids
        ]
        outgoing_map[cur_id] = outgoing_tech
        for edge in outgoing_tech:
            if edge.target_node not in seen:
                seen.add(edge.target_node)
                reachable_order.append(edge.target_node)
                bfs.append(edge.target_node)

    if not outgoing_map[start_node_id]:
        return

    # Normalized fraction of a node's demand sent to each downstream target.
    share_map: dict[str, dict[str, float]] = {}
    for node_id, outgoing_tech in outgoing_map.items():
        if not outgoing_tech:
            continue
        edge_amts = [
            _convert_edge_amount(e, unit, f"Downstream flow '{e.flow}'")
            for e in outgoing_tech
        ]
        total_out = sum(edge_amts)
        weights = (
            [amt / total_out for amt in edge_amts]
            if total_out > 0
            else [1.0 / len(outgoing_tech)] * len(outgoing_tech)
        )
        by_target: dict[str, float] = {}
        for edge, weight in zip(outgoing_tech, weights):
            by_target[edge.target_node] = by_target.get(edge.target_node, 0.0) + weight
        share_map[node_id] = by_target

    def _add_terminal(node_id: str, node_amt: float) -> None:
        if node_id == start_node_id or node_amt == 0.0:
            return
        idx = node_index[node_id]
        try:
            f[idx] += convert(node_amt, unit, process_units[idx])
        except UnitError as exc:
            raise MatrixBuildError(f"Downstream demand error: {exc}") from exc

    demand: dict[str, float] = {nid: 0.0 for nid in reachable_order}
    demand[start_node_id] = amount

    for component in _downstream_components(reachable_order, share_map):
        solved_component: dict[str, float] = {}
        if len(component) == 1:
            node_id = component[0]
            self_share = share_map.get(node_id, {}).get(node_id, 0.0)
            if self_share >= 1.0 - 1e-12:
                raise MatrixBuildError(
                    f"Downstream feedback loop on '{node_id}' has no exit; demand cannot be allocated."
                )
            solved_component[node_id] = demand[node_id] / (1.0 - self_share)
        else:
            idx = {nid: i for i, nid in enumerate(component)}
            size = len(component)
            matrix = np.eye(size, dtype=float)
            for src in component:
                src_idx = idx[src]
                for dst, share in share_map.get(src, {}).items():
                    dst_idx = idx.get(dst)
                    if dst_idx is not None:
                        matrix[dst_idx, src_idx] -= share
            try:
                cond = np.linalg.cond(matrix)
                if not np.isfinite(cond) or cond > 1e12:
                    raise np.linalg.LinAlgError("singular demand balance")
                solved = np.linalg.solve(
                    matrix,
                    np.array([demand[nid] for nid in component], dtype=float),
                )
            except np.linalg.LinAlgError as exc:
                names = ", ".join(component)
                raise MatrixBuildError(
                    f"Downstream feedback loop ({names}) has no exit; demand balance is singular."
                ) from exc
            solved_component = {
                nid: max(0.0, float(solved[i])) for i, nid in enumerate(component)
            }
        for nid, val in solved_component.items():
            demand[nid] = val
        for src in component:
            for dst, share in share_map.get(src, {}).items():
                if dst in solved_component:
                    continue
                demand[dst] += share * solved_component[src]

    for node_id in reachable_order:
        if node_id == start_node_id:
            continue
        if not outgoing_map.get(node_id):
            _add_terminal(node_id, demand[node_id])


def _generate_background_emissions(
    parsed: ParsedGraph,
    supply_out_by_node: dict[str, list[Edge]],
    background_lci: dict[str, list[BackgroundLciFactor]],
    region: Optional[str] = None,
    node_ref_scale_by_id: Optional[dict[str, float]] = None,
    custom_co2_per_mwh: Optional[float] = None,
    custom_grid_source: Optional[str] = None,
) -> list[Edge]:
    """Calculate cradle biosphere exchanges for source nodes without explicit emission edges.

    The grid electricity CO2 factor uses the active grid region so a user in a
    clean-grid location is not burdened with the global fossil-heavy default.
    """
    if not background_lci:
        return []

    from ecolens.config import natural_gas_lhv_mj_per_m3
    from ecolens.data_io.grid import (
        GridFactor,
        UnknownRegionError,
        default_grid_factor,
        grid_factor_for_region,
        get_grid_region,
    )
    from ecolens.data_io.library import load_flow_densities

    if custom_co2_per_mwh is not None:
        grid_region = region or "custom"
        grid_factor = GridFactor(
            region=grid_region,
            co2_per_mwh=float(custom_co2_per_mwh),
            source=custom_grid_source or "Custom electricity emission factor",
            data_type="measured",
            boundary="user_supplied",
        )
    else:
        grid_region = region or get_grid_region()
        try:
            grid_factor = grid_factor_for_region(grid_region)
        except UnknownRegionError as exc:
            raise MatrixBuildError(str(exc)) from exc

    # Baseline used to scale pollutants that have no published regional factor.
    try:
        baseline_grid = default_grid_factor()
    except UnknownRegionError:
        baseline_grid = grid_factor

    densities = load_flow_densities()
    ng_lhv = natural_gas_lhv_mj_per_m3()
    fuel_lhv_mj_per_m3 = {
        "natural_gas": ng_lhv,
        "sweetened_natural_gas": ng_lhv,
    }

    generated: list[Edge] = []
    for node in parsed.technosphere_nodes:
        if node.type != "source":
            continue
        if parsed.emissions_of(node.id):
            continue

        scale_adj = (node_ref_scale_by_id or {}).get(node.id, 1.0)
        for edge in supply_out_by_node.get(node.id, []):
            factors = background_lci.get(edge.flow)
            if not factors:
                continue
            for bf in factors:
                try:
                    qty = convert(edge.amount, edge.unit, bf.flow_unit)
                except UnitError as exc:
                    density = densities.get(edge.flow)
                    lhv_mj_per_m3 = fuel_lhv_mj_per_m3.get(edge.flow)
                    ctx = f"Flow '{edge.flow}' from '{node.name}'"
                    if density and _safe_compatible(edge.unit, "kg", ctx) and _safe_compatible(bf.flow_unit, "m3", ctx):
                        mass_kg = convert(edge.amount, edge.unit, "kg")
                        qty = convert(mass_kg / density, "m3", bf.flow_unit)
                    elif density and _safe_compatible(edge.unit, "m3", ctx) and _safe_compatible(bf.flow_unit, "kg", ctx):
                        vol_m3 = convert(edge.amount, edge.unit, "m3")
                        qty = convert(vol_m3 * density, "kg", bf.flow_unit)
                    elif lhv_mj_per_m3 and _safe_compatible(edge.unit, "MJ", ctx) and _safe_compatible(bf.flow_unit, "m3", ctx):
                        mj_amt = convert(edge.amount, edge.unit, "MJ")
                        qty = convert(mj_amt / lhv_mj_per_m3, "m3", bf.flow_unit)
                    elif lhv_mj_per_m3 and density and _safe_compatible(edge.unit, "MJ", ctx) and _safe_compatible(bf.flow_unit, "kg", ctx):
                        mj_amt = convert(edge.amount, edge.unit, "MJ")
                        qty = convert((mj_amt / lhv_mj_per_m3) * density, "kg", bf.flow_unit)
                    else:
                        raise MatrixBuildError(
                            f"Flow '{edge.flow}' from '{node.name}': {exc}"
                        ) from exc

                if edge.flow == "electricity_grid":
                    grid_label = (
                        f"custom ({grid_factor.source})"
                        if custom_co2_per_mwh is not None
                        else f"grid region: {grid_region}"
                    )
                    if bf.emission_flow == "co2_fossil":
                        emission_amt = qty * grid_factor.co2_per_mwh * scale_adj
                        source = (
                            f"{grid_factor.source} ({grid_factor.co2_per_mwh:g} kg CO2/MWh)"
                            if custom_co2_per_mwh is not None
                            else f"{bf.source or 'grid LCI'} ({grid_label})"
                        )
                    else:
                        regional_factor = grid_factor.emission_factor_per_mwh(bf.emission_flow)
                        if regional_factor is not None:
                            emission_amt = qty * regional_factor * scale_adj
                            source = f"{bf.source or 'grid LCI'} ({grid_label})"
                        else:
                            # No published regional pollutant factor: scale the generic
                            # starter intensity by the region's CO2 intensity ratio so a
                            # low-carbon grid is not charged the global fossil burdens.
                            baseline_co2 = baseline_grid.co2_per_mwh
                            ratio = (grid_factor.co2_per_mwh / baseline_co2) if baseline_co2 else 1.0
                            emission_amt = qty * bf.factor * ratio * scale_adj
                            source = (
                                f"{bf.source or 'grid LCI'} "
                                f"(scaled from {baseline_grid.region} by CO2 intensity ratio "
                                f"{ratio:.3f}; {grid_label})"
                            )
                else:
                    emission_amt = qty * bf.factor * scale_adj
                    source = bf.source or "calculated background LCI"

                if emission_amt == 0.0:
                    continue
                generated.append(
                    Edge.model_validate(
                        {
                            "from": node.id,
                            "to": "environment",
                            "flow": bf.emission_flow,
                            "kind": "emission",
                            "amount": emission_amt,
                            "unit": bf.emission_unit,
                            "source": source,
                            "data_type": "generic",
                        }
                    )
                )
    return generated


def build_matrices(
    diagram: ProjectDiagram,
    method: ImpactMethod,
    background_lci: Optional[dict[str, list[BackgroundLciFactor]]] = None,
    region: Optional[str] = None,
) -> LcaMatrices:
    """Convert a validated ProjectDiagram and ImpactMethod into A, B, C, and f."""
    diagram = expand_sub_diagrams(diagram)
    try:
        diagram = resolve_diagram_parameters(diagram)
    except ParameterFormulaError as exc:
        raise MatrixBuildError(str(exc)) from exc
    parsed = parse_diagram(diagram)
    if parsed.duplicate_node_ids:
        dups = ", ".join(parsed.duplicate_node_ids)
        raise MatrixBuildError(f"Duplicate node IDs found: {dups}.")

    tech_nodes = parsed.technosphere_nodes
    if not tech_nodes:
        raise MatrixBuildError(
            "Diagram must include at least one source, process, or transport step."
        )

    waste_edges: list[Edge] = []
    supply_edges: list[Edge] = []
    waste_edge_ids: set[int] = set()
    for edge in parsed.technosphere_edges:
        if is_waste_treatment_edge(edge, parsed.nodes_by_id, parsed.sink_node_ids):
            waste_edges.append(edge)
            waste_edge_ids.add(id(edge))
        else:
            supply_edges.append(edge)

    supply_out_by_node: dict[str, list[Edge]] = defaultdict(list)
    supply_in_by_node: dict[str, list[Edge]] = defaultdict(list)
    waste_in_by_node: dict[str, list[Edge]] = defaultdict(list)

    for edge in supply_edges:
        supply_out_by_node[edge.source_node].append(edge)
        supply_in_by_node[edge.target_node].append(edge)
    for edge in waste_edges:
        waste_in_by_node[edge.target_node].append(edge)

    n = len(tech_nodes)
    node_index = {node.id: idx for idx, node in enumerate(tech_nodes)}
    process_ids = [node.id for node in tech_nodes]
    process_names = [node.name for node in tech_nodes]
    process_units = [
        _resolve_process_unit(
            node,
            supply_out_by_node[node.id],
            waste_in_by_node[node.id],
            supply_in_by_node[node.id],
            parsed.nodes_by_id,
        )
        for node in tech_nodes
    ]

    A = np.zeros((n, n), dtype=float)
    alloc_by_node: dict[str, dict[int, float]] = {}

    for idx, node in enumerate(tech_nodes):
        out_edges = supply_out_by_node[node.id]
        alloc_shares = _compute_allocation_shares(node, out_edges)
        if alloc_shares is not None:
            alloc_by_node[node.id] = alloc_shares

        if node.reference_amount is not None and alloc_shares is None:
            ref_unit = node.reference_unit or process_units[idx]
            try:
                A[idx, idx] = convert(node.reference_amount, ref_unit, process_units[idx])
            except UnitError as exc:
                raise MatrixBuildError(f"Reference output on '{node.name}': {exc}") from exc

        if out_edges:
            _populate_supply_row(A, idx, node, process_units[idx], out_edges, node_index, alloc_shares=alloc_shares)
            continue

        # Waste treatment step: scales with incoming waste streams demanded by generators.
        w_in = waste_in_by_node[node.id]
        if w_in:
            for edge in w_in:
                amount = _convert_edge_amount(
                    edge,
                    process_units[idx],
                    f"Waste flow '{edge.flow}' into '{node.name}'",
                )
                if node.reference_amount is None:
                    A[idx, idx] += amount
                if edge.source_node in node_index:
                    src_idx = node_index[edge.source_node]
                    if edge.avoided:
                        A[idx, src_idx] += amount
                    else:
                        A[idx, src_idx] -= amount
            continue

        # Terminal downstream node (e.g. use_phase) with no outgoing supply edges.
        if node.reference_amount is None:
            s_in = supply_in_by_node[node.id]
            product_in = [
                e
                for e in s_in
                if parsed.nodes_by_id.get(e.source_node)
                and parsed.nodes_by_id[e.source_node].type == "product"
            ]
            ref_edges = product_in if product_in else [
                e for e in s_in if _safe_compatible(e.unit, process_units[idx], f"Incoming flow '{e.flow}' into '{node.name}'")
            ]
            for edge in ref_edges:
                A[idx, idx] += _convert_edge_amount(
                    edge,
                    process_units[idx],
                    f"Incoming flow '{edge.flow}' into '{node.name}'",
                )

    for edge in supply_edges:
        if edge.source_node not in node_index:
            src_node = parsed.nodes_by_id.get(edge.source_node)
            if src_node is not None and src_node.type == "product":
                continue
            raise MatrixBuildError(
                f"Flow '{edge.flow}' starts from non-process node '{edge.source_node}'."
            )

    f = _build_demand_vector(parsed, node_index, process_units, waste_edge_ids, alloc_by_node=alloc_by_node)

    if background_lci is None:
        from ecolens.data_io.library import load_background_lci

        bg_lci = load_background_lci()
    else:
        bg_lci = background_lci
    active_region = region or diagram.project.grid_region
    node_ref_scale_by_id: dict[str, float] = {}
    for idx, node in enumerate(tech_nodes):
        if node.type == "source" and node.reference_amount is not None:
            outs = supply_out_by_node.get(node.id, [])
            if outs and _safe_compatible(outs[0].unit, process_units[idx], f"Output flow on '{node.name}'"):
                total_out = sum(
                    _convert_edge_amount(e, process_units[idx], f"Output flow '{e.flow}' on '{node.name}'")
                    for e in outs
                    if _safe_compatible(e.unit, process_units[idx], f"Output flow on '{node.name}'")
                )
                if total_out > 0.0 and A[idx, idx] > 0.0:
                    node_ref_scale_by_id[node.id] = float(A[idx, idx] / total_out)

    auto_bg_edges = _generate_background_emissions(
        parsed,
        supply_out_by_node,
        bg_lci,
        region=active_region,
        node_ref_scale_by_id=node_ref_scale_by_id,
        custom_co2_per_mwh=diagram.project.custom_grid_co2_per_mwh,
        custom_grid_source=diagram.project.custom_grid_source,
    )
    all_biosphere_edges = list(parsed.biosphere_edges) + auto_bg_edges

    biosphere_flows: list[str] = []
    biosphere_units: list[str] = []
    bio_index: dict[str, int] = {}
    for edge in all_biosphere_edges:
        if edge.flow not in bio_index:
            bio_index[edge.flow] = len(biosphere_flows)
            biosphere_flows.append(edge.flow)
            declared_unit = method.get_factor_unit(edge.flow)
            if declared_unit:
                compat = _safe_compatible(
                    edge.unit,
                    declared_unit,
                    f"Emission '{edge.flow}' from '{edge.source_node}'",
                )
                if not compat:
                    raise MatrixBuildError(
                        f"Emission '{edge.flow}' from '{edge.source_node}' uses '{edge.unit}', "
                        f"which is incompatible with method factor unit '{declared_unit}'."
                    )
                biosphere_units.append(declared_unit)
            else:
                biosphere_units.append(edge.unit)

    m = len(biosphere_flows)
    B = np.zeros((m, n), dtype=float)
    for edge in all_biosphere_edges:
        if edge.source_node not in node_index:
            continue
        row = bio_index[edge.flow]
        col = node_index[edge.source_node]
        amt_bio = _convert_edge_amount(
            edge,
            biosphere_units[row],
            f"Emission '{edge.flow}' from '{edge.source_node}'",
        )
        if edge.avoided:
            B[row, col] -= amt_bio
        else:
            B[row, col] += amt_bio

    C = np.array(
        [method.get_factor(flow_id) for flow_id in biosphere_flows],
        dtype=float,
    )

    return LcaMatrices(
        process_ids=process_ids,
        process_names=process_names,
        process_units=process_units,
        biosphere_flows=biosphere_flows,
        biosphere_units=biosphere_units,
        A=A,
        B=B,
        C=C,
        f=f,
        method=method,
        auto_background_edges=auto_bg_edges,
    )
