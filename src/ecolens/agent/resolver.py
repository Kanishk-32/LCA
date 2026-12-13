from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from ecolens.agent.calc import convert_agent_unit
from ecolens.agent.dbmatch import rank_db_candidates
from ecolens.agent.schemas import (
    AgentSession,
    Answer,
    ArchetypeSpec,
    Assumption,
    DbCandidate,
    EffectLevel,
    PlaybookParameter,
    PlaybookSpec,
    Question,
    ResolvedFlow,
)
from ecolens.databases import DatabaseStore


class ResolutionOutcome(BaseModel):
    """Resolved parameter environment, boundary overrides, assumptions, and DB provenance."""

    params: dict[str, float] = Field(default_factory=dict)
    param_sources: dict[str, tuple[str, str]] = Field(default_factory=dict)  # name -> (source, data_type)
    assumptions: list[Assumption] = Field(default_factory=list)
    resolved_flows: list[ResolvedFlow] = Field(default_factory=list)
    boundary_region: str = "global_fossil"
    boundary_scope: str = "cradle_to_gate"
    selected_db_ref: Optional[DbCandidate] = None
    db_candidates: list[DbCandidate] = Field(default_factory=list)


def _answer_map(answers: list[Answer]) -> dict[str, Answer]:
    return {a.qid: a for a in answers}


def _effect_for_question(q: Optional[Question]) -> EffectLevel:
    if q is None:
        return "medium"
    if q.impact_rank <= 2:
        return "high"
    if q.impact_rank <= 4:
        return "medium"
    return "low"


def _apply_choice_rule(qid: str, choice_val: str, params: dict[str, float], sources: dict[str, tuple[str, str]]) -> None:
    """Apply well-defined engineering route choices onto parametric model drivers."""
    src_tag = (f"user answer {qid}={choice_val}", "measured")
    if qid == "burning_route":
        if choice_val == "open_burning":
            params["EL_EFFICIENCY"] = 0.0
            params["OXIDATION_FRACTION"] = 0.95
            sources["EL_EFFICIENCY"] = src_tag
            sources["OXIDATION_FRACTION"] = ("open-burning oxidation screening factor", "estimated")
        elif choice_val == "boiler":
            params["EL_EFFICIENCY"] = 0.0
            sources["EL_EFFICIENCY"] = src_tag
        elif choice_val in {"wte_incinerator", "cement_kiln"}:
            params["OXIDATION_FRACTION"] = 0.99
            sources["OXIDATION_FRACTION"] = src_tag
    elif qid == "polymer_grade":
        if choice_val == "mixed_pe_film":
            params["DRY_SHARE"] = 0.95
            sources["DRY_SHARE"] = (f"user answer {qid}=mixed_pe_film (5% dirt/moisture)", "estimated")
    elif qid == "mine_type":
        if choice_val == "underground":
            params["STRIP_RATIO"] = 0.2
            params["DIESEL_L_PER_T_MOVED"] = 0.5
            params["ELEC_KWH_PER_T_ORE"] = 48.0
            sources["STRIP_RATIO"] = src_tag
            sources["DIESEL_L_PER_T_MOVED"] = ("underground haulage screening factor", "estimated")
            sources["ELEC_KWH_PER_T_ORE"] = ("underground hoisting/ventilation screening factor", "estimated")
        elif choice_val == "placer":
            params["STRIP_RATIO"] = 1.0
            params["DIESEL_L_PER_T_MOVED"] = 0.6
            params["ELEC_KWH_PER_T_ORE"] = 10.0
            sources["STRIP_RATIO"] = src_tag


def _apply_numeric_answer(
    q: Question,
    ans: Answer,
    params: dict[str, float],
    param_defs: dict[str, PlaybookParameter],
    sources: dict[str, tuple[str, str]],
) -> None:
    try:
        raw_val = float(ans.value)
    except (TypeError, ValueError):
        return

    src_tag = (f"user answer {q.id}", "measured")
    unit_in = (ans.unit or (q.default.unit if q.default else "") or "").strip()

    # Handle explicit percentage-to-complement/fraction mappings cleanly
    if q.id == "moisture_pct":
        params["DRY_SHARE"] = max(0.1, min(1.0, 1.0 - raw_val / 100.0))
        sources["DRY_SHARE"] = src_tag
        return
    if q.id == "el_efficiency_pct":
        params["EL_EFFICIENCY"] = max(0.0, min(0.95, raw_val / 100.0))
        sources["EL_EFFICIENCY"] = src_tag
        return
    if q.id == "recovery_pct":
        params["RECOVERY"] = max(0.05, min(1.0, raw_val / 100.0))
        sources["RECOVERY"] = src_tag
        return
    if q.id == "conversion_efficiency_pct":
        params["CONVERSION_EFFICIENCY"] = max(0.05, min(0.99, raw_val / 100.0))
        sources["CONVERSION_EFFICIENCY"] = src_tag
        return
    if q.id == "food_loss_pct":
        loss = max(0.0, min(0.90, raw_val / 100.0))
        params["FEEDSTOCK_KG_PER_KG"] = round(1.0 / max(0.1, 1.0 - loss), 4)
        sources["FEEDSTOCK_KG_PER_KG"] = src_tag
        return

    for target in q.affects:
        if target in param_defs:
            pdef = param_defs[target]
            val = raw_val
            if unit_in and pdef.unit and unit_in.lower() != pdef.unit.lower():
                try:
                    val = convert_agent_unit(raw_val, unit_in, pdef.unit)
                except ValueError:
                    val = raw_val
            params[target] = val
            sources[target] = src_tag


def resolve_session_parameters(
    session: AgentSession,
    archetype: ArchetypeSpec,
    playbook: Optional[PlaybookSpec] = None,
    *,
    store: Optional[DatabaseStore] = None,
    db_queries: Optional[list[str]] = None,
) -> ResolutionOutcome:
    """Resolve parameters, assumptions, boundary choices, and optional DB candidates respecting data_mode."""
    spec_params = list(archetype.parameters) + (list(playbook.parameters) if playbook else [])
    param_defs: dict[str, PlaybookParameter] = {p.name: p for p in spec_params}
    params: dict[str, float] = {p.name: float(p.value) for p in spec_params}
    sources: dict[str, tuple[str, str]] = {
        p.name: (p.source or f"{playbook.id if playbook else archetype.id}", "generic") for p in spec_params
    }

    questions: list[Question] = list(playbook.questions if playbook else archetype.questions)
    q_by_id = {q.id: q for q in questions}
    ans_map = _answer_map(session.answers)

    boundary_region = session.boundary.region
    boundary_scope = session.boundary.scope
    assumptions: list[Assumption] = []
    resolved_flows: list[ResolvedFlow] = []
    answered_params: set[str] = set()

    # Determine effective values for visibility predicates (user answers take priority over defaults)
    effective_vals: dict[str, Any] = {}
    for q in questions:
        ans = ans_map.get(q.id)
        if ans is not None and ans.origin == "user":
            effective_vals[q.id] = ans.value
        elif q.default is not None:
            effective_vals[q.id] = q.default.value

    def _is_visible(q: Question) -> bool:
        if not q.visible_if:
            return True
        for dep_qid, allowed in q.visible_if.items():
            if str(effective_vals.get(dep_qid, "")) not in [str(x) for x in allowed]:
                return False
        return True

    # 1a. Record & apply defaults/unsure assumptions for visible questions lacking a user answer
    for q in questions:
        if not _is_visible(q):
            continue
        ans = ans_map.get(q.id)
        if ans is not None and ans.origin == "user":
            continue
        val: Any = ans.value if ans is not None else (q.default.value if q.default else None)
        if val is None:
            continue
        unit_str = (ans.unit if ans else None) or (q.default.unit if q.default else None) or ""
        src_str = (q.default.source if q.default else None) or f"archetype:{archetype.id}@{archetype.version}"
        aid = f"A{len(assumptions) + 1}"
        assumptions.append(
            Assumption(
                id=aid,
                text=q.text,
                value=val,
                unit=unit_str,
                why=q.why,
                source=src_str,
                effect=_effect_for_question(q),
            )
        )
        synth = Answer(qid=q.id, value=val, unit=unit_str, origin="default")
        if q.type == "choice":
            if q.id == "grid_region":
                boundary_region = str(val)
            elif q.id == "boundary_scope":
                boundary_scope = str(val)
            else:
                _apply_choice_rule(q.id, str(val), params, sources)
        elif q.type in {"number", "range"}:
            _apply_numeric_answer(q, synth, params, param_defs, sources)

    # 1b. Apply explicit user choice answers so route choices override default params
    for q in questions:
        ans = ans_map.get(q.id)
        if ans is None or ans.origin != "user" or q.type != "choice":
            continue
        if q.id == "grid_region":
            boundary_region = str(ans.value)
        elif q.id == "boundary_scope":
            boundary_scope = str(ans.value)
        else:
            _apply_choice_rule(q.id, str(ans.value), params, sources)

    # 1c. Apply explicit user numeric answers last so specific site measurements override route presets
    for q in questions:
        ans = ans_map.get(q.id)
        if ans is None or ans.origin != "user" or q.type not in {"number", "range"}:
            continue
        for tgt in q.affects:
            if tgt in param_defs:
                answered_params.add(tgt)
        _apply_numeric_answer(q, ans, params, param_defs, sources)

    # 2. Optional Database Candidate lookup (ONLY when data_mode != "no_database")
    selected_db: Optional[DbCandidate] = None
    candidates: list[DbCandidate] = []
    if session.data_mode == "hybrid":
        seeds = playbook.db_seeds if (playbook and playbook.db_seeds) else archetype.db_seeds
        queries = list(db_queries or [])
        prefer_geo: list[str] = ["GLO", "RER", "IN", "US"]
        prefer_unit: Optional[str] = session.functional_unit.unit
        for s in seeds:
            queries.extend(s.queries)
            if isinstance(s.prefer.get("geography"), list):
                prefer_geo = list(s.prefer["geography"])
            if s.prefer.get("unit"):
                prefer_unit = str(s.prefer["unit"])
        if not queries and session.functional_unit.product:
            queries = [session.functional_unit.product]

        if session.selected_db_ref is not None:
            selected_db = session.selected_db_ref
            candidates = list(session.db_candidates) or [session.selected_db_ref]
        elif queries:
            candidates = rank_db_candidates(
                queries,
                data_mode=session.data_mode,
                prefer_geo=prefer_geo,
                prefer_unit=prefer_unit,
                store=store,
                limit=6,
            )
            if candidates and candidates[0].score >= 0.80:
                selected_db = candidates[0]

    # 3. Record resolved provenance trace entries
    for pname, pval in params.items():
        pdef = param_defs.get(pname)
        src_desc, _dtype = sources.get(pname, ("assumption", "generic"))
        origin = "user" if pname in answered_params else ("calculated" if "stoichiometry" in src_desc else "assumption")
        resolved_flows.append(
            ResolvedFlow(
                flow=pname,
                amount=float(pval),
                unit=pdef.unit if pdef else "",
                origin=origin,  # type: ignore[arg-type]
                ref=src_desc,
            )
        )

    return ResolutionOutcome(
        params=params,
        param_sources=sources,
        assumptions=assumptions,
        resolved_flows=resolved_flows,
        boundary_region=boundary_region,
        boundary_scope=boundary_scope,
        selected_db_ref=selected_db,
        db_candidates=candidates,
    )
