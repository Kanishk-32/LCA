from __future__ import annotations

import math
from typing import Any, Optional

from pydantic import BaseModel, Field

from ecolens.agent.bom import match_bom_recipe
from ecolens.agent.calc import convert_agent_unit
from ecolens.agent.dbmatch import rank_db_candidates
from ecolens.agent.intent import fertilizer_profile_from_prompt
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
from ecolens.config import default_grid_region, default_scope_id
from ecolens.databases import DatabaseStore
from ecolens.engine.fertilizer_physics import (
    UREA_N_FRACTION,
    field_emission_parameters,
)


# Applied-N form each fertilizer playbook models. The form is pinned per playbook rather than
# taken from the prompt: `fertilizer_nitrogen` always models a urea product, so an AN prompt that
# lands on it must not inherit AN's lower FracGASF.
_FERTILIZER_FIELD_BASIS: dict[str, str] = {
    "fertilizer_nitrogen": "urea",
    "fertilizer_phosphate_potash_npk": "npk",
    "fertilizer_organic_bio": "organic",
}
_FERTILIZER_FIELD_SOURCE = (
    "IPCC (2019) stoichiometry Vol. 4 Ch. 11 via ecolens.engine.fertilizer_physics"
)


class ResolutionOutcome(BaseModel):
    """Resolved parameter environment, boundary overrides, assumptions, and DB provenance."""

    params: dict[str, float] = Field(default_factory=dict)
    param_sources: dict[str, tuple[str, str]] = Field(default_factory=dict)  # name -> (source, data_type)
    assumptions: list[Assumption] = Field(default_factory=list)
    resolved_flows: list[ResolvedFlow] = Field(default_factory=list)
    boundary_region: str = Field(default_factory=lambda: default_grid_region() or "global_average")
    boundary_scope: str = Field(default_factory=default_scope_id)
    emission_flows: dict[str, str] = Field(default_factory=dict)
    selected_db_ref: Optional[DbCandidate] = None
    db_candidates: list[DbCandidate] = Field(default_factory=list)


def _infer_choice_from_prompt(qid: str, prompt: str) -> Optional[str]:
    low = (prompt or "").lower()
    if qid == "production_system":
        if any(k in low for k in ("vertical", "indoor", "greenhouse", "hydroponic", "controlled environment")):
            return "controlled_env"
        if any(k in low for k in ("dairy", "livestock", "cattle", "beef", "milk", "cheese", "meat")):
            return "livestock_dairy"
    elif qid == "energy_carrier":
        if any(k in low for k in ("solar", "photovoltaic", "pv", "wind", "hydro", "nuclear", "renewable")):
            return "solar_wind"
        if "coal" in low:
            return "coal"
        if "biomass" in low or "biogas" in low:
            return "biomass"
    elif qid == "mining_route":
        if "underground" in low:
            return "underground"
        if "recycled" in low or "scrap" in low:
            return "recycled_scrap"
    elif qid == "transport_mode":
        if "rail" in low or "train" in low:
            return "rail_electric"
        if any(k in low for k in ("ship", "ocean", "sea", "maritime", "vessel")):
            return "ocean_freight"
        if any(k in low for k in ("air", "flight", "cargo plane")):
            return "air_freight"
    elif qid == "pv_technology":
        if "cdte" in low:
            return "cdte"
        if "cigs" in low:
            return "cigs"
        if "perc" in low:
            return "perc"
        if any(k in low for k in ("poly-si", "polysilicon", "polycrystalline", "multi-crystalline")):
            return "poly_si"
        if any(k in low for k in ("mono-si", "mono-silicon", "mono silicon", "monocrystalline")):
            return "mono_si"
    elif qid == "treatment_method":
        if "landfill" in low:
            return "sanitary_landfill"
        if "compost" in low or "anaerobic" in low or "digest" in low:
            return "composting_anaerobic"
        if "recycling" in low or "mrf" in low or "sorting" in low:
            return "mechanical_recycling"
        if "incineration" in low or "waste-to-energy" in low or "wte" in low or "burn" in low:
            return "incineration_wte"
    return None


# Choice ids must match the ids declared on the waste_and_combustion archetype's
# treatment_method question; these aliases keep sessions saved before the ids were
# unified working. The route values themselves live in data/starter/agent_defaults.csv.
_TREATMENT_ROUTE_ALIASES: dict[str, str] = {
    "wte_incineration": "incineration_wte",
    "recycling_mrf": "mechanical_recycling",
    "landfill": "sanitary_landfill",
}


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


def _apply_choice_rule(
    qid: str,
    choice_val: str,
    params: dict[str, float],
    sources: dict[str, tuple[str, str]],
    emission_flows: Optional[dict[str, str]] = None,
) -> None:
    """Apply route-question presets loaded from data/starter/agent_defaults.csv.

    Choice ids must match the ids declared on the archetype / playbook question,
    or a UI answer silently changes nothing. Legacy choice aliases are accepted
    for sessions saved before the ids were unified.
    """
    from ecolens.agent.loader import load_agent_defaults

    src_tag = (f"Screening preset: {qid}={choice_val}", "estimated")
    candidate_keys = [choice_val]
    if qid == "treatment_method":
        route = _TREATMENT_ROUTE_ALIASES.get(choice_val, choice_val)
        if route != choice_val:
            candidate_keys.append(route)
    rows: list[dict[str, Any]] = []
    defaults = load_agent_defaults()
    for key in candidate_keys:
        rows = defaults.get((qid, key)) or []
        if rows:
            break
    for row in rows:
        name = str(row["param"])
        params[name] = float(row["value"])
        source_text = str(row.get("source") or "").strip()
        if source_text:
            sources[name] = (source_text, str(row.get("data_type") or "estimated"))
        else:
            sources[name] = src_tag
        flow = str(row.get("flow") or "").strip()
        if flow and emission_flows is not None:
            emission_flows[name] = flow


def numeric_value(q: Question, ans: Answer) -> float:
    """Validate in the unit displayed by the question before applying any route rules."""
    try:
        value = float(ans.value)
    except (ValueError, TypeError):
        raise ValueError(f"{q.text} Enter a number or choose the documented default.") from None
    if isinstance(ans.value, bool) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{q.text} Enter a finite, non-negative quantity.")
    unit = (q.default.unit if q.default else None) or next(iter(q.unit_options), "")
    supplied = (ans.unit or unit).strip()
    if supplied != unit:
        if not supplied or not unit or unit == "%" or supplied == "%":
            raise ValueError(f"{q.text} Expected {unit}, not {supplied}.")
        try:
            value = convert_agent_unit(value, supplied, unit)
        except ValueError as exc:
            raise ValueError(f"{q.text} Cannot convert {supplied} to {unit}.") from exc
    if not math.isfinite(value) or (unit == "%" and value > 100):
        raise ValueError(f"{q.text} Invalid value in {unit}.")
    if ans.measured and not ans.evidence.strip():
        raise ValueError("Name the meter, record or document for this measurement.")
    return value


def _apply_numeric_answer(
    q: Question,
    ans: Answer,
    params: dict[str, float],
    param_defs: dict[str, PlaybookParameter],
    sources: dict[str, tuple[str, str]],
) -> None:
    # Normalize to the questionnaire basis first (e.g. MJ per kg of product
    # is entered in MJ, not as a conversion from energy to energy/mass).
    raw_val = numeric_value(q, ans)
    if ans.origin != "user":
        src_tag = ((q.default.source if q.default else "") or f"Screening default: {q.id}", "estimated")
    elif ans.measured and ans.evidence.strip():
        src_tag = (f"Measured {q.id}: {ans.evidence.strip()}", "measured")
    else:
        src_tag = (f"User estimate {q.id}: {ans.evidence.strip() or 'unverified'}", "estimated")

    targets = [name for name in q.affects if name in param_defs]
    unit_basis = (q.default.unit if q.default else None) or next(iter(q.unit_options), "")
    if unit_basis == "%":
        fraction = raw_val / 100.0
        if q.id == "moisture_pct":
            targets = ["DRY_SHARE"]
            raw_val = 1.0 - fraction
        elif q.id == "food_loss_pct":
            if fraction >= 1:
                raise ValueError("100% loss leaves no saleable output.")
            targets = ["FEEDSTOCK_KG_PER_KG"]
            raw_val = 1.0 / (1.0 - fraction)
        else:
            mapping = {"recycled_share_pct": "RECYCLED_SHARE", "energy_recovery_pct": "ENERGY_RECOVERY"}
            if q.id in mapping:
                targets = [mapping[q.id]]
            if q.id in {"conversion_efficiency_pct", "recovery_pct"} and not fraction:
                raise ValueError("A non-zero efficiency or recovery is required for this output.")
            raw_val = fraction
    if not targets and q.id == "direct_process_co2":
        targets = ["DIRECT_CO2_KG"]
    if not targets and q.id == "plant_electricity_kwh":
        targets = ["PROCESS_ELECTRICITY"]
    if q.id.startswith("dyn_"):
        targets = [f"DYN_{q.id.upper()}"]
    for target in targets:
        params[target] = raw_val
        sources[target] = src_tag


def _apply_fertilizer_field_physics(
    params: dict[str, float],
    sources: dict[str, tuple[str, str]],
    session: AgentSession,
    playbook: PlaybookSpec,
    scope: str,
) -> None:
    """Overwrite the playbook's declared field-emission parameters with physics-module values.

    The playbook JSON carries documented defaults and the structure of the field stage; the
    numbers come from the IPCC calculation so a diagram cannot carry hand-copied values that have
    drifted from ``fertilizer_physics``. Only cradle-to-grave runs have a field stage, and only
    parameter names the playbook declares are overwritten.
    """
    kind = _FERTILIZER_FIELD_BASIS.get(playbook.id)
    if kind is None or scope != "cradle_to_grave":
        return

    profile = fertilizer_profile_from_prompt(session.prompt)
    product_kg = 1000.0
    n_kg = p_kg = urea_kg = 0.0
    form = "urea"
    if kind == "urea":
        n_kg = float(params.get("N_CONTENT_FRAC", UREA_N_FRACTION)) * product_kg
        urea_kg = product_kg
    elif kind == "organic":
        form = "organic"
        n_kg = float(params.get("DIGESTATE_N_KG_PER_T", 20.0))
    else:  # compound NPK: nutrient content of the modelled grade (15-15-15 by default)
        n_kg = float(params.get("PRODUCT_N_CONTENT_FRAC", 0.15)) * product_kg
        p_kg = float(params.get("PRODUCT_P2O5_CONTENT_FRAC", 0.15)) * product_kg

    values = field_emission_parameters(
        n_applied_kg=n_kg,
        p2o5_applied_kg=p_kg,
        urea_applied_kg=urea_kg,
        climate_zone=profile.climate_zone if profile is not None else "temperate_default",
        fertilizer_form=form,
        inhibitor_mode=profile.inhibitor_mode if profile is not None else "none",
    )
    for name, value in values.items():
        if name in params:
            params[name] = round(float(value), 6)
            provenance = _FERTILIZER_FIELD_SOURCE
            quality = "calculated"
            if "P_RUNOFF" in name or "PO4" in name or "PHOSPHATE" in name:
                provenance = "Phosphate runoff placeholder (replace with catchment data)"
                quality = "estimated"
            elif profile and profile.inhibitor_mode != "none":
                provenance += "; inhibitor reduction placeholder, verify with site data"
                quality = "estimated"
            sources[name] = (provenance, quality)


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

    recipe = match_bom_recipe(session.prompt, session.functional_unit.product) if playbook is None else None
    if recipe is not None:
        recipe_src = (f"BOM recipe ({recipe.title})", "estimated")
        params.setdefault("PROCESS_ELECTRICITY", float(recipe.electricity_kwh))
        params["PROCESS_ELECTRICITY"] = float(recipe.electricity_kwh)
        sources["PROCESS_ELECTRICITY"] = recipe_src
        params["THERMAL_ENERGY_MJ_PER_KG"] = float(recipe.thermal_mj)
        sources["THERMAL_ENERGY_MJ_PER_KG"] = recipe_src
        params["TRANSPORT_DISTANCE"] = float(recipe.transport_km)
        sources["TRANSPORT_DISTANCE"] = recipe_src
        params["DIRECT_CO2_KG"] = float(recipe.direct_co2_kg)
        sources["DIRECT_CO2_KG"] = recipe_src

    questions: list[Question] = list(
        playbook.questions if playbook else (session.dynamic_questions or archetype.questions)
    )
    ans_map = _answer_map(session.answers)

    boundary_region = session.boundary.region
    boundary_scope = {
        "circular_recycling": "cradle_to_cradle",
        "service_operations": "cradle_to_gate",
    }.get(session.boundary.scope, session.boundary.scope)
    emission_flows: dict[str, str] = {}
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
        inferred = _infer_choice_from_prompt(q.id, session.prompt) if q.type == "choice" else None
        # Boundary questions must respect the scope/region already extracted from the request.
        # Applying their static defaults here would silently replace a stated region or boundary
        # (for example, "in Germany" becoming global_average).
        boundary_value: Any = None
        if ans is None or ans.origin != "user":
            if q.id == "grid_region" and boundary_region:
                boundary_value = boundary_region
            elif q.id == "boundary_scope" and boundary_scope:
                boundary_value = boundary_scope
        if ans is not None and ans.origin == "unsure":
            val: Any = ans.value
        elif boundary_value is not None:
            val = boundary_value
        elif inferred is not None:
            val = inferred
        elif ans is not None:
            val = ans.value
        else:
            val = q.default.value if q.default else None
        if val is None:
            continue
        unit_str = (ans.unit if ans else None) or (q.default.unit if q.default else None) or ""
        src_str = (
            "boundary/region extracted from the request"
            if boundary_value is not None
            else (
                f"inferred from prompt ('{val}')"
                if inferred is not None and val == inferred
                else ((q.default.source if q.default else None) or f"archetype:{archetype.id}@{archetype.version}")
            )
        )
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
                _apply_choice_rule(q.id, str(val), params, sources, emission_flows)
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
            _apply_choice_rule(q.id, str(ans.value), params, sources, emission_flows)

    # 1c. Apply explicit user numeric answers last so specific site measurements override route presets
    for q in questions:
        ans = ans_map.get(q.id)
        if ans is None or ans.origin != "user" or q.type not in {"number", "range"}:
            continue
        for tgt in q.affects:
            if tgt in param_defs:
                answered_params.add(tgt)
        if q.id == "plant_electricity_kwh":
            answered_params.add("PROCESS_ELECTRICITY")
        if q.id == "direct_process_co2":
            answered_params.add("DIRECT_CO2_KG")
        if q.id.startswith("dyn_"):
            answered_params.add(f"DYN_{q.id.upper()}")
        _apply_numeric_answer(q, ans, params, param_defs, sources)

    # 1d. Re-apply product-family recipe defaults AFTER archetype route presets. Without this,
    # a generic question default (e.g. mining_route=open_pit -> 12 kWh, 8 kg CO2) overwrites the
    # recipe's much more specific electricity/thermal/direct values. Explicit user answers win.
    if recipe is not None:
        recipe_params = {
            "PROCESS_ELECTRICITY": float(recipe.electricity_kwh),
            "THERMAL_ENERGY_MJ_PER_KG": float(recipe.thermal_mj),
            "TRANSPORT_DISTANCE": float(recipe.transport_km),
            "DIRECT_CO2_KG": float(recipe.direct_co2_kg),
        }
        for key, value in recipe_params.items():
            if key in answered_params:
                continue
            params[key] = value
            sources[key] = recipe_src

    # 1e. Fertilizer field emissions are recomputed from the physics module, so the playbook's
    #     static field parameters are templates, not the operative numbers.
    if playbook is not None:
        _apply_fertilizer_field_physics(params, sources, session, playbook, boundary_scope)

    # 2. Optional Database Candidate lookup (ONLY when data_mode != "no_database")
    selected_db: Optional[DbCandidate] = None
    candidates: list[DbCandidate] = []
    if session.data_mode == "hybrid":
        seeds = playbook.db_seeds if (playbook and playbook.db_seeds) else archetype.db_seeds
        queries = list(db_queries or [])
        seed_queries = [q for s in seeds for q in s.queries]
        prefer_geo: list[str] = ["GLO", "RER", "IN", "US"]
        prefer_unit: Optional[str] = session.functional_unit.unit
        product_query = (session.functional_unit.product or "").strip()
        if playbook is None and product_query:
            queries.append(product_query)
        elif playbook is not None:
            queries.extend(seed_queries)
        for s in seeds:
            if isinstance(s.prefer.get("geography"), list):
                prefer_geo = list(s.prefer["geography"])
            if s.prefer.get("unit") and playbook is not None:
                prefer_unit = str(s.prefer["unit"])
        if not queries:
            queries = seed_queries or ([product_query] if product_query else [])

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
            if not candidates and seed_queries and playbook is None:
                candidates = rank_db_candidates(
                    seed_queries,
                    data_mode=session.data_mode,
                    prefer_geo=prefer_geo,
                    prefer_unit=prefer_unit,
                    store=store,
                    limit=6,
                )
            # Suggestions are not verified references. Selection requires explicit acceptance.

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
        emission_flows=emission_flows,
        selected_db_ref=selected_db,
        db_candidates=candidates,
    )
