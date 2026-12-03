from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ecolens.graph import ParsedGraph, parse_diagram
from ecolens.models import Edge, ImpactMethod, Node, ProjectDiagram
from ecolens.units import UnitError, convert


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


def _resolve_process_unit(
    node: Node,
    outgoing_tech: list[Edge],
    incoming_non_emission: list[Edge],
) -> str:
    if node.reference_unit:
        return node.reference_unit
    if outgoing_tech:
        return outgoing_tech[0].unit
    if incoming_non_emission:
        return incoming_non_emission[0].unit
    raise MatrixBuildError(
        f"Step '{node.name}' has no outgoing product or energy flow and no reference unit."
    )


def _convert_edge_amount(edge: Edge, target_unit: str, context: str) -> float:
    try:
        return convert(edge.amount, edge.unit, target_unit)
    except UnitError as exc:
        raise MatrixBuildError(f"{context}: {exc}") from exc


def _build_demand_vector(
    parsed: ParsedGraph,
    node_index: dict[str, int],
    process_units: list[str],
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
        return f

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
            try:
                f[sup_idx] = convert(fu.amount, fu.unit, process_units[sup_idx])
            except UnitError as exc:
                raise MatrixBuildError(f"Functional unit error: {exc}") from exc
            return f
        raise MatrixBuildError(
            f"Incoming flows to '{target.name}' sum to zero, so demand cannot be allocated."
        )

    for sup_idx, share_amount in converted_shares:
        allocated_in_fu_unit = fu.amount * (share_amount / total_supplied)
        try:
            f[sup_idx] += convert(allocated_in_fu_unit, fu.unit, process_units[sup_idx])
        except UnitError as exc:
            raise MatrixBuildError(f"Functional unit error: {exc}") from exc

    _add_downstream_demand(parsed, node_index, process_units, f, fu.node, fu.amount, fu.unit)
    return f


def _add_downstream_demand(
    parsed: ParsedGraph,
    node_index: dict[str, int],
    process_units: list[str],
    f: np.ndarray,
    start_node_id: str,
    amount: float,
    unit: str,
) -> None:
    """Propagate functional-unit demand to terminal downstream use/grave steps."""
    visited: set[str] = set()
    queue: list[tuple[str, float, str]] = [(start_node_id, amount, unit)]

    while queue:
        cur_id, cur_amt, cur_unit = queue.pop(0)
        if cur_id in visited:
            continue
        visited.add(cur_id)

        outgoing_tech = [
            e for e in parsed.technosphere_outputs_of(cur_id) if e.target_node in node_index
        ]
        if not outgoing_tech:
            if cur_id != start_node_id and cur_id in node_index:
                idx = node_index[cur_id]
                try:
                    f[idx] += convert(cur_amt, cur_unit, process_units[idx])
                except UnitError as exc:
                    raise MatrixBuildError(f"Downstream demand error: {exc}") from exc
            continue

        total_out = sum(
            _convert_edge_amount(e, cur_unit, f"Downstream flow '{e.flow}'")
            for e in outgoing_tech
        )
        for edge in outgoing_tech:
            edge_amt = _convert_edge_amount(edge, cur_unit, f"Downstream flow '{edge.flow}'")
            share = (edge_amt / total_out) * cur_amt if total_out > 0 else cur_amt / len(outgoing_tech)
            queue.append((edge.target_node, share, cur_unit))


def build_matrices(diagram: ProjectDiagram, method: ImpactMethod) -> LcaMatrices:
    """Convert a validated ProjectDiagram and ImpactMethod into A, B, C, and f."""
    parsed = parse_diagram(diagram)
    if parsed.duplicate_node_ids:
        dups = ", ".join(parsed.duplicate_node_ids)
        raise MatrixBuildError(f"Duplicate node IDs found: {dups}.")

    tech_nodes = parsed.technosphere_nodes
    if not tech_nodes:
        raise MatrixBuildError(
            "Diagram must include at least one source, process, or transport step."
        )

    n = len(tech_nodes)
    node_index = {node.id: idx for idx, node in enumerate(tech_nodes)}
    process_ids = [node.id for node in tech_nodes]
    process_names = [node.name for node in tech_nodes]
    process_units = [
        _resolve_process_unit(
            node,
            parsed.technosphere_outputs_of(node.id),
            [e for e in parsed.inputs_of(node.id) if e.kind != "emission"],
        )
        for node in tech_nodes
    ]

    A = np.zeros((n, n), dtype=float)

    for idx, node in enumerate(tech_nodes):
        if node.reference_amount is not None:
            ref_unit = node.reference_unit or process_units[idx]
            try:
                A[idx, idx] = convert(node.reference_amount, ref_unit, process_units[idx])
            except UnitError as exc:
                raise MatrixBuildError(f"Reference output on '{node.name}': {exc}") from exc
        elif not parsed.technosphere_outputs_of(node.id):
            incoming = [e for e in parsed.inputs_of(node.id) if e.kind != "emission"]
            for edge in incoming:
                A[idx, idx] += _convert_edge_amount(
                    edge,
                    process_units[idx],
                    f"Incoming flow '{edge.flow}' into '{node.name}'",
                )

    for edge in parsed.technosphere_edges:
        if edge.source_node not in node_index:
            src_node = parsed.nodes_by_id.get(edge.source_node)
            if src_node is not None and src_node.type == "product":
                continue
            raise MatrixBuildError(
                f"Flow '{edge.flow}' starts from non-process node '{edge.source_node}'."
            )
        src_idx = node_index[edge.source_node]
        src_unit = process_units[src_idx]
        amount = _convert_edge_amount(
            edge,
            src_unit,
            f"Flow '{edge.flow}' from '{edge.source_node}'",
        )

        if tech_nodes[src_idx].reference_amount is None:
            A[src_idx, src_idx] += amount

        if edge.target_node in node_index:
            dst_idx = node_index[edge.target_node]
            A[src_idx, dst_idx] -= amount

    f = _build_demand_vector(parsed, node_index, process_units)

    biosphere_flows: list[str] = []
    biosphere_units: list[str] = []
    bio_index: dict[str, int] = {}

    for edge in parsed.biosphere_edges:
        if edge.flow not in bio_index:
            bio_index[edge.flow] = len(biosphere_flows)
            biosphere_flows.append(edge.flow)
            declared_unit = method.get_factor_unit(edge.flow)
            biosphere_units.append(declared_unit or edge.unit)

    m = len(biosphere_flows)
    B = np.zeros((m, n), dtype=float)
    for edge in parsed.biosphere_edges:
        if edge.source_node not in node_index:
            continue
        row = bio_index[edge.flow]
        col = node_index[edge.source_node]
        B[row, col] += _convert_edge_amount(
            edge,
            biosphere_units[row],
            f"Emission '{edge.flow}' from '{edge.source_node}'",
        )

    C = np.array([method.get_factor(flow_id) for flow_id in biosphere_flows], dtype=float)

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
    )
