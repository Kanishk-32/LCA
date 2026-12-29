from __future__ import annotations

from collections import defaultdict
from typing import Optional

import numpy as np
from pydantic import BaseModel, Field

from ecolens.data_io.library import load_flows
from ecolens.engine.matrices import build_matrices
from ecolens.engine.parameters import resolve_diagram_parameters
from ecolens.engine.solver import solve_lca
from ecolens.graph import expand_sub_diagrams, parse_diagram
from ecolens.models import ImpactMethod, ProjectDiagram


class ExplainResult(BaseModel):
    """Full linear algebra audit trail (A, B, C, f, s, g, h) for a solved diagram."""

    method_id: str
    method_name: str
    impact_unit: str
    process_ids: list[str]
    process_names: list[str]
    process_units: list[str]
    biosphere_flows: list[str]
    biosphere_units: list[str]
    A_matrix: list[list[float]]
    B_matrix: list[list[float]]
    C_vector: list[float]
    f_vector: list[float]
    s_vector: list[float]
    g_vector: list[float]
    box_impacts: dict[str, float]
    total_impact: float
    residual_error: float
    condition_number: float
    equations: list[str] = Field(default_factory=list)


class MissingFactorItem(BaseModel):
    """Elementary emission or resource flow that lacks a characterization factor."""

    flow_id: str
    flow_name: str
    amount: float
    unit: str
    source_nodes: list[str] = Field(default_factory=list)
    reason: str


class MissingFactorsReport(BaseModel):
    """Completeness report listing biosphere flows without characterization factors."""

    method_id: str
    method_name: str
    total_biosphere_flows: int
    characterized_count: int
    missing_count: int
    completeness_pct: float
    missing_flows: list[MissingFactorItem] = Field(default_factory=list)


def explain_diagram(
    diagram: ProjectDiagram,
    method: ImpactMethod,
    region: Optional[str] = None,
) -> ExplainResult:
    """Build matrices and return the complete A, B, C, f, s, g, h math trace."""
    expanded = expand_sub_diagrams(diagram)
    resolved = resolve_diagram_parameters(expanded)
    matrices = build_matrices(resolved, method, region=region)
    solution = solve_lca(matrices)

    s_vec = np.array([solution.scaling_vector[pid] for pid in matrices.process_ids], dtype=float)
    g_vec = matrices.B @ s_vec if matrices.B.size else np.zeros(0, dtype=float)

    box_impacts: dict[str, float] = {}
    for col_idx, pid in enumerate(matrices.process_ids):
        col_g = matrices.B[:, col_idx] * s_vec[col_idx] if matrices.B.size else np.zeros(0, dtype=float)
        box_impacts[pid] = float(matrices.C @ col_g) if col_g.size else 0.0

    equations = [
        f"s = A^-1 f   (n={len(matrices.process_ids)} processes, residual={solution.residual_error:.2e}, cond={solution.condition_number:.2f})",
        f"g = B s      (m={len(matrices.biosphere_flows)} biosphere flows)",
        f"h = C g      (= {solution.total_impact:.6g} {method.unit})",
        "h_j = C B diag(s)_j  (per-step contributions sum to h)",
    ]

    return ExplainResult(
        method_id=method.id,
        method_name=method.name,
        impact_unit=method.unit,
        process_ids=matrices.process_ids,
        process_names=matrices.process_names,
        process_units=matrices.process_units,
        biosphere_flows=matrices.biosphere_flows,
        biosphere_units=matrices.biosphere_units,
        A_matrix=[[float(v) for v in row] for row in matrices.A.tolist()],
        B_matrix=[[float(v) for v in row] for row in matrices.B.tolist()],
        C_vector=[float(v) for v in matrices.C.tolist()],
        f_vector=[float(v) for v in matrices.f.tolist()],
        s_vector=[float(v) for v in s_vec.tolist()],
        g_vector=[float(v) for v in g_vec.tolist()],
        box_impacts=box_impacts,
        total_impact=solution.total_impact,
        residual_error=solution.residual_error,
        condition_number=solution.condition_number,
        equations=equations,
    )


def report_missing_factors(
    diagram: ProjectDiagram,
    method: ImpactMethod,
    region: Optional[str] = None,
) -> MissingFactorsReport:
    """Identify every active biosphere flow whose CF is missing/zero in the selected method."""
    expanded = expand_sub_diagrams(diagram)
    resolved = resolve_diagram_parameters(expanded)
    parsed = parse_diagram(resolved)
    matrices = build_matrices(resolved, method, region=region)
    solution = solve_lca(matrices)

    flow_defs = {f.id: f for f in load_flows()}
    sources_by_flow: dict[str, set[str]] = defaultdict(set)
    for edge in parsed.biosphere_edges:
        sources_by_flow[edge.flow].add(edge.source_node)
    for edge in matrices.auto_background_edges:
        sources_by_flow[edge.flow].add(edge.source_node)

    missing_items: list[MissingFactorItem] = []
    characterized_count = 0
    active_flows = 0

    for i, flow_id in enumerate(matrices.biosphere_flows):
        cf = float(matrices.C[i])
        inv_amt = float(solution.inventory.get(flow_id, 0.0))
        if abs(inv_amt) <= 0.0:
            continue
        active_flows += 1
        if abs(cf) > 0.0:
            characterized_count += 1
        else:
            fdef = flow_defs.get(flow_id)
            fname = fdef.name if fdef else flow_id
            reason = f"No characterization factor for '{flow_id}' in method '{method.name}' ({method.id})."
            missing_items.append(
                MissingFactorItem(
                    flow_id=flow_id,
                    flow_name=fname,
                    amount=inv_amt,
                    unit=matrices.biosphere_units[i],
                    source_nodes=sorted(sources_by_flow.get(flow_id, set())),
                    reason=reason,
                )
            )

    completeness = (characterized_count / active_flows * 100.0) if active_flows else 100.0

    return MissingFactorsReport(
        method_id=method.id,
        method_name=method.name,
        total_biosphere_flows=active_flows,
        characterized_count=characterized_count,
        missing_count=len(missing_items),
        completeness_pct=round(completeness, 1),
        missing_flows=missing_items,
    )
