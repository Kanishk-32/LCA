from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ecolens.engine import ScopeBreakdown, run_lca
from ecolens.models import ImpactMethod, ProjectDiagram
from ecolens.units import UnitError, are_compatible


class BoxDelta(BaseModel):
    """Per-process impact difference between baseline and alternative scenarios."""

    node_id: str
    node_name: str
    ghg_scope: str = "scope_1"
    baseline_impact: float
    alternative_impact: float
    delta_impact: float
    delta_pct: Optional[float] = None


class ScopeDelta(BaseModel):
    """Scope 1 / 2 / 3 comparison between baseline and alternative scenarios."""

    scope: str
    label: str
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
    baseline_scopes: Optional[ScopeBreakdown] = None
    alternative_scopes: Optional[ScopeBreakdown] = None
    scope_deltas: list[ScopeDelta] = Field(default_factory=list)
    box_deltas: list[BoxDelta] = Field(default_factory=list)
    comparable: bool = True
    compatibility_warnings: list[str] = Field(default_factory=list)
    change_summary: list[str] = Field(default_factory=list)
    baseline_per_fu: float = 0.0
    alternative_per_fu: float = 0.0
    functional_unit_summary: str = ""


def _pct_change(delta: float, baseline: float) -> Optional[float]:
    if baseline == 0.0:
        return None
    return (delta / abs(baseline)) * 100.0


def compare_scenarios(
    baseline: ProjectDiagram,
    alternative: ProjectDiagram,
    method: ImpactMethod,
    region: Optional[str] = None,
) -> ScenarioComparison:
    """Calculate both scenarios and return total and per-box impact differences."""
    base_res = run_lca(baseline, method, region=baseline.project.grid_region or region)
    alt_res = run_lca(alternative, method, region=alternative.project.grid_region or region)

    compat_warnings: list[str] = []
    comparable = True
    b_fu = baseline.project.functional_unit
    a_fu = alternative.project.functional_unit
    try:
        units_compatible = are_compatible(b_fu.unit, a_fu.unit)
    except UnitError:
        units_compatible = b_fu.unit.strip().lower() == a_fu.unit.strip().lower()
    if not units_compatible:
        comparable = False
        compat_warnings.append(
            f"Incompatible functional units: baseline '{b_fu.amount:g} {b_fu.unit}' vs alternative '{a_fu.amount:g} {a_fu.unit}'. Label comparison indicative only."
        )
    elif b_fu.unit.strip().lower() != a_fu.unit.strip().lower() or abs(b_fu.amount - a_fu.amount) > 1e-9:
        compat_warnings.append(
            f"Different reference quantities/units ({b_fu.amount:g} {b_fu.unit} vs {a_fu.amount:g} {a_fu.unit}); inspect per-FU intensity."
        )

    b_scope = baseline.project.scope or "unspecified"
    a_scope = alternative.project.scope or "unspecified"
    if b_scope != a_scope:
        comparable = False
        compat_warnings.append(
            f"System boundaries differ ('{b_scope}' vs '{a_scope}'); do not claim direct equivalence across mismatched scopes."
        )

    b_grid = (
        f"custom:{baseline.project.custom_grid_co2_per_mwh:g}"
        if baseline.project.custom_grid_co2_per_mwh is not None
        else (baseline.project.grid_region or region or "default")
    )
    a_grid = (
        f"custom:{alternative.project.custom_grid_co2_per_mwh:g}"
        if alternative.project.custom_grid_co2_per_mwh is not None
        else (alternative.project.grid_region or region or "default")
    )
    if b_grid != a_grid:
        compat_warnings.append(f"Electricity grid / geography differs ('{b_grid}' vs '{a_grid}').")

    b_alloc = {n.id: n.allocation_method for n in baseline.nodes if n.allocation_method != "none"}
    a_alloc = {n.id: n.allocation_method for n in alternative.nodes if n.allocation_method != "none"}
    if b_alloc != a_alloc and (b_alloc or a_alloc):
        compat_warnings.append("Allocation rules differ between scenarios; confirm methodological consistency.")

    # Track parameter, process, and flow changes between baseline and alternative versions
    change_summary: list[str] = []
    if b_scope != a_scope:
        change_summary.append(f"Scope changed: {b_scope} -> {a_scope}")
    if b_grid != a_grid:
        change_summary.append(f"Grid region changed: {b_grid} -> {a_grid}")
    b_params = {p.name: float(p.value) for p in baseline.parameters}
    a_params = {p.name: float(p.value) for p in alternative.parameters}
    for pname in sorted(set(b_params) | set(a_params)):
        if pname not in b_params:
            change_summary.append(f"Parameter added: {pname} = {a_params[pname]:g}")
        elif pname not in a_params:
            change_summary.append(f"Parameter removed: {pname}")
        elif abs(b_params[pname] - a_params[pname]) > 1e-9:
            change_summary.append(f"Parameter {pname}: {b_params[pname]:g} -> {a_params[pname]:g}")

    b_node_map = {n.id: n.name for n in baseline.nodes if n.type not in {"boundary", "environment"}}
    a_node_map = {n.id: n.name for n in alternative.nodes if n.type not in {"boundary", "environment"}}
    for nid in sorted(set(a_node_map) - set(b_node_map)):
        change_summary.append(f"Process added: {a_node_map[nid]}")
    for nid in sorted(set(b_node_map) - set(a_node_map)):
        change_summary.append(f"Process removed: {b_node_map[nid]}")

    b_edges_by_key: dict[tuple[str, str, str], list[tuple[Optional[str], float, str]]] = {}
    for e in baseline.edges:
        b_edges_by_key.setdefault((e.source_node, e.target_node, e.flow), []).append(
            (e.id, e.amount, e.unit)
        )
    a_edges_by_key: dict[tuple[str, str, str], list[tuple[Optional[str], float, str]]] = {}
    for e in alternative.edges:
        a_edges_by_key.setdefault((e.source_node, e.target_node, e.flow), []).append(
            (e.id, e.amount, e.unit)
        )

    for ek in dict.fromkeys([*a_edges_by_key.keys(), *b_edges_by_key.keys()]):
        flow = ek[2]
        b_list = b_edges_by_key.get(ek, [])
        a_list = a_edges_by_key.get(ek, [])
        # Match by explicit edge id first so reordered parallel edges pair accurately.
        b_by_id: dict[str, int] = {}
        for bi, (beid, _, _) in enumerate(b_list):
            if beid is not None and beid not in b_by_id:
                b_by_id[beid] = bi
        matched_b: set[int] = set()
        matched_a: set[int] = set()
        for ai, (aeid, a_amt, a_u) in enumerate(a_list):
            if aeid is not None and aeid in b_by_id:
                bi = b_by_id.pop(aeid)
                matched_a.add(ai)
                matched_b.add(bi)
                _, b_amt, b_u = b_list[bi]
                if b_u != a_u or abs(b_amt - a_amt) > 1e-9:
                    change_summary.append(f"Flow '{flow}': {b_amt:g} {b_u} -> {a_amt:g} {a_u}")
        rem_b = [b_list[i] for i in range(len(b_list)) if i not in matched_b]
        rem_a = [a_list[i] for i in range(len(a_list)) if i not in matched_a]
        # Pair positionally only anonymous edges (no stable id). Edges with
        # explicit ids that did not match were replaced, not edited in place.
        b_anon = [item for item in rem_b if item[0] is None]
        a_anon = [item for item in rem_a if item[0] is None]
        b_named = [item for item in rem_b if item[0] is not None]
        a_named = [item for item in rem_a if item[0] is not None]
        for (_, b_amt, b_u), (_, a_amt, a_u) in zip(b_anon, a_anon):
            if b_u != a_u or abs(b_amt - a_amt) > 1e-9:
                change_summary.append(f"Flow '{flow}': {b_amt:g} {b_u} -> {a_amt:g} {a_u}")
        for _, a_amt, a_u in a_anon[len(b_anon) :]:
            change_summary.append(f"Flow added: '{flow}' ({a_amt:g} {a_u})")
        for _, b_amt, b_u in b_anon[len(a_anon) :]:
            change_summary.append(f"Flow removed: '{flow}' ({b_amt:g} {b_u})")
        for _, a_amt, a_u in a_named:
            change_summary.append(f"Flow added: '{flow}' ({a_amt:g} {a_u})")
        for _, b_amt, b_u in b_named:
            change_summary.append(f"Flow removed: '{flow}' ({b_amt:g} {b_u})")
    change_summary = change_summary[:12]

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
        ghg_scope = (a_box or b_box).ghg_scope  # type: ignore[union-attr]
        box_deltas.append(
            BoxDelta(
                node_id=nid,
                node_name=name,
                ghg_scope=ghg_scope,
                baseline_impact=b_imp,
                alternative_impact=a_imp,
                delta_impact=delta,
                delta_pct=_pct_change(delta, b_imp),
            )
        )

    box_deltas.sort(key=lambda item: abs(item.delta_impact), reverse=True)

    b_sc = base_res.scope_breakdown
    a_sc = alt_res.scope_breakdown
    scope_deltas: list[ScopeDelta] = []
    if b_sc and a_sc:
        for sc_key, label, b_val, a_val in (
            ("scope_1", "Scope 1 (Direct)", b_sc.scope_1_impact, a_sc.scope_1_impact),
            ("scope_2", "Scope 2 (Purchased Energy)", b_sc.scope_2_impact, a_sc.scope_2_impact),
            ("scope_3", "Scope 3 (Value Chain)", b_sc.scope_3_impact, a_sc.scope_3_impact),
        ):
            d_val = a_val - b_val
            scope_deltas.append(
                ScopeDelta(
                    scope=sc_key,
                    label=label,
                    baseline_impact=b_val,
                    alternative_impact=a_val,
                    delta_impact=d_val,
                    delta_pct=_pct_change(d_val, b_val),
                )
            )

    return ScenarioComparison(
        baseline_name=baseline.project.name,
        alternative_name=alternative.project.name,
        impact_unit=method.unit,
        baseline_impact=base_total,
        alternative_impact=alt_total,
        delta_impact=total_delta,
        delta_pct=_pct_change(total_delta, base_total),
        baseline_scopes=b_sc,
        alternative_scopes=a_sc,
        scope_deltas=scope_deltas,
        box_deltas=box_deltas,
        comparable=comparable,
        compatibility_warnings=compat_warnings,
        change_summary=change_summary,
        baseline_per_fu=base_res.impact_per_unit,
        alternative_per_fu=alt_res.impact_per_unit,
        functional_unit_summary=f"{b_fu.amount:g} {b_fu.unit} vs {a_fu.amount:g} {a_fu.unit}",
    )
