"""Read-only measurement triage and conflict-safe changes to generated studies."""
from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException

from ecolens import config
from ecolens.agent import tools
from ecolens.agent.schemas import AgentSession
from ecolens.engine import MatrixBuildError, ParameterFormulaError, SolverError
from ecolens.models import ProjectDiagram


def measurement_priorities(session: AgentSession) -> list[dict[str, Any]]:
    """Rank one-at-a-time swings; never treat a missing range as a measured uncertainty."""
    diagram = session.diagram
    if diagram is None:
        return []
    calc = tools.calculate_project(diagram)
    baseline = calc.result.solution
    candidates: list[dict[str, Any]] = []
    dependencies = {name for edge in diagram.edges for name in re.findall(r"[A-Za-z_]\w*", edge.formula or "")}
    measured = {r.flow for r in session.resolved if r.ref.startswith("Measured ")}
    for p in diagram.parameters:
        if p.name not in dependencies or p.name in measured or p.min_value is None or p.max_value is None:
            continue
        if not p.min_value <= p.value <= p.max_value or p.min_value == p.max_value:
            continue
        candidates.append(dict(name=p.name, unit=p.unit, current=p.value, low=p.min_value,
                               high=p.max_value, basis="Parameter bounds", source=p.description, parameter=True))
    # Also cover non-parameterized BOM and estimated direct emissions. Compare a
    # consistent stress test, not a fabricated distribution or confidence interval.
    swing = config.default_sensitivity_swing_pct() / 100
    source_ids = {n.id for n in diagram.nodes if n.type == "source"}
    edge_impact = {
        (f.source_node, f.target_node, f.flow): abs(float(f.impact))
        for f in calc.result.contributions.by_flow
    }
    edge_candidates: list[tuple[float, dict[str, Any]]] = []
    for index, e in enumerate(diagram.edges):
        if (e.formula or e.avoided or e.amount <= 0 or e.data_type == "measured"
                or (e.source_node not in source_ids and e.kind != "emission")):
            continue
        edge_candidates.append((
            edge_impact.get((e.source_node, e.target_node, e.flow), 0.0),
            dict(name=f"{e.flow} · {e.source_node}", unit=e.unit, current=e.amount,
                 low=max(0., e.amount * (1 - swing)), high=e.amount * (1 + swing),
                 basis=f"±{swing:.0%} sensitivity test", source=e.source, index=index),
        ))
    # Prioritize edges with larger direct impact contributions before capping.
    edge_candidates.sort(key=lambda item: item[0], reverse=True)
    candidates.extend(row for _, row in edge_candidates[:24])
    ranked = []
    for row in candidates:
        impacts = [baseline.total_impact]
        try:
            for bound in ("low", "high"):
                copy = diagram.model_copy(deep=True)
                if row.get("parameter"):
                    next(p for p in copy.parameters if p.name == row["name"]).value = row[bound]
                else:
                    copy.edges[row["index"]].amount = row[bound]
                impacts.append(tools.calculate_project(copy).result.solution.total_impact)
        except (HTTPException, MatrixBuildError, ParameterFormulaError, SolverError, ValueError, ArithmeticError):
            continue
        change = max(impacts) - min(impacts)
        if change > abs(baseline.total_impact) * 1e-10:
            ranked.append({**row, "swing": change, "impact_unit": baseline.impact_unit})
    return sorted(ranked, key=lambda row: row["swing"], reverse=True)[:5]


def merge_rebuild(old: ProjectDiagram, current: ProjectDiagram, new: ProjectDiagram) -> ProjectDiagram:
    """Three-way merge by stable ID. Never silently replace manual or scenario edits."""
    def merge_fields(base: Any, live: Any, draft: Any) -> None:
        for field in type(base).model_fields:
            before, manual, proposed = (getattr(obj, field) for obj in (base, live, draft))
            if manual == before:
                continue
            if field not in {"x", "y", "width", "height"} and proposed not in (before, manual):
                raise ValueError(f"This answer conflicts with a canvas edit to {field}. Review the canvas first.")
            setattr(draft, field, manual)

    merge_fields(old.project, current.project, new.project)
    for attr, key in (("nodes", "id"), ("edges", "id"), ("parameters", "name")):
        base, live, draft = (getattr(obj, attr) for obj in (old, current, new))
        if live == base:
            continue
        def index(items: list, key: str = key) -> dict:
            mapping = {getattr(item, key): item for item in items}
            if None in mapping or len(mapping) != len(items):
                raise ValueError("Cannot safely merge unnamed or duplicate canvas items. Edit the canvas directly.")
            return mapping
        a, b, c = index(base), index(live), index(draft)
        for ident in a.keys() | b.keys():
            if a.get(ident) == b.get(ident):
                continue
            if ident in a and ident in b and ident in c:
                merge_fields(a[ident], b[ident], c[ident])
            elif c.get(ident) == a.get(ident):
                if ident in b:
                    draft.append(b[ident])
                else:
                    draft.remove(c[ident])
            elif c.get(ident) != b.get(ident):
                raise ValueError(f"The answer conflicts with a manual change to {ident}.")
    return new
