from __future__ import annotations

import numpy as np
from pydantic import BaseModel, Field

from ecolens.engine.matrices import LcaMatrices


class SolverError(ValueError):
    """Raised when the technosphere matrix A cannot be solved."""


class LcaSolution(BaseModel):
    """Solved LCA scaling vector, inventory totals, and characterized impact."""

    method_id: str
    method_name: str
    impact_unit: str
    total_impact: float
    scaling_vector: dict[str, float] = Field(default_factory=dict)
    inventory: dict[str, float] = Field(default_factory=dict)
    inventory_units: dict[str, str] = Field(default_factory=dict)
    residual_error: float = 0.0
    condition_number: float = 1.0
    uncharacterized_flows: list[str] = Field(default_factory=list)


def solve_lca(matrices: LcaMatrices) -> LcaSolution:
    """Solve s = A^-1 f using column normalization, then g = B s and h = C g."""
    diag = np.diag(matrices.A)
    zero_steps = [
        matrices.process_names[i]
        for i, val in enumerate(diag)
        if np.isclose(val, 0.0)
    ]
    if zero_steps:
        joined = ", ".join(zero_steps)
        raise SolverError(
            f"Cannot solve the diagram because these steps have zero net output: {joined}."
        )

    # Column-normalize A (A_norm = A * D^-1) so vastly different unit scales stay well-conditioned.
    col_scales = diag.astype(float)
    a_norm = matrices.A / col_scales[np.newaxis, :]

    cond = float(np.linalg.cond(a_norm)) if a_norm.size else 1.0
    if not np.isfinite(cond) or cond > 1e12:
        raise SolverError(
            "Cannot solve the diagram: the process network is singular or forms an unresolvable loop."
        )

    try:
        s_norm = np.linalg.solve(a_norm, matrices.f)
    except np.linalg.LinAlgError as exc:
        raise SolverError(
            "Cannot solve the diagram: the process network is singular or forms an unresolvable loop."
        ) from exc

    s = s_norm / col_scales
    neg_steps = [
        matrices.process_names[i]
        for i, val in enumerate(s)
        if val < -1e-9
    ]
    if neg_steps:
        joined = ", ".join(neg_steps)
        raise SolverError(
            f"Flow network yields negative scaling for: {joined}. Check arrow directions or recycle balances."
        )
    residual = float(np.max(np.abs(matrices.A @ s - matrices.f))) if matrices.f.size else 0.0

    g = matrices.B @ s if matrices.B.size else np.zeros(0, dtype=float)
    total_impact = float(matrices.C @ g) if g.size else 0.0

    uncharacterized = [
        flow_id
        for i, flow_id in enumerate(matrices.biosphere_flows)
        if np.isclose(matrices.C[i], 0.0) and not np.isclose(g[i], 0.0)
    ]

    scaling_vector = {
        pid: float(s[i]) for i, pid in enumerate(matrices.process_ids)
    }
    inventory = {
        flow_id: float(g[i]) for i, flow_id in enumerate(matrices.biosphere_flows)
    }
    inventory_units = {
        flow_id: matrices.biosphere_units[i]
        for i, flow_id in enumerate(matrices.biosphere_flows)
    }

    return LcaSolution(
        method_id=matrices.method.id,
        method_name=matrices.method.name,
        impact_unit=matrices.method.unit,
        total_impact=total_impact,
        scaling_vector=scaling_vector,
        inventory=inventory,
        inventory_units=inventory_units,
        residual_error=residual,
        condition_number=cond,
        uncharacterized_flows=uncharacterized,
    )
