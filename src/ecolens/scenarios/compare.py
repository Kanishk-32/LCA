from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ecolens.engine import run_lca
from ecolens.models import ImpactMethod, ProjectDiagram


class BoxDelta(BaseModel):
    """Per-process impact difference between baseline and alternative scenarios."""

    node_id: str
    node_name: str
    baseline_impact: float
    alternative_impact: float
    delta_impact: float
    delta_pct: Optional[float] = None


class ScenarioComparison(BaseModel):
    """Side-by-side comparison of two LCA scenarios."""

    baseline_name: str
    alternative_name: str
    impact_unit: str
    baseline_impact: float
    alternative_impact: float
    delta_impact: float
    delta_pct: Optional[float] = None
    box_deltas: list[BoxDelta] = Field(default_factory=list)


def _pct_change(delta: float, baseline: float) -> Optional[float]:
    if baseline == 0.0:
        return None
    return (delta / abs(baseline)) * 100.0


def compare_scenarios(
    baseline: ProjectDiagram,
    alternative: ProjectDiagram,
    method: ImpactMethod,
) -> ScenarioComparison:
    """Calculate both scenarios and return total and per-box impact differences."""
    base_res = run_lca(baseline, method)
    alt_res = run_lca(alternative, method)

    base_total = base_res.solution.total_impact
    alt_total = alt_res.solution.total_impact
    total_delta = alt_total - base_total

    base_boxes = {box.node_id: box for box in base_res.contributions.by_box}
    alt_boxes = {box.node_id: box for box in alt_res.contributions.by_box}

    ordered_ids = list(base_boxes.keys()) + [
        nid for nid in alt_boxes if nid not in base_boxes
    ]
    box_deltas: list[BoxDelta] = []
    for nid in ordered_ids:
        b_box = base_boxes.get(nid)
        a_box = alt_boxes.get(nid)
        b_imp = b_box.impact if b_box else 0.0
        a_imp = a_box.impact if a_box else 0.0
        delta = a_imp - b_imp
        name = (a_box or b_box).node_name  # type: ignore[union-attr]
        box_deltas.append(
            BoxDelta(
                node_id=nid,
                node_name=name,
                baseline_impact=b_imp,
                alternative_impact=a_imp,
                delta_impact=delta,
                delta_pct=_pct_change(delta, b_imp),
            )
        )

    box_deltas.sort(key=lambda item: abs(item.delta_impact), reverse=True)

    return ScenarioComparison(
        baseline_name=baseline.project.name,
        alternative_name=alternative.project.name,
        impact_unit=method.unit,
        baseline_impact=base_total,
        alternative_impact=alt_total,
        delta_impact=total_delta,
        delta_pct=_pct_change(total_delta, base_total),
        box_deltas=box_deltas,
    )
