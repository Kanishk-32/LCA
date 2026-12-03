from __future__ import annotations

from typing import Optional

import numpy as np
from pydantic import BaseModel, Field

from ecolens.engine.matrices import LcaMatrices, build_matrices
from ecolens.engine.solver import LcaSolution, solve_lca
from ecolens.graph import is_biosphere_edge, parse_diagram
from ecolens.models import ImpactMethod, ProjectDiagram
from ecolens.units import UnitError, convert


class BoxContribution(BaseModel):
    """Per-process impact contribution from h_j = C B diag(s)."""

    node_id: str
    node_name: str
    node_type: str
    scaling_factor: float
    impact: float
    share_pct: float


class ScaledFlowResult(BaseModel):
    """Scaled flow quantity and direct emission impact for a diagram edge."""

    source_node: str
    target_node: str
    flow: str
    kind: str
    scaled_amount: float
    unit: str
    impact: float
    share_pct: float


class CategoryImpact(BaseModel):
    """Characterized total impact under an available LCIA method."""

    method_id: str
    method_name: str
    category: str
    impact_unit: str
    total_impact: float


class ContributionBreakdown(BaseModel):
    """Per-box hotspots and scaled edge results for a solved diagram."""

    total_impact: float
    impact_unit: str
    by_box: list[BoxContribution] = Field(default_factory=list)
    by_flow: list[ScaledFlowResult] = Field(default_factory=list)


class CalculationResult(BaseModel):
    """Combined LCA solution, contribution breakdown, and multi-category scores."""

    solution: LcaSolution
    contributions: ContributionBreakdown
    category_impacts: list[CategoryImpact] = Field(default_factory=list)


def _share_pct(part: float, total: float) -> float:
    if np.isclose(total, 0.0):
        return 0.0
    return (part / total) * 100.0


def _score_method(
    inventory: dict[str, float],
    inventory_units: dict[str, str],
    method: ImpactMethod,
) -> float:
    total = 0.0
    for flow_id, amount in inventory.items():
        factor = method.get_factor(flow_id)
        if factor == 0.0 or amount == 0.0:
            continue
        source_unit = inventory_units.get(flow_id)
        target_unit = method.get_factor_unit(flow_id) or source_unit
        if source_unit and target_unit and source_unit != target_unit:
            try:
                amount = convert(amount, source_unit, target_unit)
            except UnitError:
                continue
        total += amount * factor
    return float(total)


def compute_contributions(
    diagram: ProjectDiagram,
    matrices: LcaMatrices,
    solution: LcaSolution,
) -> ContributionBreakdown:
    """Compute per-box hotspots h_j = C B diag(s) and properly scaled flow quantities."""
    parsed = parse_diagram(diagram)
    tech_ids = set(matrices.process_ids)
    s_vec = np.array(
        [solution.scaling_vector[pid] for pid in matrices.process_ids],
        dtype=float,
    )

    if matrices.B.size and matrices.C.size:
        per_box_impacts = (matrices.C @ matrices.B) * s_vec
    else:
        per_box_impacts = np.zeros(len(matrices.process_ids), dtype=float)

    total = solution.total_impact
    by_box: list[BoxContribution] = []
    for i, pid in enumerate(matrices.process_ids):
        node = parsed.nodes_by_id[pid]
        box_impact = float(per_box_impacts[i])
        by_box.append(
            BoxContribution(
                node_id=pid,
                node_name=node.name,
                node_type=node.type,
                scaling_factor=float(s_vec[i]),
                impact=box_impact,
                share_pct=_share_pct(box_impact, total),
            )
        )

    by_box.sort(key=lambda item: abs(item.impact), reverse=True)

    bio_unit_map = dict(zip(matrices.biosphere_flows, matrices.biosphere_units))
    by_flow: list[ScaledFlowResult] = []
    for edge in diagram.edges:
        is_bio = is_biosphere_edge(edge, parsed.nodes_by_id)
        # Inputs to another technosphere box scale with the consuming box's scaling factor.
        if not is_bio and edge.target_node in tech_ids:
            scale = solution.scaling_vector.get(edge.target_node, 0.0)
        else:
            scale = solution.scaling_vector.get(edge.source_node, 0.0)

        scaled_amount = edge.amount * scale
        edge_impact = 0.0
        if is_bio and edge.flow in bio_unit_map:
            converted = convert(scaled_amount, edge.unit, bio_unit_map[edge.flow])
            edge_impact = converted * matrices.method.get_factor(edge.flow)

        by_flow.append(
            ScaledFlowResult(
                source_node=edge.source_node,
                target_node=edge.target_node,
                flow=edge.flow,
                kind=edge.kind,
                scaled_amount=scaled_amount,
                unit=edge.unit,
                impact=edge_impact,
                share_pct=_share_pct(edge_impact, total),
            )
        )

    return ContributionBreakdown(
        total_impact=total,
        impact_unit=solution.impact_unit,
        by_box=by_box,
        by_flow=by_flow,
    )


def run_lca(
    diagram: ProjectDiagram,
    method: ImpactMethod,
    all_methods: Optional[list[ImpactMethod]] = None,
) -> CalculationResult:
    """Build matrices, solve the LCA system, and return full contributions and category scores."""
    matrices = build_matrices(diagram, method)
    solution = solve_lca(matrices)
    contributions = compute_contributions(diagram, matrices, solution)

    methods_to_score = all_methods if all_methods else [method]
    category_impacts = [
        CategoryImpact(
            method_id=m.id,
            method_name=m.name,
            category=m.category,
            impact_unit=m.unit,
            total_impact=(
                solution.total_impact
                if m.id == method.id
                else _score_method(solution.inventory, solution.inventory_units, m)
            ),
        )
        for m in methods_to_score
    ]

    return CalculationResult(
        solution=solution,
        contributions=contributions,
        category_impacts=category_impacts,
    )
