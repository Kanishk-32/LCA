from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from ecolens.agent.bom import match_bom_recipe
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
    boundary_region: str = "global_average"
    boundary_scope: str = "cradle_to_gate"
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
            return "landfill"
        if "compost" in low or "anaerobic" in low:
            return "composting_anaerobic"
        if "recycling" in low or "mrf" in low:
            return "recycling_mrf"
    return None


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
    elif qid == "production_system":
        if choice_val == "controlled_env":
            params["FEEDSTOCK_KG_PER_KG"] = 1.08
            params["PROCESS_ELECTRICITY"] = 9.5
            params["THERMAL_ENERGY_MJ_PER_KG"] = 2.0
            params["DIRECT_CO2_KG"] = 0.12
            sources["FEEDSTOCK_KG_PER_KG"] = src_tag
            sources["PROCESS_ELECTRICITY"] = ("indoor/vertical climate & lighting electricity", "estimated")
            sources["DIRECT_CO2_KG"] = ("controlled environment direct scope-1 emissions", "estimated")
        elif choice_val == "open_field":
            params["PROCESS_ELECTRICITY"] = 0.6
            params["THERMAL_ENERGY_MJ_PER_KG"] = 1.8
            params["DIRECT_CO2_KG"] = 0.45
            sources["DIRECT_CO2_KG"] = ("open-field diesel & N2O screening emissions", "estimated")
        elif choice_val == "livestock_dairy":
            params["FEEDSTOCK_KG_PER_KG"] = 3.2
            params["PROCESS_ELECTRICITY"] = 1.8
            params["DIRECT_CO2_KG"] = 2.8
            sources["FEEDSTOCK_KG_PER_KG"] = ("feed conversion screening ratio", "estimated")
            sources["DIRECT_CO2_KG"] = ("enteric & manure CH4/N2O screening CO2e", "estimated")
    elif qid == "energy_carrier":
        if choice_val in {"solar_wind", "hydro_nuclear"}:
            params["CONVERSION_EFFICIENCY"] = 1.0
            params["THERMAL_ENERGY_MJ_PER_KG"] = 0.0
            params["DIRECT_CO2_KG"] = 0.015
            sources["DIRECT_CO2_KG"] = ("renewable O&M and embodied balance-of-plant", "estimated")
        elif choice_val == "coal":
            params["FUEL_CO2_PER_MJ"] = 0.0946
            sources["FUEL_CO2_PER_MJ"] = ("IPCC coal combustion factor", "generic")
        elif choice_val == "natural_gas":
            params["FUEL_CO2_PER_MJ"] = 0.0561
            sources["FUEL_CO2_PER_MJ"] = ("IPCC natural gas combustion factor", "generic")
        elif choice_val == "biomass":
            params["FUEL_CO2_PER_MJ"] = 0.008
            sources["FUEL_CO2_PER_MJ"] = ("biomass supply & ash handling screening", "estimated")
    elif qid == "mining_route":
        if choice_val == "open_pit":
            params["ORE_TONNES_PER_KG"] = 0.15
            params["PROCESS_ELECTRICITY"] = 12.0
            params["DIRECT_CO2_KG"] = 8.0
        elif choice_val == "underground":
            params["ORE_TONNES_PER_KG"] = 0.05
            params["PROCESS_ELECTRICITY"] = 18.0
            params["DIRECT_CO2_KG"] = 4.5
        elif choice_val == "recycled_scrap":
            params["ORE_TONNES_PER_KG"] = 0.0
            params["FEEDSTOCK_KG_PER_KG"] = 1.05
            params["PROCESS_ELECTRICITY"] = 3.2
            params["DIRECT_CO2_KG"] = 0.8
        sources["ORE_TONNES_PER_KG"] = src_tag
    elif qid == "transport_mode":
        mode_ef = {"road_diesel": 0.095, "rail_electric": 0.028, "ocean_freight": 0.015, "air_freight": 0.602}
        if choice_val in mode_ef:
            params["FREIGHT_EF_PER_TKM"] = mode_ef[choice_val]
            sources["FREIGHT_EF_PER_TKM"] = src_tag
    elif qid == "pv_technology":
        pv_map = {
            "mono_si": (0.195, 1.0),
            "poly_si": (0.180, 0.85),
            "perc": (0.190, 0.95),
            "cigs": (0.160, 0.51),
            "cdte": (0.180, 0.16),
        }
        if choice_val in pv_map:
            eff, mult = pv_map[choice_val]
            params["EFFICIENCY"] = eff
            params["TECH_CELL_MULT"] = mult
            sources["EFFICIENCY"] = src_tag
            sources["TECH_CELL_MULT"] = (
                f"Singh et al. (2024) Table 3/9 benchmark for {choice_val}",
                "calculated",
            )
    elif qid == "treatment_method":
        if choice_val == "wte_incineration":
            params["FOSSIL_CARBON_FRACTION"] = 0.45
            params["ENERGY_RECOVERY"] = 0.25
        elif choice_val == "landfill":
            params["FOSSIL_CARBON_FRACTION"] = 0.12
            params["ENERGY_RECOVERY"] = 0.05
        elif choice_val == "composting_anaerobic":
            params["FOSSIL_CARBON_FRACTION"] = 0.03
            params["ENERGY_RECOVERY"] = 0.10
        elif choice_val == "recycling_mrf":
            params["FOSSIL_CARBON_FRACTION"] = 0.01
            params["ENERGY_RECOVERY"] = 0.50
        sources["FOSSIL_CARBON_FRACTION"] = src_tag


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
    if q.id == "recycled_share_pct":
        params["RECYCLED_SHARE"] = max(0.0, min(1.0, raw_val / 100.0))
        sources["RECYCLED_SHARE"] = src_tag
        return
    if q.id == "energy_recovery_pct":
        params["ENERGY_RECOVERY"] = max(0.0, min(0.95, raw_val / 100.0))
        sources["ENERGY_RECOVERY"] = src_tag
        return
    if q.id == "direct_process_co2":
        params["DIRECT_CO2_KG"] = max(0.0, raw_val)
        sources["DIRECT_CO2_KG"] = src_tag
        return
    if q.id == "plant_electricity_kwh":
        params["PROCESS_ELECTRICITY"] = max(0.0, raw_val)
        sources["PROCESS_ELECTRICITY"] = src_tag
        return
    if q.id.startswith("dyn_"):
        key = f"DYN_{q.id.upper()}"
        val = max(0.0, raw_val)
        def_u = (q.default.unit if q.default else "") or ""
        if unit_in and def_u and unit_in.lower() != def_u.lower():
            try:
                val = max(0.0, convert_agent_unit(val, unit_in, def_u))
            except ValueError:
                pass
        params[key] = val
        sources[key] = src_tag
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
        inferred = _infer_choice_from_prompt(q.id, session.prompt) if q.type == "choice" else None
        if ans is not None and ans.origin == "unsure":
            val: Any = ans.value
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
            f"inferred from prompt ('{val}')"
            if inferred is not None and val == inferred
            else ((q.default.source if q.default else None) or f"archetype:{archetype.id}@{archetype.version}")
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
            min_auto = 0.80 if playbook is not None else 0.65
            if candidates and candidates[0].score >= min_auto:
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
