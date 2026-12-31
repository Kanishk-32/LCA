"""Regression tests for agent planning and scientific-correctness fixes."""
from __future__ import annotations

import pytest

from ecolens.agent.intent import parse_intent
from ecolens.agent.orchestrator import process_turn
from ecolens.agent.schemas import AgentTurnRequest


def _start(prompt: str):
    return process_turn(AgentTurnRequest(action="start", data_mode="no_database", user_input=prompt))


def _solve(prompt: str):
    started = _start(prompt)
    return process_turn(AgentTurnRequest(action="skip_default", session=started.session))


def test_battery_manufacturing_is_not_energy_generation() -> None:
    intent = parse_intent("Build an LCA for a 75 kWh LFP battery in India")
    assert intent.archetype_id == "manufacturing_product"
    assert intent.functional_unit.amount == pytest.approx(75.0)
    assert intent.functional_unit.unit == "kWh"

    started = _start("Build an LCA for a 75 kWh LFP battery in India")
    question_ids = {q.id for q in started.review_questions}
    assert "energy_carrier" not in question_ids
    assert "conversion_efficiency_pct" not in question_ids


def test_energy_storage_battery_operation_keeps_energy_archetype() -> None:
    intent = parse_intent("Evaluate a grid-scale LFP battery storage system per MWh discharged")
    assert intent.archetype_id == "energy_and_electricity"


def test_bare_battery_prompt_is_clarified_not_modeled() -> None:
    started = _start("battery")
    assert started.session.interaction_kind == "clarify"
    assert started.session.phase == "clarify"
    assert len(started.session.clarify_options) >= 3
    assert any("battery" in option.lower() for option in started.session.clarify_options)


def test_prompt_region_and_scope_survive_question_defaults() -> None:
    started = _start("1 kg lithium battery in Germany")
    assert started.session.boundary.region == "germany"
    assert "grid_region" not in {q.id for q in started.review_questions}
    solved = process_turn(AgentTurnRequest(action="skip_default", session=started.session))
    assert solved.session.boundary.region == "germany"
    assert solved.session.diagram is not None
    assert solved.session.diagram.project.grid_region == "germany"

    battery_pack = _start("Build an LCA for a 75 kWh EV battery pack from cell manufacturing to recycling in India")
    assert battery_pack.session.boundary.region == "india"
    assert battery_pack.session.boundary.scope == "cradle_to_cradle"
    solved_pack = process_turn(AgentTurnRequest(action="skip_default", session=battery_pack.session))
    assert solved_pack.session.diagram is not None
    assert solved_pack.session.diagram.project.grid_region == "india"
    assert solved_pack.session.diagram.project.scope == "cradle_to_cradle"


def test_battery_prompt_names_strip_trailing_context_clauses() -> None:
    intent = parse_intent("Build an LCA for a 75 kWh EV battery pack from cell manufacturing to recycling in India")
    assert intent.product_name.lower() == "ev battery pack"
    manufactured = parse_intent("Build an LCA for a 75 kWh EV battery manufactured in India")
    assert manufactured.product_name.lower() == "ev battery"


def test_ammonia_route_builds_ammonia_not_urea() -> None:
    solved = _solve("1 t ammonia in India")
    assert solved.diagram is not None
    assert solved.session.qa is not None
    assert solved.session.playbook_id == "fertilizer_nitrogen"
    assert solved.diagram.project.name == "Ammonia Synthesis (SMR + Haber-Bosch)"
    assert "ammonia" in {edge.flow for edge in solved.diagram.edges}
    assert "urea" not in {edge.flow for edge in solved.diagram.edges}
    assert not any(node.id in {"urea_plant", "field_app"} for node in solved.diagram.nodes)
    assert 1200.0 <= float(solved.explanation["impact_per_unit"]) <= 4000.0
    assert next(g for g in solved.session.qa.gates if g.id == "G-REACH").status == "pass"


def test_electrolytic_ammonia_removes_natural_gas_train() -> None:
    solved = _solve("1 kg green ammonia via electrolysis in Europe")
    assert solved.diagram is not None
    assert solved.diagram.project.name == "Ammonia Synthesis (Electrolysis + Haber-Bosch)"
    assert "urea" not in {edge.flow for edge in solved.diagram.edges}
    assert "natural_gas" not in {edge.flow for edge in solved.diagram.edges}
    assert "co2_fossil" not in {edge.flow for edge in solved.diagram.edges}
    assert not any(node.id == "ng_supply" for node in solved.diagram.nodes)


def test_ammonia_field_application_fails_closed() -> None:
    with pytest.raises(ValueError, match="Field application and end-of-life ammonia"):
        _solve("1 t ammonia field application in India")


def test_ammonia_respects_user_answers_and_keeps_formulas() -> None:
    from ecolens.agent.schemas import Answer

    started = _start("1 t ammonia in India")
    elec_answered = process_turn(
        AgentTurnRequest(
            action="answer",
            session=started.session,
            answer=Answer(qid="h2_feedstock", value="electrolysis", origin="user"),
        )
    )
    elec_solved = process_turn(AgentTurnRequest(action="skip_default", session=elec_answered.session))
    assert elec_solved.diagram is not None
    assert elec_solved.diagram.project.name == "Ammonia Synthesis (Electrolysis + Haber-Bosch)"
    assert not any(node.id == "ng_supply" for node in elec_solved.diagram.nodes)
    assert "co2_fossil" not in {e.flow for e in elec_solved.diagram.edges}
    grid_edge = next(e for e in elec_solved.diagram.edges if e.flow == "electricity_grid")
    assert grid_edge.amount == pytest.approx(9500.0)
    assert grid_edge.formula == "ELECTRICITY_KWH_PER_T"

    custom_answered = process_turn(
        AgentTurnRequest(
            action="answer",
            session=started.session,
            answers_batch=[
                Answer(qid="h2_feedstock", value="blue_ccs", origin="user"),
                Answer(qid="plant_electricity_kwh", value=500.0, unit="kWh", origin="user"),
                Answer(qid="direct_process_co2", value=250.0, unit="kg", origin="user"),
            ],
        )
    )
    custom_solved = process_turn(AgentTurnRequest(action="skip_default", session=custom_answered.session))
    assert custom_solved.diagram is not None
    by_flow = {e.flow: e for e in custom_solved.diagram.edges}
    assert by_flow["natural_gas"].formula == "NG_M3_PER_T"
    assert by_flow["electricity_grid"].amount == pytest.approx(500.0)
    assert by_flow["electricity_grid"].formula == "ELECTRICITY_KWH_PER_T"
    assert by_flow["co2_fossil"].amount == pytest.approx(250.0)
    assert by_flow["co2_fossil"].formula == "NH3_CO2_VENT_KG_PER_T"
    assert "no CCS capture credit applied" not in (by_flow["co2_fossil"].source or "")


def test_ammonia_blue_ccs_without_user_co2_discloses_missing_credit() -> None:
    from ecolens.agent.schemas import Answer

    started = _start("1 t ammonia in India")
    blue_answered = process_turn(
        AgentTurnRequest(
            action="answer",
            session=started.session,
            answer=Answer(qid="h2_feedstock", value="blue_ccs", origin="user"),
        )
    )
    blue_solved = process_turn(AgentTurnRequest(action="skip_default", session=blue_answered.session))
    assert blue_solved.diagram is not None
    co2_edge = next(e for e in blue_solved.diagram.edges if e.flow == "co2_fossil")
    assert co2_edge.amount == pytest.approx(1800.0)
    assert "no CCS capture credit applied" in (co2_edge.source or "")


def test_region_hints_cover_turkiye_and_avoid_substring_false_positives() -> None:
    turkiye = _start("1 kg lithium battery in Turkiye")
    assert turkiye.session.boundary.region == "turkey"
    assert "grid_region" not in {q.id for q in turkiye.review_questions}

    # "fluke" contains "uk" and "renewable backsheet" contains "renewable": neither specifies a grid.
    from ecolens.agent.questions import _question_already_satisfied_by_prompt
    from ecolens.agent.schemas import AgentSession, BoundaryDraft, Question

    grid_q = Question(id="grid_region", text="Grid region?", type="choice")
    fluke_sess = AgentSession(
        session_id="s1",
        prompt="1 kg battery in fluke lab",
        boundary=BoundaryDraft(region="india"),
    )
    assert not _question_already_satisfied_by_prompt(grid_q, fluke_sess)
    renewable_sess = AgentSession(
        session_id="s2",
        prompt="1 m2 solar panel with renewable backsheet",
        boundary=BoundaryDraft(region="india"),
    )
    assert not _question_already_satisfied_by_prompt(grid_q, renewable_sess)
    us_sess = AgentSession(
        session_id="s3",
        prompt="1 kg steel in the U.S.",
        boundary=BoundaryDraft(region="united_states"),
    )
    assert _question_already_satisfied_by_prompt(grid_q, us_sess)


def test_structured_trace_records_plan_and_qa_outcomes() -> None:
    solved = _solve("1 t granular urea cradle-to-grave in India")
    plan_step = next(step for step in solved.session.log if step.step == "intent_and_plan")
    solve_step = next(step for step in solved.session.log if step.step == "solve_and_qa")
    assert plan_step.phase == "plan"
    assert plan_step.status == "ok"
    assert plan_step.details["playbook_id"] == "fertilizer_nitrogen"
    assert plan_step.details["functional_unit"]["unit"] == "t"
    assert solve_step.phase == "result"
    assert solve_step.details["grade"] == solved.session.qa.grade
    assert solve_step.details["gates"]["G-REACH"] == "pass"
    assert solve_step.details["provenance"]["coverage_pct"] == 100.0
    assert solve_step.details["impact"]["per_unit"] > 0.0


def test_ammonia_cradle_to_cradle_fails_closed() -> None:
    assert parse_intent("1 t ammonia cradle-to-cradle in Europe").scope == "cradle_to_cradle"
    with pytest.raises(ValueError, match="Field application and end-of-life ammonia"):
        _solve("1 t ammonia cradle-to-cradle in Europe")


def test_ammonia_electrolysis_skips_bogus_post_step_even_on_smr_override() -> None:
    from ecolens.agent.schemas import Answer

    green = _solve("1 t green ammonia via electrolysis in Europe")
    assert green.diagram is not None
    assert not any(node.id == "electrolysis_step" for node in green.diagram.nodes)
    assert any(
        e.source_node == "ammonia_plant" and e.target_node == "product_out" and e.flow == "ammonia"
        for e in green.diagram.edges
    )

    started = _start("1 t green ammonia via electrolysis in Europe")
    smr_ans = process_turn(
        AgentTurnRequest(
            action="answer",
            session=started.session,
            answer=Answer(qid="h2_feedstock", value="smr", origin="user"),
        )
    )
    smr_solved = process_turn(AgentTurnRequest(action="skip_default", session=smr_ans.session))
    assert smr_solved.diagram is not None
    assert smr_solved.diagram.project.name == "Ammonia Synthesis (SMR + Haber-Bosch)"
    assert not any(node.id == "electrolysis_step" for node in smr_solved.diagram.nodes)
    assert any(node.id == "ng_supply" for node in smr_solved.diagram.nodes)


def test_us_region_matching_and_solar_non_grid_modifier() -> None:
    from ecolens.agent.questions import _question_already_satisfied_by_prompt
    from ecolens.agent.schemas import AgentSession, BoundaryDraft, Question

    for prompt in ("1 kg steel in the U.S.", "1 kg steel in the u.s. grid", "1 kg steel in u.s.a."):
        intent = parse_intent(prompt)
        assert intent.grid_region == "united_states", prompt
        sess = AgentSession(session_id="s-us", prompt=prompt, boundary=BoundaryDraft(region=intent.grid_region))
        assert _question_already_satisfied_by_prompt(Question(id="grid_region", text="Grid?", type="choice"), sess)

    ammonia_us = _solve("1 t ammonia in the U.S.")
    assert ammonia_us.diagram is not None
    assert ammonia_us.diagram.project.grid_region == "united_states"

    pv_german_inv = _start("1 m2 crystalline silicon solar PV panel with german inverter")
    assert pv_german_inv.session.playbook_id == "crystalline_silicon_pv"
    assert pv_german_inv.session.boundary.region == "india"
    assert "grid_region" in {q.id for q in pv_german_inv.review_questions}


def test_lead_acid_battery_and_product_name_punctuation() -> None:
    assert parse_intent("1 kg lead-acid battery in USA").archetype_id == "manufacturing_product"
    assert parse_intent("1 kg sulfuric acid for battery").archetype_id == "chemical_and_materials"
    assert parse_intent("1 kg steel beam manufactured in the U.S.").product_name.lower() == "steel beam"
    assert (
        parse_intent("Build an LCA for a 75 kWh LFP battery pack, including recycling, in India").product_name.lower()
        == "lfp battery pack"
    )
