from __future__ import annotations

from typing import Any, Optional

from ecolens.agent.loader import load_agent_strings
from ecolens.agent.schemas import AgentSession, ArchetypeSpec, PlaybookSpec, QaSummary
from ecolens.api.schemas import CalculateResponse
from ecolens.models import ProjectDiagram


def explain_calculation(
    session: Optional[AgentSession],
    diagram: ProjectDiagram,
    calculation: CalculateResponse,
    qa: QaSummary,
    *,
    archetype: Optional[ArchetypeSpec] = None,
    playbook: Optional[PlaybookSpec] = None,
) -> dict[str, Any]:
    """Produce a plain-language executive summary, hotspots, assumptions, and what-ifs."""
    strings = load_agent_strings("en")
    grades_map = strings.get("grades", {})

    fu = diagram.project.functional_unit
    res = calculation.result
    total = float(res.solution.total_impact)
    per_unit = float(res.impact_per_unit)
    unit = res.solution.impact_unit

    boxes = sorted(res.contributions.by_box, key=lambda b: abs(b.impact), reverse=True)
    hotspots = [
        {
            "node_id": b.node_id,
            "node_name": b.node_name,
            "impact": round(float(b.impact), 4),
            "share_pct": round(float(b.share_pct), 1),
            "ghg_scope": b.ghg_scope,
        }
        for b in boxes[:4]
    ]

    scopes = []
    if res.climate_scopes and res.climate_scopes.categories:
        scopes = [
            {
                "scope": c.scope,
                "label": c.label,
                "impact": round(float(c.impact), 4),
                "share_pct": round(float(c.share_pct), 1),
            }
            for c in res.climate_scopes.categories
        ]

    high_assumptions = [
        {
            "id": a.id,
            "text": a.text,
            "value": a.value,
            "unit": a.unit,
            "source": a.source,
        }
        for a in (session.assumptions if session else [])
        if a.effect == "high"
    ]

    what_ifs: list[str] = []
    if playbook and playbook.advice:
        what_ifs.extend(playbook.advice[:3])
    elif archetype and archetype.advice:
        what_ifs.extend(archetype.advice[:3])
    if len(what_ifs) < 2 and hotspots:
        top = hotspots[0]
        what_ifs.append(
            f"Focus reduction levers on '{top['node_name']}' ({top['share_pct']}% of total impact) or test an alternative grid/recycling scenario."
        )

    mode_note = (
        "Built strictly without external database lookups (No Database mode)."
        if (session and session.data_mode == "no_database")
        else "Built from guided inputs and EcoLens lifecycle factors."
    )
    headline = (
        f"Total impact for {fu.amount:g} {fu.unit} is {total:,.4g} {unit} "
        f"({per_unit:,.4g} {unit} per {fu.unit}; Grade {qa.grade}). {mode_note}"
    )

    return {
        "headline": headline,
        "total_impact": round(total, 6),
        "impact_per_unit": round(per_unit, 6),
        "impact_unit": unit,
        "grade": qa.grade,
        "grade_explanation": grades_map.get(qa.grade, ""),
        "completeness_pct": qa.completeness_pct,
        "hotspots": hotspots,
        "scopes": scopes,
        "high_effect_assumptions": high_assumptions,
        "what_ifs": what_ifs,
        "reasons": list(qa.reasons),
    }
