"""Result-aware Q&A, counterfactual 'what-if' simulations, and natural-language edits.

Everything here is deterministic and backed by the real EcoLens engine (zero LLM cost):
- Result Q&A reads the solved CalculationResult and QaSummary of the active session.
- 'What-if' queries clone the diagram, apply a proposed change, solve it, and report
  the exact before -> after delta without mutating the user's canvas.
- Direct natural-language edits (grid, method, FU scaling, flow percentage changes,
  credit removal) return an updated diagram for the orchestrator to re-solve and QA.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from ecolens.agent import tools
from ecolens.agent.intent import _detect_grid_region
from ecolens.agent.schemas import AgentSession, ArchetypeSpec, PlaybookSpec, QaSummary
from ecolens.api.schemas import CalculateResponse
from ecolens.data_io import load_grid_factors
from ecolens.data_io.importers import parse_locale_float
from ecolens.engine.parameters import resolve_diagram_parameters
from ecolens.models import ProjectDiagram

# Friendly aliases -> canonical method ids in data/starter/methods/.
_METHOD_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("recipe2016_climate_change", ("recipe climate", "recipe gwp", "recipe 2016 climate")),
    ("recipe2016_acidification", ("recipe acidification",)),
    ("recipe2016_eutrophication_freshwater", ("recipe eutrophication", "freshwater eutrophication")),
    ("recipe2016_eutrophication_marine", ("marine eutrophication",)),
    ("recipe2016_ecotoxicity_freshwater", ("ecotoxicity",)),
    ("ef31_climate_change", ("ef 3.1 climate", "ef3.1 climate", "ef31", "ef 3.1", "ef3.1", "product environmental footprint", "pef")),
    ("ef31_acidification", ("ef acidification",)),
    ("ef31_eutrophication_freshwater", ("ef eutrophication",)),
    ("ef31_pm_formation", ("particulate matter", "pm formation", "pmfp", "fine particles")),
    ("ef31_photochemical_ozone", ("photochemical ozone", "smog")),
    ("acidification_cml", ("cml acidification", "acidification")),
    ("eutrophication_cml", ("cml eutrophication", "eutrophication")),
    ("pocp_cml", ("pocp", "cml photochemical")),
    ("odp_recipe", ("ozone depletion", "odp")),
    ("recipe2016_climate_change", ("recipe", "recipe 2016")),
    ("gwp100_ar6", ("gwp100", "gwp 100", "ipcc ar6", "ar6", "gwp", "climate change")),
)

_FLOW_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("electricity", ("electricity", "grid power", "power", "kwh", "mwh")),
    ("transport", ("transport", "freight", "shipping", "truck", "lorry", "rail", "tkm")),
    ("natural_gas", ("natural gas", "gas", "methane fuel")),
    ("steam", ("steam",)),
    ("thermal", ("thermal", "heat", "heating", "boiler", "fuel")),
    ("water", ("water",)),
    ("packaging", ("packaging", "box", "carton")),
    ("ammonia", ("ammonia", "nh3")),
    ("urea", ("urea",)),
    ("hydrogen", ("hydrogen", "h2")),
    ("fertilizer", ("fertilizer", "fertiliser")),
    ("diesel", ("diesel",)),
)

_FU_UNIT_MAP = {
    "kg": "kg",
    "g": "g",
    "gram": "g",
    "grams": "g",
    "t": "t",
    "tonne": "t",
    "tonnes": "t",
    "ton": "t",
    "kwh": "kWh",
    "mwh": "MWh",
    "mj": "MJ",
    "gj": "GJ",
    "l": "L",
    "liter": "L",
    "liters": "L",
    "m3": "m3",
    "m2": "m2",
    "sqm": "m2",
    "tkm": "tkm",
    "km": "km",
    "h": "h",
    "hr": "h",
    "hour": "h",
    "hours": "h",
    "item": "item",
    "items": "item",
    "unit": "item",
    "units": "item",
}

_GRID_FACTOR_LABELS: dict[str, str] = {
    "renewable": "renewable PPA",
    "india": "India",
    "france": "France",
    "germany": "Germany",
    "united_kingdom": "United Kingdom",
    "nordic": "Nordic",
    "japan": "Japan",
    "australia": "Australia",
    "canada": "Canada",
    "south_korea": "South Korea",
    "south_africa": "South Africa",
    "switzerland_bafu": "Switzerland (BAFU)",
    "brazil_bafu": "Brazil (BAFU)",
    "indonesia_bafu": "Indonesia (BAFU)",
    "nigeria_bafu": "Nigeria (BAFU)",
    "egypt_bafu": "Egypt (BAFU)",
    "turkey_bafu": "Turkey (BAFU)",
    "united_states": "United States",
    "china": "China",
    "europe": "Europe (EU-27)",
    "global_average": "global average",
}


@dataclass
class FollowupEditResult:
    """Outcome of parsing a natural-language parameter/model edit."""

    diagram: ProjectDiagram
    summary: str


@dataclass
class WhatIfResult:
    """Outcome of simulating a hypothetical change without mutating the active diagram."""

    reply: str
    before_total: float
    after_total: float
    unit: str


def _detect_method_id(low: str) -> Optional[str]:
    for method_id, needles in _METHOD_ALIASES:
        if any(re.search(rf"\b{re.escape(n)}\b", low) for n in needles):
            return method_id
    return None


def _detect_scope_id(low: str) -> Optional[str]:
    if re.search(r"\bcradle[\s\-]+to[\s\-]+grave\b", low):
        return "cradle_to_grave"
    if re.search(r"\bcradle[\s\-]+to[\s\-]+gate\b", low) or "factory gate" in low:
        return "cradle_to_gate"
    if re.search(r"\bgate[\s\-]+to[\s\-]+gate\b", low):
        return "gate_to_gate"
    if re.search(r"\b(?:circular|cradle[\s\-]+to[\s\-]+cradle)\b", low):
        return "cradle_to_cradle"
    return None


def _detect_grid_in_followup(low: str) -> Optional[str]:
    # Require explicit region/grid words so ordinary mentions don't trigger a switch.
    detected = _detect_grid_region(low, "")
    if detected:
        return detected
    if re.search(r"\bglobal\s*(?:average|grid)?\b", low):
        return "global_average"
    return None


def _detect_flow_keyword(low: str) -> Optional[tuple[str, tuple[str, ...]]]:
    for label, needles in _FLOW_ALIASES:
        if any(re.search(rf"\b{re.escape(n)}\b", low) for n in needles):
            return label, needles
    return None


def _parse_scaling_factor(low: str) -> Optional[tuple[float, str]]:
    """Parse phrases like 'reduce electricity by 30%', 'double transport', 'halve steam'."""
    if re.search(r"\bdouble\b|\b2x\b", low):
        return 2.0, "doubled (×2)"
    if re.search(r"\btriple\b|\b3x\b", low):
        return 3.0, "tripled (×3)"
    if re.search(r"\bhalve\b|\bhalf\b|\bcut\s+.*\s+in\s+half\b", low):
        return 0.5, "halved (-50%)"

    m_dec = re.search(r"\b(?:reduce|cut|decrease|lower|drop)\b.*?\bby\s+(\d+(?:[.,]\d+)?)\s*%", low)
    if m_dec:
        pct = parse_locale_float(m_dec.group(1))
        if 0.0 < pct <= 100.0:
            return max(0.0, 1.0 - pct / 100.0), f"reduced by {pct:g}%"

    m_inc = re.search(r"\b(?:increase|raise|boost|add)\b.*?\bby\s+(\d+(?:[.,]\d+)?)\s*%", low)
    if m_inc:
        pct = parse_locale_float(m_inc.group(1))
        if 0.0 < pct <= 500.0:
            return 1.0 + pct / 100.0, f"increased by {pct:g}%"

    return None


def _scale_matching_edges(diagram: ProjectDiagram, needles: tuple[str, ...], factor: float) -> tuple[ProjectDiagram, int]:
    """Scale only matching exchanges, preserving parameter dependencies and unrelated flows."""
    resolved = resolve_diagram_parameters(diagram)
    updated_edges = []
    matched = 0
    for edge in resolved.edges:
        hay = edge.flow.lower().replace("_", " ")
        is_hit = any(re.search(rf"\b{re.escape(n)}\b", hay) for n in needles)
        if is_hit and edge.kind != "emission" and not edge.avoided and edge.amount > 0 and factor != 1:
            new_amt = edge.amount * factor
            formula = f"({edge.formula}) * {factor!r}" if edge.formula else None
            updated_edges.append(edge.model_copy(update={
                "amount": new_amt, "formula": formula, "data_type": "estimated",
                "source": f"Scenario ×{factor:g} on {edge.source or edge.flow}",
            }))
            matched += 1
        else:
            updated_edges.append(edge)
    return resolve_diagram_parameters(diagram.model_copy(update={"edges": updated_edges})), matched


def _grid_intensity_hint(region: str) -> str:
    try:
        factors = load_grid_factors()
    except Exception:
        return ""
    entry = factors.get(region)
    if entry is None:
        return ""
    return f" ({entry.co2_per_mwh:g} g CO2e/kWh)"


def format_impact_delta(before_calc: CalculateResponse, after_calc: CalculateResponse) -> str:
    """Format a concise before -> after impact delta string."""
    b_tot = float(before_calc.result.solution.total_impact)
    a_tot = float(after_calc.result.solution.total_impact)
    unit = after_calc.result.solution.impact_unit
    before = before_calc.result
    after = after_calc.result
    if before.solution.impact_unit != unit or before.solution.method_id != after.solution.method_id:
        return f"{b_tot:,.4g} {before.solution.impact_unit} → {a_tot:,.4g} {unit}. Different methods; no reduction inferred."
    if (before.functional_unit_unit, before.functional_unit_amount) != (after.functional_unit_unit, after.functional_unit_amount):
        return (f"{b_tot:,.4g} → {a_tot:,.4g} {unit}. Different output quantities; compare intensities: "
                f"{before.impact_per_unit:,.4g} {unit}/{before.functional_unit_unit} vs "
                f"{after.impact_per_unit:,.4g} {unit}/{after.functional_unit_unit}.")
    diff = a_tot - b_tot
    if abs(b_tot) > 1e-12:
        pct = (diff / abs(b_tot)) * 100.0
        pct_str = f"{pct:+.1f}%"
    else:
        pct_str = "n/a"
    return f"{b_tot:,.4g} → {a_tot:,.4g} {unit} ({diff:+,.4g} {unit}, {pct_str})"


def try_parse_followup_edit(diagram: ProjectDiagram, instruction: str) -> Optional[FollowupEditResult]:
    """Parse direct natural-language model edits (grid, method, FU, flow scaling, credit removal)."""
    raw = (instruction or "").strip()
    low = raw.lower()
    if not raw or low.endswith("?") or low.startswith(("what if ", "what would ", "if i ", "if we ", "compare ", "how ", "why ", "would ", "can we ")):
        return None

    # Remove avoided recycling credit
    if re.search(r"\b(?:remove|delete|drop)\b.*\b(?:recycling\s+|avoided\s+)?credit\b", low):
        kept_nodes = [n for n in diagram.nodes if n.id != "avoided_recycling_credit"]
        kept_edges = [e for e in diagram.edges if e.source_node != "avoided_recycling_credit"]
        if len(kept_nodes) == len(diagram.nodes) and len(kept_edges) == len(diagram.edges):
            return None
        return FollowupEditResult(
            diagram=diagram.model_copy(update={"nodes": kept_nodes, "edges": kept_edges}),
            summary="Removed avoided recycling credit node and flows.",
        )

    # Functional unit scaling: "scale to 500 kg", "change functional unit to 10 t", "set amount to 2 MWh"
    m_fu = re.search(
        r"\b(?:scale(?:\s+the\s+\w+)?\s+to|change\s+(?:the\s+)?(?:functional\s+unit|fu|amount)\s+to|set\s+(?:the\s+)?(?:functional\s+unit|fu|amount)\s+to)\s+(\d+(?:[.,]\d+)?)\s*(kg|g|gram|grams|t|tonne|tonnes|ton|kwh|mwh|mj|gj|l|liter|liters|m3|m2|sqm|tkm|km|h|hr|hour|hours|item|items|unit|units)\b",
        low,
    )
    if m_fu:
        new_amt = max(1e-6, parse_locale_float(m_fu.group(1)))
        new_unit = _FU_UNIT_MAP.get(m_fu.group(2).lower(), diagram.project.functional_unit.unit)
        fu = diagram.project.functional_unit.model_copy(update={"amount": new_amt, "unit": new_unit})
        proj = diagram.project.model_copy(update={"functional_unit": fu})
        return FollowupEditResult(
            diagram=diagram.model_copy(update={"project": proj}),
            summary=f"Updated functional unit to {new_amt:g} {new_unit}.",
        )

    # Explicit flow percentage/multiplier scaling
    scaling = _parse_scaling_factor(low)
    flow_hit = _detect_flow_keyword(low)
    if scaling is not None and flow_hit is not None:
        factor, desc = scaling
        label, needles = flow_hit
        updated, count = _scale_matching_edges(diagram, needles, factor)
        if count > 0:
            return FollowupEditResult(
                diagram=updated,
                summary=f"Scaled {count} {label.replace('_', ' ')} flow(s): {desc}.",
            )

    # Grid region change: "switch grid to France", "change to renewable power", "use India grid"
    if any(v in low for v in ("switch", "change", "set", "use", "move")) and any(
        g in low for g in ("grid", "electricity", "power", "renewable", "solar", "wind", "region", "country")
    ):
        region = _detect_grid_in_followup(low)
        if region:
            old_region = diagram.project.grid_region
            if region == old_region:
                return None
            proj = diagram.project.model_copy(update={"grid_region": region, "custom_grid_co2_per_mwh": None, "custom_grid_source": None})
            label = _GRID_FACTOR_LABELS.get(region, region)
            return FollowupEditResult(
                diagram=diagram.model_copy(update={"project": proj}),
                summary=f"Switched electricity grid from '{old_region}' to '{region}' ({label}{_grid_intensity_hint(region)}).",
            )

    # LCIA method switch: "switch to ReCiPe", "use EF 3.1", "change method to acidification"
    if any(v in low for v in ("switch", "change", "set", "use")) and (
        "method" in low
        or "indicator" in low
        or "category" in low
        or _detect_method_id(low) is not None
    ):
        # Avoid intercepting "use India grid" or "use 10 kg"
        method_id = _detect_method_id(low)
        if method_id and method_id != diagram.project.method:
            proj = diagram.project.model_copy(update={"method": method_id})
            return FollowupEditResult(
                diagram=diagram.model_copy(update={"project": proj}),
                summary=f"Switched impact assessment method to '{method_id}'.",
            )

    # Explicit scope change when phrased with action verbs
    if any(v in low for v in ("switch", "change", "set", "use")):
        scope_id = _detect_scope_id(low)
        if scope_id and scope_id != diagram.project.scope:
            proj = diagram.project.model_copy(update={"scope": scope_id})
            return FollowupEditResult(
                diagram=diagram.model_copy(update={"project": proj}),
                summary=f"Switched system boundary scope to '{scope_id}'.",
            )

    return None


def try_simulate_what_if(diagram: ProjectDiagram, question: str) -> Optional[WhatIfResult]:
    """Run a non-destructive counterfactual solve for 'what if ...' questions."""
    low = (question or "").strip().lower()
    if not low.startswith(("what if ", "what would ", "if i ", "if we ")):
        return None

    candidate = diagram.model_copy(deep=True)
    change_desc = ""

    # 1. Counterfactual grid switch
    region = _detect_grid_in_followup(low)
    if region and region != diagram.project.grid_region:
        candidate = candidate.model_copy(update={"project": candidate.project.model_copy(update={
            "grid_region": region, "custom_grid_co2_per_mwh": None, "custom_grid_source": None,
        })})
        label = _GRID_FACTOR_LABELS.get(region, region)
        change_desc = f"switching electricity grid to {label}{_grid_intensity_hint(region)}"

    # 2. Counterfactual flow scaling
    if not change_desc:
        scaling = _parse_scaling_factor(low)
        flow_hit = _detect_flow_keyword(low)
        if scaling is not None and flow_hit is not None:
            factor, desc = scaling
            label, needles = flow_hit
            candidate, count = _scale_matching_edges(candidate, needles, factor)
            if count > 0:
                change_desc = f"{label.replace('_', ' ')} {desc} ({count} flow(s))"

    # 3. Counterfactual functional unit scaling
    if not change_desc and re.search(r"\b(?:scale|output|produce|quantity|functional unit|fu)\b", low):
        m_fu = re.search(
            r"\b(\d+(?:[.,]\d+)?)\s*(kg|g|gram|grams|t|tonne|tonnes|ton|kwh|mwh|mj|gj|l|liter|liters|m3|m2|sqm|tkm|km|item|items|unit|units)\b",
            low,
        )
        if m_fu:
            new_amt = max(1e-6, parse_locale_float(m_fu.group(1)))
            new_unit = _FU_UNIT_MAP.get(m_fu.group(2).lower(), candidate.project.functional_unit.unit)
            fu = candidate.project.functional_unit.model_copy(update={"amount": new_amt, "unit": new_unit})
            candidate = candidate.model_copy(update={"project": candidate.project.model_copy(update={"functional_unit": fu})})
            change_desc = f"scaling the functional unit to {new_amt:g} {new_unit}"

    # 4. Counterfactual scope switch
    if not change_desc:
        scope_id = _detect_scope_id(low)
        if scope_id and scope_id != diagram.project.scope:
            candidate = candidate.model_copy(update={"project": candidate.project.model_copy(update={"scope": scope_id})})
            change_desc = f"changing the boundary to {scope_id.replace('_', '-')}"

    # 5. Counterfactual method switch
    if not change_desc:
        method_id = _detect_method_id(low)
        if method_id and method_id != diagram.project.method:
            candidate = candidate.model_copy(update={"project": candidate.project.model_copy(update={"method": method_id})})
            change_desc = f"evaluating under '{method_id}'"

    if not change_desc:
        return None

    try:
        before_calc = tools.calculate_project(diagram)
        after_calc = tools.calculate_project(candidate)
    except Exception as exc:
        return WhatIfResult(
            reply=f"I couldn't simulate {change_desc}: {exc}",
            before_total=0.0,
            after_total=0.0,
            unit="",
        )

    b_tot = float(before_calc.result.solution.total_impact)
    a_tot = float(after_calc.result.solution.total_impact)
    unit = after_calc.result.solution.impact_unit
    delta_txt = (format_impact_delta(before_calc, after_calc) if diagram.project.scope == candidate.project.scope
                 else f"{b_tot:,.4g} → {a_tot:,.4g} {unit}. Different boundaries; not a reduction.")
    reply = (
        f"**What-if simulation (canvas unchanged):** {change_desc}\n"
        f"• Impact: {delta_txt}\n"
        "Say e.g. *'switch grid to ...'* or *'reduce ... by ...%'* to apply this change to your model."
    )
    return WhatIfResult(reply=reply, before_total=b_tot, after_total=a_tot, unit=unit)


def answer_result_question(
    session: AgentSession,
    diagram: ProjectDiagram,
    question: str,
    *,
    archetype: Optional[ArchetypeSpec] = None,
    playbook: Optional[PlaybookSpec] = None,
) -> Optional[str]:
    """Answer analytical questions directly from the active diagram's solved LCA result."""
    low = (question or "").strip().lower()
    if not low:
        return None

    # First check non-destructive what-if simulations.
    what_if = try_simulate_what_if(diagram, question)
    if what_if is not None:
        return what_if.reply

    # Preserve conceptual glossary replies for bare "what is <term>?" questions that
    # don't refer to the user's active model ("my", "our", "this", "here", "total").
    is_bare_definition = bool(re.match(r"^(?:what\s+is|define|explain|meaning\s+of)\s+", low)) and not any(
        p in low for p in ("my ", "our ", "this ", "here", "biggest", "largest", "highest", "top ", "total", "current")
    )
    if is_bare_definition:
        return None

    wants_hotspot = any(
        k in low for k in ("hotspot", "biggest", "largest", "highest", "most emiss", "top stage", "top contributor", "breakdown", "which stage", "which process", "drive")
    )
    wants_scope = any(k in low for k in ("scope 1", "scope 2", "scope 3", "scope breakdown", "scopes", "direct emission", "indirect emission"))
    wants_assumptions = any(k in low for k in ("assumption", "uncertain", "uncertainty", "grade", "quality", "confidence", "reliable", "warning", "issue"))
    wants_reduce = any(
        k in low for k in ("how can i reduce", "how to reduce", "how do i reduce", "how to lower", "how to cut", "reduce emission", "lower emission", "lower footprint", "mitigat", "decarbon", "improve", "recommend", "lever", "next step")
    )
    wants_flow = any(k in low for k in ("how much", "which flow", "top flow", "biggest emission", "emission flow"))
    wants_summary = any(k in low for k in ("summary", "overview", "explain my", "explain this", "total impact", "result"))

    if not any((wants_hotspot, wants_scope, wants_assumptions, wants_reduce, wants_flow, wants_summary)):
        return None

    try:
        calc = tools.calculate_project(diagram)
    except Exception:
        return None

    res = calc.result
    unit = res.solution.impact_unit
    fu = diagram.project.functional_unit
    total = float(res.solution.total_impact)
    per_unit = float(res.impact_per_unit)

    if wants_hotspot:
        boxes = sorted(res.contributions.by_box, key=lambda b: abs(b.impact), reverse=True)[:5]
        lines = [
            f"• **{b.node_name}** ({b.ghg_scope}): {b.impact:,.4g} {unit} ({b.share_pct:.1f}%)"
            for b in boxes
        ]
        if lines:
            return f"Top stage contributors for **{fu.amount:g} {fu.unit}** ({total:,.4g} {unit} total):\n" + "\n".join(lines)

    if wants_scope and res.climate_scopes and res.climate_scopes.categories:
        cats = res.climate_scopes.categories
        scope_unit = res.climate_scopes.impact_unit or unit
        lines = [f"• **{c.label}**: {c.impact:,.4g} {scope_unit} ({c.share_pct:.1f}%)" for c in cats]
        return f"GHG Scope breakdown ({total:,.4g} {unit} total under `{diagram.project.grid_region}`):\n" + "\n".join(lines)

    if wants_flow:
        flows = sorted(res.contributions.by_flow, key=lambda f: abs(f.impact), reverse=True)
        # Check if the user asked about a specific flow keyword
        flow_hit = _detect_flow_keyword(low)
        if flow_hit is not None:
            label, needles = flow_hit
            matching = [
                f for f in flows
                if any(n in f.flow.lower().replace("_", " ") or n in f.flow.lower() for n in needles)
            ]
            if matching:
                lines = [
                    f"• `{f.flow}`: {f.scaled_amount:,.4g} {f.unit} → {f.impact:,.4g} {unit} ({f.share_pct:.1f}%)"
                    for f in matching[:5]
                ]
                return f"Active **{label.replace('_', ' ')}** flows in your model:\n" + "\n".join(lines)
        lines = [
            f"• `{f.flow}`: {f.scaled_amount:,.4g} {f.unit} → {f.impact:,.4g} {unit} ({f.share_pct:.1f}%)"
            for f in flows[:5]
        ]
        if lines:
            return "Largest contributing flows in your model:\n" + "\n".join(lines)

    if wants_assumptions:
        qa: Optional[QaSummary] = session.qa
        parts: list[str] = []
        if qa is not None:
            parts.append(f"QA grade: **Grade {qa.grade}** ({qa.completeness_pct:.0f}% completeness).")
            if qa.reasons:
                parts.append("Flags: " + "; ".join(qa.reasons[:3]))
            unc = next((g for g in qa.gates if g.id == "G-UNCERT" and g.details), None)
            if unc and unc.details:
                parts.append(
                    f"Monte Carlo 90% CI: **{unc.details.get('p5', 0):,.4g}–{unc.details.get('p95', 0):,.4g} {unit}** "
                    f"(CV {unc.details.get('cv_pct', 0):.1f}%)."
                )
        high_a = [a for a in session.assumptions if a.effect == "high"]
        if high_a:
            parts.append("Key assumptions:\n" + "\n".join(f"• {a.text} ({a.value} {a.unit or ''})" for a in high_a[:4]))
        elif session.assumptions:
            parts.append(f"{len(session.assumptions)} documented assumption(s) logged in this session.")
        else:
            parts.append("No high-impact fallback assumptions logged.")
        return "\n".join(parts)

    if wants_reduce:
        boxes = sorted(res.contributions.by_box, key=lambda b: abs(b.impact), reverse=True)
        tips: list[str] = []
        if boxes:
            top = boxes[0]
            tips.append(f"Target **{top.node_name}** first — it drives **{top.share_pct:.1f}%** ({top.impact:,.4g} {unit}).")
        if res.climate_scopes and res.climate_scopes.categories:
            s2 = next((c for c in res.climate_scopes.categories if c.scope == "scope_2"), None)
            if s2 and s2.share_pct >= 12.0 and diagram.project.grid_region != "renewable":
                tips.append(
                    f"Scope 2 electricity is **{s2.share_pct:.1f}%** under `{diagram.project.grid_region}`. Try: *'what if I switch to renewable power?'* or *'what if I switch to France grid?'*."
                )
        if playbook and playbook.advice:
            tips.extend(playbook.advice[:2])
        elif archetype and archetype.advice:
            tips.extend(archetype.advice[:2])
        if tips:
            return "Highest-leverage reduction options:\n" + "\n".join(f"• {t}" for t in dict.fromkeys(tips))

    if wants_summary:
        grade = session.qa.grade if session.qa else "ungraded"
        return (
            f"Active model: **{diagram.project.name}** — **{total:,.4g} {unit}** "
            f"({per_unit:,.4g} {unit}/{fu.unit}, scope `{diagram.project.scope}`, grid `{diagram.project.grid_region}`, "
            f"method `{diagram.project.method}`, Grade {grade})."
        )

    return None
