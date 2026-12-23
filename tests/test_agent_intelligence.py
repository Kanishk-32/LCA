"""Tests for Round 5 LCA Agent intelligence upgrades.

Covers intent/grid/product/BOM parsing fixes, result-aware Q&A, non-destructive
'what-if' simulations, direct natural-language edits with impact deltas, and the
removal of the silent add_credit fallback.
"""
from __future__ import annotations

import pytest

from ecolens.agent.intent import parse_intent
from ecolens.agent.orchestrator import process_turn
from ecolens.agent.schemas import AgentTurnRequest
from ecolens.agent.structure import _infer_edit_from_instruction


# --- Intent, grid, product name, scope & BOM fixes --------------------------


def test_can_verb_never_triggers_calcium_ammonium_nitrate() -> None:
    res = parse_intent("Can you model 1 tonne of urea in India?")
    assert res.fertilizer_profile is not None
    assert res.fertilizer_profile.route == "N1_UREA"
    assert res.grid_region == "india"
    assert "can you" not in res.product_name.lower()
    assert res.product_name.lower() == "urea"

    # Explicit uppercase acronym CAN still classifies as N2_AN_CAN.
    can_res = parse_intent("Model 1 t of CAN fertilizer in Germany")
    assert can_res.fertilizer_profile is not None
    assert can_res.fertilizer_profile.route == "N2_AN_CAN"
    assert can_res.grid_region == "germany"


@pytest.mark.parametrize(
    ("prompt", "expected_region"),
    [
        ("1 kWh electricity in France", "france"),
        ("1 kWh electricity in Germany", "germany"),
        ("1 kWh electricity in the UK", "united_kingdom"),
        ("1 kWh electricity in Japan", "japan"),
        ("1 kWh electricity in Australia", "australia"),
        ("1 kWh electricity in Canada", "canada"),
        ("1 kWh electricity in South Korea", "south_korea"),
        ("1 kWh electricity in South Africa", "south_africa"),
        ("1 kWh electricity in Switzerland", "switzerland_bafu"),
        ("1 t coffee beans roasted in Brazil", "brazil_bafu"),
        ("10 kg widget in Europe", "europe"),
        ("1 kg widget with renewable power", "renewable"),
    ],
)
def test_grid_detection_uses_national_grid_factors(prompt: str, expected_region: str) -> None:
    assert parse_intent(prompt).grid_region == expected_region


def test_product_name_strips_conversational_wrappers_and_trailing_clauses() -> None:
    assert parse_intent("What is the carbon footprint of 1 kWh electricity in Germany?").product_name.lower() == "electricity"
    assert parse_intent("I want to compare grey vs green ammonia for 1000 kg").product_name.lower() == "grey vs green ammonia"
    assert parse_intent("Model 500 kg of steel beam cradle to grave").product_name.lower() == "steel beam"
    npk = parse_intent("Model 1 t of NPK 15-15-15 with wet climate and NBPT inhibitor")
    assert npk.product_name == "NPK 15-15-15"
    assert npk.scope == "cradle_to_grave"


def test_explicit_cradle_to_gate_overrides_agronomic_scope_hint() -> None:
    res = parse_intent("Model 1 t urea cradle-to-gate with wet climate")
    assert res.scope == "cradle_to_gate"


def test_bom_matches_space_variant_of_hyphenated_trigger() -> None:
    res = parse_intent("10 kg lithium ion battery for EV")
    assert res.bom_id == "lithium_ion_battery"


def test_unrecognized_structure_edit_does_not_silently_add_credit() -> None:
    req = _infer_edit_from_instruction("tell me a joke about carbon")
    assert req.operation is None


# --- Result-aware Q&A, what-if simulator & direct NL edits ------------------


def _build_solved_session(prompt: str = "1 t urea in India, no database"):
    r1 = process_turn(AgentTurnRequest(action="start", user_input=prompt, data_mode="no_database"))
    r2 = process_turn(AgentTurnRequest(action="approve_plan", session=r1.session))
    # Skip remaining questions to reach a solved diagram
    sess = r2.session
    if sess.phase != "result":
        r3 = process_turn(AgentTurnRequest(action="skip_default", session=sess))
        return r3
    return r2


def test_result_aware_qa_answers_with_real_numbers() -> None:
    solved = _build_solved_session("10 kg vertical mushroom farm with cold storage, no database")
    assert solved.diagram is not None
    assert solved.session.phase == "result"

    hotspot = process_turn(
        AgentTurnRequest(action="modify_structure", session=solved.session, user_input="What is my biggest hotspot?")
    )
    assert hotspot.diagram == solved.diagram
    assert any("%)" in m.text for m in hotspot.messages)

    scope_ans = process_turn(
        AgentTurnRequest(action="modify_structure", session=solved.session, user_input="Show my Scope 2 breakdown")
    )
    assert scope_ans.diagram == solved.diagram
    assert any("scope" in m.text.lower() for m in scope_ans.messages)

    # Bare conceptual question still gets glossary reply, not a diagram mutation.
    gloss = process_turn(
        AgentTurnRequest(action="modify_structure", session=solved.session, user_input="What is Scope 2?")
    )
    assert gloss.diagram == solved.diagram
    assert any("scope 2" in m.text.lower() for m in gloss.messages)

    reduce_ans = process_turn(
        AgentTurnRequest(action="modify_structure", session=solved.session, user_input="How can I reduce emissions?")
    )
    assert reduce_ans.diagram == solved.diagram
    assert any("target" in m.text.lower() or "lever" in m.text.lower() for m in reduce_ans.messages)

    assumptions = process_turn(
        AgentTurnRequest(action="modify_structure", session=solved.session, user_input="What assumptions did you make?")
    )
    assert assumptions.diagram == solved.diagram
    assert any("grade" in m.text.lower() for m in assumptions.messages)


def test_what_if_simulation_solves_delta_without_mutating_canvas() -> None:
    solved = _build_solved_session("10 kg vertical mushroom farm with cold storage in India, no database")
    assert solved.diagram is not None
    orig_grid = solved.diagram.project.grid_region

    sim = process_turn(
        AgentTurnRequest(
            action="modify_structure",
            session=solved.session,
            user_input="What if I switch to France grid?",
        )
    )
    assert sim.diagram is not None
    assert sim.diagram.project.grid_region == orig_grid  # non-destructive!
    joined = "\n".join(m.text for m in sim.messages)
    assert "what-if" in joined.lower()
    assert "→" in joined
    assert "france" in joined.lower()


def test_direct_nl_edits_mutate_resolve_and_report_delta() -> None:
    solved = _build_solved_session("10 kg vertical mushroom farm with cold storage in India, no database")
    assert solved.diagram is not None

    # 1. Switch grid to France
    r_grid = process_turn(
        AgentTurnRequest(action="modify_structure", session=solved.session, user_input="Switch grid to France")
    )
    assert r_grid.diagram is not None
    assert r_grid.diagram.project.grid_region == "france"
    assert any("impact change:" in m.text.lower() for m in r_grid.messages)

    # 2. Switch LCIA method to ReCiPe
    r_method = process_turn(
        AgentTurnRequest(action="modify_structure", session=r_grid.session, user_input="Switch to ReCiPe")
    )
    assert r_method.diagram is not None
    assert r_method.diagram.project.method == "recipe2016_climate_change"

    # 3. Scale functional unit
    r_fu = process_turn(
        AgentTurnRequest(action="modify_structure", session=r_method.session, user_input="Scale to 20 kg")
    )
    assert r_fu.diagram is not None
    assert r_fu.diagram.project.functional_unit.amount == pytest.approx(20.0)
    assert any("impact change:" in m.text.lower() for m in r_fu.messages)

    # 4. Reduce electricity by 50%
    r_elec = process_turn(
        AgentTurnRequest(action="modify_structure", session=r_fu.session, user_input="Reduce electricity by 50%")
    )
    assert r_elec.diagram is not None
    assert any("scaled" in m.text.lower() and "electricity" in m.text.lower() for m in r_elec.messages)

    # 5. Add then remove recycling credit
    r_add = process_turn(
        AgentTurnRequest(action="modify_structure", session=r_elec.session, user_input="Add recycling credit")
    )
    assert any(e.avoided for e in r_add.diagram.edges)
    r_rm = process_turn(
        AgentTurnRequest(action="modify_structure", session=r_add.session, user_input="Remove recycling credit")
    )
    assert not any(e.avoided for e in r_rm.diagram.edges)

    # 6. Unrecognized message does NOT add a recycling credit
    r_unknown = process_turn(
        AgentTurnRequest(action="modify_structure", session=r_rm.session, user_input="blah blah random words")
    )
    assert not any(e.avoided for e in r_unknown.diagram.edges)
