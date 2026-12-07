from __future__ import annotations

from collections import defaultdict
from typing import Optional

from pydantic import BaseModel, Field

from ecolens.graph.parser import ParsedGraph
from ecolens.graph.scope import effective_node_stage
from ecolens.models import Node

SCOPE_LABELS: dict[str, str] = {
    "scope_1": "Scope 1 — Direct Operations",
    "scope_2": "Scope 2 — Purchased Energy (Electricity/Steam)",
    "scope_3_cat1": "Scope 3 (Cat. 1) — Purchased Goods & Services",
    "scope_3_cat3": "Scope 3 (Cat. 3) — Fuel & Energy-Related",
    "scope_3_cat4": "Scope 3 (Cat. 4) — Upstream Transport",
    "scope_3_cat5": "Scope 3 (Cat. 5) — Operational Waste",
    "scope_3_cat9": "Scope 3 (Cat. 9) — Downstream Transport",
    "scope_3_cat11": "Scope 3 (Cat. 11) — Use of Sold Products",
    "scope_3_cat12": "Scope 3 (Cat. 12) — End-of-Life Treatment",
    "scope_3": "Scope 3 — Value Chain",
}


class ScopeCategorySummary(BaseModel):
    """Impact contribution for a specific GHG scope or Scope 3 category."""

    scope: str
    category_code: str
    label: str
    impact: float
    share_pct: float
    node_ids: list[str] = Field(default_factory=list)


class ScopeBreakdown(BaseModel):
    """GHG Protocol Scope 1, Scope 2, and Scope 3 breakdown of calculated impacts."""

    method_id: str
    impact_unit: str
    total_impact: float
    scope_1_impact: float = 0.0
    scope_1_share_pct: float = 0.0
    scope_2_impact: float = 0.0
    scope_2_share_pct: float = 0.0
    scope_3_impact: float = 0.0
    scope_3_share_pct: float = 0.0
    scope_3_upstream_impact: float = 0.0
    scope_3_downstream_impact: float = 0.0
    scope_1_2_impact: float = 0.0
    scope_1_2_share_pct: float = 0.0
    categories: list[ScopeCategorySummary] = Field(default_factory=list)


def classify_node_ghg_scope(
    node: Node,
    parsed: ParsedGraph,
    flow_categories: Optional[dict[str, str]] = None,
) -> tuple[str, str, str]:
    """Return (ghg_scope, category_code, human_label) for a technosphere node."""
    cats = flow_categories or {}
    stage = effective_node_stage(node)
    out_edges = parsed.technosphere_outputs_of(node.id)
    in_edges = [e for e in parsed.inputs_of(node.id) if e.kind != "emission"]

    if node.ghg_scope == "scope_1":
        return "scope_1", "scope_1", SCOPE_LABELS["scope_1"]
    if node.ghg_scope == "scope_2":
        return "scope_2", "scope_2", SCOPE_LABELS["scope_2"]

    _FUEL_KEYWORDS = (
        "natural_gas",
        "natural gas",
        "fuel_oil",
        "fuel oil",
        "diesel",
        "petrol",
        "gasoline",
        "kerosene",
        "lpg",
        "propane",
        "butane",
        "coal",
        "lignite",
        "coke",
        "biofuel",
        "biodiesel",
        "ethanol",
        "biomass",
        "wood",
        "methane",
        "fuel",
    )

    def _looks_like_fuel(flow_id: str) -> bool:
        low = flow_id.lower()
        return any(kw in low for kw in _FUEL_KEYWORDS)

    def _category_for_upstream() -> tuple[str, str]:
        if node.type == "transport" or any(cats.get(e.flow) == "scope_3_cat4" for e in out_edges):
            return "scope_3_cat4", SCOPE_LABELS["scope_3_cat4"]
        if any(cats.get(e.flow) == "scope_2" for e in out_edges):
            return "scope_2", SCOPE_LABELS["scope_2"]
        if any(cats.get(e.flow) == "scope_3_cat3" for e in out_edges):
            return "scope_3_cat3", SCOPE_LABELS["scope_3_cat3"]
        if any(cats.get(e.flow) == "scope_3_cat1" for e in out_edges):
            return "scope_3_cat1", SCOPE_LABELS["scope_3_cat1"]
        if any(e.kind == "energy" and _looks_like_fuel(e.flow) for e in out_edges):
            return "scope_3_cat3", SCOPE_LABELS["scope_3_cat3"]
        if any(e.kind == "energy" for e in out_edges):
            return "scope_2", SCOPE_LABELS["scope_2"]
        return "scope_3_cat1", SCOPE_LABELS["scope_3_cat1"]

    if node.ghg_scope == "scope_3":
        if stage == "use":
            code = "scope_3_cat9" if node.type == "transport" else "scope_3_cat11"
            return "scope_3", code, SCOPE_LABELS[code]
        if stage == "grave":
            from_product_or_use = any(
                (src := parsed.nodes_by_id.get(e.source_node))
                and (src.type == "product" or effective_node_stage(src) == "use")
                for e in in_edges
            )
            code = "scope_3_cat12" if from_product_or_use else "scope_3_cat5"
            return "scope_3", code, SCOPE_LABELS[code]
        code, label = _category_for_upstream()
        if code == "scope_2":
            return "scope_3", "scope_3_cat3", SCOPE_LABELS["scope_3_cat3"]
        return "scope_3", code, label

    # Automatic inference when node.ghg_scope is unset.
    if stage == "use":
        code = "scope_3_cat9" if node.type == "transport" else "scope_3_cat11"
        return "scope_3", code, SCOPE_LABELS[code]

    if stage == "grave" or node.type == "waste":
        from_product_or_use = any(
            (src := parsed.nodes_by_id.get(e.source_node))
            and (src.type == "product" or effective_node_stage(src) == "use")
            for e in in_edges
        )
        code = "scope_3_cat12" if from_product_or_use else "scope_3_cat5"
        return "scope_3", code, SCOPE_LABELS[code]

    if node.type == "source" or stage == "cradle":
        code, label = _category_for_upstream()
        scope = "scope_2" if code == "scope_2" else "scope_3"
        return scope, code, label

    return "scope_1", "scope_1", SCOPE_LABELS["scope_1"]


def _pct(part: float, total: float) -> float:
    if abs(total) < 1e-12:
        return 0.0
    return (part / total) * 100.0


def build_scope_breakdown(
    method_id: str,
    impact_unit: str,
    total_impact: float,
    node_impacts: list[tuple[str, str, str, str, float]],
) -> ScopeBreakdown:
    """Aggregate (node_id, scope, category_code, label, impact) entries into Scope 1/2/3 totals."""
    s1 = 0.0
    s2 = 0.0
    s3 = 0.0
    s3_up = 0.0
    s3_down = 0.0

    grouped_impact: dict[str, float] = defaultdict(float)
    grouped_meta: dict[str, tuple[str, str]] = {}
    grouped_nodes: dict[str, list[str]] = defaultdict(list)

    for node_id, scope, cat_code, label, impact in node_impacts:
        if scope == "scope_1":
            s1 += impact
        elif scope == "scope_2":
            s2 += impact
        else:
            s3 += impact
            if cat_code in {"scope_3_cat9", "scope_3_cat11", "scope_3_cat12"}:
                s3_down += impact
            else:
                s3_up += impact

        grouped_impact[cat_code] += impact
        grouped_meta[cat_code] = (scope, label)
        grouped_nodes[cat_code].append(node_id)

    categories = [
        ScopeCategorySummary(
            scope=grouped_meta[code][0],
            category_code=code,
            label=grouped_meta[code][1],
            impact=imp,
            share_pct=_pct(imp, total_impact),
            node_ids=grouped_nodes[code],
        )
        for code, imp in grouped_impact.items()
    ]
    categories.sort(key=lambda item: (item.scope, -abs(item.impact)))

    s12 = s1 + s2
    return ScopeBreakdown(
        method_id=method_id,
        impact_unit=impact_unit,
        total_impact=total_impact,
        scope_1_impact=s1,
        scope_1_share_pct=_pct(s1, total_impact),
        scope_2_impact=s2,
        scope_2_share_pct=_pct(s2, total_impact),
        scope_3_impact=s3,
        scope_3_share_pct=_pct(s3, total_impact),
        scope_3_upstream_impact=s3_up,
        scope_3_downstream_impact=s3_down,
        scope_1_2_impact=s12,
        scope_1_2_share_pct=_pct(s12, total_impact),
        categories=categories,
    )
