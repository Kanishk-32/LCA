from __future__ import annotations

import math
from typing import Literal, Optional

from pydantic import BaseModel, Field

from ecolens.engine.parameters import ParameterFormulaError, resolve_diagram_parameters
from ecolens.graph.audits import check_data_transparency, check_double_counting
from ecolens.graph.balance import (
    EnergyBalance,
    ProcessBalance,
    check_energy_balance,
    check_mass_balance,
)
from ecolens.graph.parser import ParsedGraph, expand_sub_diagrams, is_biosphere_edge, parse_diagram
from ecolens.models import ImpactMethod, ProjectDiagram
from ecolens.units import UnitError, are_compatible, parse_unit

IssueSeverity = Literal["error", "warning", "info"]


class ValidationIssue(BaseModel):
    """Plain-language validation message surfaced in the checks panel and API."""

    severity: IssueSeverity
    code: str
    message: str
    node_id: Optional[str] = None
    edge_index: Optional[int] = None


class ValidationReport(BaseModel):
    """Full validation and mass/energy-balance report for a ProjectDiagram."""

    valid: bool
    issues: list[ValidationIssue] = Field(default_factory=list)
    balances: list[ProcessBalance] = Field(default_factory=list)
    energy_balances: list[EnergyBalance] = Field(default_factory=list)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if issue.severity == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if issue.severity == "warning"]


def _check_nodes_and_edges(
    parsed: ParsedGraph,
    issues: list[ValidationIssue],
    method: Optional[ImpactMethod] = None,
) -> None:
    for dup_id in parsed.duplicate_node_ids:
        issues.append(
            ValidationIssue(
                severity="error",
                code="duplicate_node_id",
                message=f"Duplicate node ID '{dup_id}'. Each node must have a unique ID.",
                node_id=dup_id,
            )
        )

    for node in parsed.diagram.nodes:
        if node.reference_unit:
            try:
                parse_unit(node.reference_unit)
            except UnitError as exc:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="invalid_reference_unit",
                        message=f"Step '{node.name}': {exc}",
                        node_id=node.id,
                    )
                )

    flow_units: dict[str, tuple[str, int]] = {}
    for idx, edge in enumerate(parsed.diagram.edges):
        if edge.source_node not in parsed.nodes_by_id:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="unknown_source_node",
                    message=f"Flow '{edge.flow}' starts from unknown node '{edge.source_node}'.",
                    edge_index=idx,
                )
            )
        if edge.target_node not in parsed.nodes_by_id:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="unknown_target_node",
                    message=f"Flow '{edge.flow}' points to unknown node '{edge.target_node}'.",
                    edge_index=idx,
                )
            )
        if edge.source_node == edge.target_node:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="self_loop",
                    message=f"Flow '{edge.flow}' starts and ends at the same node '{edge.source_node}'.",
                    node_id=edge.source_node,
                    edge_index=idx,
                )
            )
        if not math.isfinite(edge.amount) or edge.amount < 0:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="invalid_amount",
                    message=f"Flow '{edge.flow}' must have a non-negative finite amount.",
                    edge_index=idx,
                )
            )

        try:
            parse_unit(edge.unit)
            if edge.flow in flow_units:
                first_unit, _ = flow_units[edge.flow]
                if not are_compatible(first_unit, edge.unit):
                    issues.append(
                        ValidationIssue(
                            severity="error",
                            code="incompatible_flow_units",
                            message=(
                                f"Flow '{edge.flow}' mixes incompatible units "
                                f"('{first_unit}' and '{edge.unit}')."
                            ),
                            edge_index=idx,
                        )
                    )
            else:
                flow_units[edge.flow] = (edge.unit, idx)

            if method is not None and is_biosphere_edge(edge, parsed.nodes_by_id, parsed.sink_node_ids):
                factor_unit = method.get_factor_unit(edge.flow)
                if factor_unit and not are_compatible(edge.unit, factor_unit):
                    issues.append(
                        ValidationIssue(
                            severity="error",
                            code="incompatible_method_unit",
                            message=(
                                f"Emission '{edge.flow}' uses '{edge.unit}', which is incompatible "
                                f"with method factor unit '{factor_unit}'."
                            ),
                            edge_index=idx,
                        )
                    )
        except UnitError as exc:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="invalid_unit",
                    message=str(exc),
                    edge_index=idx,
                )
            )

        if edge.amount == 0.0:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="zero_amount",
                    message=f"Flow '{edge.flow}' has amount 0 {edge.unit}.",
                    edge_index=idx,
                )
            )

        if edge.kind == "emission":
            target = parsed.nodes_by_id.get(edge.target_node)
            if target is not None and target.type not in {"environment", "waste"}:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="emission_not_to_environment",
                        message=(
                            f"Emission '{edge.flow}' goes to '{target.name}' instead of "
                            "an Environment or Waste node."
                        ),
                        edge_index=idx,
                    )
                )

        if not edge.source:
            issues.append(
                ValidationIssue(
                    severity="info",
                    code="missing_data_source",
                    message=f"Flow '{edge.flow}' has no data source recorded.",
                    edge_index=idx,
                )
            )


def _check_connectivity(parsed: ParsedGraph, issues: list[ValidationIssue]) -> None:
    for node in parsed.diagram.nodes:
        incoming = parsed.inputs_of(node.id)
        outgoing = parsed.outputs_of(node.id)

        if node.type == "source" and not outgoing:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="unlinked_source",
                    message=f"Source '{node.name}' is not connected to any step.",
                    node_id=node.id,
                )
            )
        elif node.type in {"process", "transport"}:
            if not incoming:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="missing_inputs",
                        message=f"Step '{node.name}' has no incoming inputs.",
                        node_id=node.id,
                    )
                )
            has_sink_output = any(
                (t := parsed.nodes_by_id.get(edge.target_node)) is not None
                and t.type in {"waste", "environment"}
                for edge in outgoing
            )
            if not parsed.technosphere_outputs_of(node.id) and not (
                node.stage == "grave" and has_sink_output
            ):
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="missing_outputs",
                        message=f"Step '{node.name}' has no outgoing product or energy flow.",
                        node_id=node.id,
                    )
                )
        elif node.type == "product" and not incoming:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="unlinked_product",
                    message=f"Final product '{node.name}' has nothing supplying it.",
                    node_id=node.id,
                )
            )


def _check_functional_unit(parsed: ParsedGraph, issues: list[ValidationIssue]) -> None:
    if not parsed.technosphere_nodes:
        scope_id = parsed.diagram.project.scope
        msg = (
            f"No steps belong to the '{scope_id}' boundary scope. Assign node stages or switch Scope."
            if scope_id
            else "Diagram must include at least one source, process, or transport step."
        )
        issues.append(
            ValidationIssue(
                severity="error",
                code="no_steps_in_scope",
                message=msg,
            )
        )
        return

    fu = parsed.diagram.project.functional_unit
    try:
        parse_unit(fu.unit)
    except UnitError as exc:
        issues.append(
            ValidationIssue(
                severity="error",
                code="invalid_functional_unit",
                message=str(exc),
                node_id=fu.node,
            )
        )
        return

    target = parsed.nodes_by_id.get(fu.node)
    if target is None:
        issues.append(
            ValidationIssue(
                severity="error",
                code="missing_functional_unit_node",
                message=f"Functional unit references unknown node '{fu.node}'.",
                node_id=fu.node,
            )
        )
        return

    incoming = parsed.inputs_of(fu.node)
    if target.type == "product" and incoming:
        ref_edge = incoming[0]
        try:
            if not are_compatible(ref_edge.unit, fu.unit):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="functional_unit_mismatch",
                        message=(
                            f"Functional unit '{fu.unit}' is incompatible with "
                            f"incoming product flow '{ref_edge.unit}'."
                        ),
                        node_id=fu.node,
                    )
                )
        except UnitError:
            pass


def _find_cycles(parsed: ParsedGraph) -> list[list[str]]:
    tech_order = [node.id for node in parsed.technosphere_nodes]
    tech_ids = set(tech_order)
    adjacency: dict[str, list[str]] = {nid: [] for nid in tech_order}
    for edge in parsed.technosphere_edges:
        if edge.source_node in tech_ids and edge.target_node in tech_ids:
            adjacency[edge.source_node].append(edge.target_node)

    state: dict[str, int] = {}  # 0/absent=unvisited, 1=visiting, 2=done
    path: list[str] = []
    path_pos: dict[str, int] = {}
    cycles: list[list[str]] = []

    for start_id in tech_order:
        if state.get(start_id, 0) != 0:
            continue
        state[start_id] = 1
        path_pos[start_id] = 0
        path.append(start_id)
        frames: list[tuple[str, int]] = [(start_id, 0)]

        while frames:
            node_id, next_idx = frames[-1]
            neighbors = adjacency.get(node_id, [])
            if next_idx < len(neighbors):
                frames[-1] = (node_id, next_idx + 1)
                nxt = neighbors[next_idx]
                nxt_state = state.get(nxt, 0)
                if nxt_state == 1:
                    idx = path_pos[nxt]
                    cycles.append([*path[idx:], nxt])
                elif nxt_state == 0:
                    state[nxt] = 1
                    path_pos[nxt] = len(path)
                    path.append(nxt)
                    frames.append((nxt, 0))
            else:
                frames.pop()
                popped = path.pop()
                path_pos.pop(popped, None)
                state[popped] = 2

    return cycles


def validate_diagram(
    diagram: ProjectDiagram,
    mass_balance_tolerance_pct: Optional[float] = None,
    method: Optional[ImpactMethod] = None,
) -> ValidationReport:
    """Validate diagram structure, units, connectivity, cycles, and mass balances."""
    issues: list[ValidationIssue] = []
    diagram = expand_sub_diagrams(diagram)
    try:
        diagram = resolve_diagram_parameters(diagram)
    except ParameterFormulaError as exc:
        issues.append(
            ValidationIssue(
                severity="error",
                code="invalid_parameter_formula",
                message=str(exc),
            )
        )
        return ValidationReport(valid=False, issues=issues, balances=[])
    parsed = parse_diagram(diagram)

    _check_nodes_and_edges(parsed, issues, method=method)
    _check_connectivity(parsed, issues)
    _check_functional_unit(parsed, issues)
    check_double_counting(parsed, issues)
    check_data_transparency(parsed, issues)

    for cycle in _find_cycles(parsed):
        path_names = " -> ".join(
            parsed.nodes_by_id[nid].name if nid in parsed.nodes_by_id else nid
            for nid in cycle
        )
        issues.append(
            ValidationIssue(
                severity="info",
                code="cycle_detected",
                message=f"Loop detected in flow diagram: {path_names}.",
            )
        )

    balances = check_mass_balance(parsed, tolerance_pct=mass_balance_tolerance_pct)
    for bal in balances:
        if not bal.within_tolerance:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="mass_balance_mismatch",
                    message=bal.message,
                    node_id=bal.node_id,
                )
            )

    energy_balances = check_energy_balance(parsed)
    for ebal in energy_balances:
        if not ebal.within_tolerance and not ebal.waste_heat_untracked:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="energy_balance_mismatch",
                    message=ebal.message,
                    node_id=ebal.node_id,
                )
            )

    proj = parsed.diagram.project
    if proj.comparative_assertion and (
        not proj.critical_review_type or proj.critical_review_type.strip().lower() == "none"
    ):
        issues.append(
            ValidationIssue(
                severity="warning",
                code="comparative_assertion_needs_review",
                message=(
                    "Public comparative assertion selected without critical review: ISO 14040/14044 "
                    "requires an external panel / critical review before public comparison."
                ),
            )
        )

    valid = not any(issue.severity == "error" for issue in issues)
    return ValidationReport(
        valid=valid,
        issues=issues,
        balances=balances,
        energy_balances=energy_balances,
    )
