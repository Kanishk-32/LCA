from __future__ import annotations

from typing import Optional

import numpy as np
from pydantic import BaseModel, Field

from ecolens import config
from ecolens.engine.ghg_scopes import (
    ScopeBreakdown,
    build_scope_breakdown,
    classify_node_ghg_scope,
)
from ecolens.engine.matrices import LcaMatrices, build_matrices
from ecolens.engine.parameters import resolve_diagram_parameters
from ecolens.engine.solver import LcaSolution, solve_lca
from ecolens.graph import is_biosphere_edge, is_waste_treatment_edge, parse_diagram
from ecolens.graph.parser import expand_sub_diagrams
from ecolens.models import ImpactMethod, ProjectDiagram
from ecolens.units import UnitError, convert


class BoxContribution(BaseModel):
    """Per-process impact contribution from h_j = C B diag(s)."""

    node_id: str
    node_name: str
    node_type: str
    ghg_scope: str = "scope_1"
    scope_detail: str = ""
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
    """Characterized total impact under an available LCIA method, with optional normalization & weighting."""

    method_id: str
    method_name: str
    category: str
    impact_unit: str
    total_impact: float
    normalization_ref: Optional[float] = None
    normalized_impact: Optional[float] = None
    weight_factor: Optional[float] = None
    weighted_score: Optional[float] = None
    group_label: Optional[str] = None


class NormalizationWeightingSummary(BaseModel):
    """Optional ISO 14044 normalization (NEB = EB / N) and weighting (TNEB = sum(W * NEB)) totals."""

    active: bool = False
    basis: str = "characterized"  # "normalized" | "characterized"
    total_weighted_score: Optional[float] = None
    normalized_count: int = 0
    weighted_count: int = 0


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
    scope_breakdown: Optional[ScopeBreakdown] = None
    climate_scopes: Optional[ScopeBreakdown] = None
    functional_unit_amount: float = 1.0
    functional_unit_unit: str = ""
    impact_per_unit: float = 0.0
    site_specific_share_pct: float = 0.0
    generic_share_pct: float = 0.0
    normalization_weighting: Optional[NormalizationWeightingSummary] = None
    reconciled: bool = True
    reconciliation_delta: float = 0.0
    zero_scaling_nodes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _share_pct(part: float, total: float) -> float:
    if abs(float(total)) <= 1e-18:
        return 0.0
    return (part / total) * 100.0


def _scaled_cf_for_flow(
    flow_id: str,
    source_unit: Optional[str],
    method: ImpactMethod,
) -> Optional[float]:
    """Return characterization factor scaled from source_unit into method factor_unit, or None."""
    if flow_id not in method.factors:
        return None
    factor = method.get_factor(flow_id)
    if factor == 0.0:
        return 0.0
    target_unit = method.get_factor_unit(flow_id) or source_unit
    if source_unit and target_unit and source_unit != target_unit:
        try:
            return float(factor * convert(1.0, source_unit, target_unit))
        except UnitError as exc:
            from ecolens.engine.matrices import MatrixBuildError

            raise MatrixBuildError(
                f"Emission '{flow_id}' uses '{source_unit}', which is incompatible with '{method.id}' factor unit '{target_unit}': {exc}"
            ) from exc
    return float(factor)


def _score_method(
    inventory: dict[str, float],
    inventory_units: dict[str, str],
    method: ImpactMethod,
) -> float:
    """Apply an ImpactMethod's characterization factors to a pre-solved inventory g."""
    total = 0.0
    for flow_id, amount in inventory.items():
        if amount == 0.0:
            continue
        scaled_cf = _scaled_cf_for_flow(flow_id, inventory_units.get(flow_id), method)
        if scaled_cf is not None:
            total += amount * scaled_cf
    return float(total)


def _box_impacts_for_method(
    matrices: LcaMatrices,
    s_vec: np.ndarray,
    method: ImpactMethod,
) -> np.ndarray:
    """Compute per-box impacts h_j = C_m B diag(s) for any ImpactMethod."""
    if not matrices.B.size:
        return np.zeros(len(matrices.process_ids), dtype=float)
    c_vec = np.zeros(len(matrices.biosphere_flows), dtype=float)
    for row, flow_id in enumerate(matrices.biosphere_flows):
        scaled_cf = _scaled_cf_for_flow(flow_id, matrices.biosphere_units[row], method)
        if scaled_cf is not None:
            c_vec[row] = scaled_cf
    return (c_vec @ matrices.B) * s_vec


def compute_contributions(
    diagram: ProjectDiagram,
    matrices: LcaMatrices,
    solution: LcaSolution,
    flow_categories: Optional[dict[str, str]] = None,
) -> ContributionBreakdown:
    """Compute per-box hotspots h_j = C B diag(s) and properly scaled flow quantities."""
    parsed = parse_diagram(diagram)
    if flow_categories is None:
        from ecolens.data_io.library import load_flow_ghg_categories

        flow_cats = load_flow_ghg_categories()
    else:
        flow_cats = flow_categories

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
        ghg_scope, _, scope_detail = classify_node_ghg_scope(node, parsed, flow_cats)
        by_box.append(
            BoxContribution(
                node_id=pid,
                node_name=node.name,
                node_type=node.type,
                ghg_scope=ghg_scope,
                scope_detail=scope_detail,
                scaling_factor=float(s_vec[i]),
                impact=box_impact,
                share_pct=_share_pct(box_impact, total),
            )
        )

    by_box.sort(key=lambda item: abs(item.impact), reverse=True)

    bio_unit_map = dict(zip(matrices.biosphere_flows, matrices.biosphere_units))
    by_flow: list[ScaledFlowResult] = []
    for edge in diagram.edges:
        is_bio = is_biosphere_edge(edge, parsed.nodes_by_id, parsed.sink_node_ids)
        is_waste = is_waste_treatment_edge(edge, parsed.nodes_by_id, parsed.sink_node_ids)
        # Inputs to another technosphere box scale with the consuming box's scaling factor;
        # waste-treatment flows and biosphere emissions scale with the generating source box.
        if not is_bio and not is_waste and edge.target_node in tech_ids:
            scale = solution.scaling_vector.get(edge.target_node, 0.0)
        else:
            scale = solution.scaling_vector.get(edge.source_node, 0.0)

        sign = -1.0 if edge.avoided else 1.0
        scaled_amount = sign * edge.amount * scale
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

    for edge in matrices.auto_background_edges:
        scale = solution.scaling_vector.get(edge.source_node, 0.0)
        scaled_amount = edge.amount * scale
        edge_impact = 0.0
        if edge.flow in bio_unit_map:
            converted = convert(scaled_amount, edge.unit, bio_unit_map[edge.flow])
            edge_impact = converted * matrices.method.get_factor(edge.flow)
        by_flow.append(
            ScaledFlowResult(
                source_node=edge.source_node,
                target_node="environment (auto LCI)",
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
    region: Optional[str] = None,
) -> CalculationResult:
    """Build matrices, solve the LCA system, and return full contributions and category scores."""
    from ecolens.data_io.library import load_flow_ghg_categories

    diagram = expand_sub_diagrams(diagram)
    diagram = resolve_diagram_parameters(diagram)
    flow_cats = load_flow_ghg_categories()
    active_region = region or diagram.project.grid_region
    matrices = build_matrices(diagram, method, region=active_region)
    solution = solve_lca(matrices)
    contributions = compute_contributions(diagram, matrices, solution, flow_categories=flow_cats)

    parsed = parse_diagram(diagram)
    node_scope_meta = {
        node.id: classify_node_ghg_scope(node, parsed, flow_cats)
        for node in parsed.technosphere_nodes
    }

    active_node_impacts = [
        (
            box.node_id,
            node_scope_meta[box.node_id][0],
            node_scope_meta[box.node_id][1],
            node_scope_meta[box.node_id][2],
            box.impact,
        )
        for box in contributions.by_box
        if box.node_id in node_scope_meta
    ]
    scope_breakdown = build_scope_breakdown(
        method_id=method.id,
        impact_unit=method.unit,
        total_impact=solution.total_impact,
        node_impacts=active_node_impacts,
    )

    methods_to_score = all_methods if all_methods else [method]
    configured_default_id = config.default_method_id()
    climate_method = (
        method
        if method.category == "climate_change"
        else next(
            (m for m in methods_to_score if m.id == configured_default_id and m.category == "climate_change"),
            next((m for m in methods_to_score if m.category == "climate_change"), None),
        )
    )
    if climate_method is None:
        climate_scopes = None
    elif climate_method.id == method.id:
        climate_scopes = scope_breakdown
    else:
        s_vec = np.array(
            [solution.scaling_vector[pid] for pid in matrices.process_ids],
            dtype=float,
        )
        clim_box_impacts = _box_impacts_for_method(matrices, s_vec, climate_method)
        clim_total = float(np.sum(clim_box_impacts))
        clim_entries = [
            (
                pid,
                node_scope_meta[pid][0],
                node_scope_meta[pid][1],
                node_scope_meta[pid][2],
                float(clim_box_impacts[i]),
            )
            for i, pid in enumerate(matrices.process_ids)
            if pid in node_scope_meta
        ]
        climate_scopes = build_scope_breakdown(
            method_id=climate_method.id,
            impact_unit=climate_method.unit,
            total_impact=clim_total,
            node_impacts=clim_entries,
        )

    norm_map = diagram.project.normalization_factors or {}
    weight_map = diagram.project.weighting_factors or {}
    group_map = diagram.project.grouping_labels or {}

    category_impacts: list[CategoryImpact] = []
    norm_count = 0
    weight_count = 0
    weighted_sum = 0.0
    used_normalized_basis = False

    for m in methods_to_score:
        eb = (
            solution.total_impact
            if m.id == method.id
            else _score_method(solution.inventory, solution.inventory_units, m)
        )
        n_ref = norm_map.get(m.id)
        neb: Optional[float] = None
        if n_ref is not None and n_ref > 0.0:
            neb = float(eb) / float(n_ref)
            norm_count += 1

        w_val = weight_map.get(m.id)
        w_score: Optional[float] = None
        if w_val is not None:
            weight_count += 1
            if neb is not None:
                w_score = float(w_val) * neb
                used_normalized_basis = True
            else:
                w_score = float(w_val) * float(eb)
            weighted_sum += w_score

        category_impacts.append(
            CategoryImpact(
                method_id=m.id,
                method_name=m.name,
                category=m.category,
                impact_unit=m.unit,
                total_impact=eb,
                normalization_ref=n_ref if (n_ref is not None and n_ref > 0.0) else None,
                normalized_impact=neb,
                weight_factor=w_val,
                weighted_score=w_score,
                group_label=group_map.get(m.id) or None,
            )
        )

    if norm_count > 0 and weight_count > 0:
        if used_normalized_basis and weight_count == norm_count:
            nw_basis = "normalized_weighted"
        elif used_normalized_basis:
            nw_basis = "mixed"
        else:
            nw_basis = "normalized_and_characterized"
    elif norm_count > 0:
        nw_basis = "normalized"
    else:
        nw_basis = "characterized"

    nw_summary = (
        NormalizationWeightingSummary(
            active=True,
            basis=nw_basis,
            total_weighted_score=weighted_sum if weight_count > 0 else None,
            normalized_count=norm_count,
            weighted_count=weight_count,
        )
        if (norm_count > 0 or weight_count > 0)
        else None
    )

    fu = diagram.project.functional_unit
    impact_per_unit = solution.total_impact / fu.amount if fu.amount > 0 else 0.0

    nodes_by_id = {n.id: n for n in diagram.nodes}
    site_specific_impact = sum(
        box.impact
        for box in contributions.by_box
        if nodes_by_id.get(box.node_id) and nodes_by_id[box.node_id].data_quality == "site_specific"
    )
    generic_impact = sum(
        box.impact
        for box in contributions.by_box
        if not nodes_by_id.get(box.node_id) or nodes_by_id[box.node_id].data_quality != "site_specific"
    )

    calc_warnings: list[str] = []
    explicit_zero = [
        fid for fid in solution.uncharacterized_flows
        if fid in method.factors and abs(float(method.factors[fid])) <= 1e-18
    ]
    missing_cf = [fid for fid in solution.uncharacterized_flows if fid not in method.factors]
    if explicit_zero:
        calc_warnings.append(
            f"{len(explicit_zero)} non-zero emission flow(s) have a 0.0 characterization factor in '{method.name}': {', '.join(explicit_zero[:6])}."
        )
    if missing_cf:
        calc_warnings.append(
            f"{len(missing_cf)} non-zero emission flow(s) have no characterization factor in '{method.name}' and scored 0: {', '.join(missing_cf[:6])}."
        )

    box_sum = sum(float(box.impact) for box in contributions.by_box)
    reconciliation_delta = round(abs(box_sum - float(solution.total_impact)), 12)
    tol = max(1e-5, abs(float(solution.total_impact)) * 1e-5)
    reconciled = reconciliation_delta <= tol
    if not reconciled:
        calc_warnings.append(
            f"Contribution reconciliation mismatch: sum(by_box)={box_sum:.6g} vs total={solution.total_impact:.6g} "
            f"(delta={reconciliation_delta:.4g})."
        )

    zero_scaling_nodes = [
        box.node_name for box in contributions.by_box if abs(float(box.scaling_factor)) <= 1e-12
    ]
    if zero_scaling_nodes:
        calc_warnings.append(
            f"{len(zero_scaling_nodes)} step(s) solved with 0 scaling factor (inactive or disconnected from functional unit): "
            + ", ".join(zero_scaling_nodes[:5])
            + "."
        )

    return CalculationResult(
        solution=solution,
        contributions=contributions,
        category_impacts=category_impacts,
        scope_breakdown=scope_breakdown,
        climate_scopes=climate_scopes,
        functional_unit_amount=fu.amount,
        functional_unit_unit=fu.unit,
        impact_per_unit=impact_per_unit,
        site_specific_share_pct=_share_pct(site_specific_impact, solution.total_impact),
        generic_share_pct=_share_pct(generic_impact, solution.total_impact),
        normalization_weighting=nw_summary,
        reconciled=reconciled,
        reconciliation_delta=reconciliation_delta,
        zero_scaling_nodes=zero_scaling_nodes,
        warnings=calc_warnings,
    )
