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


def test_inhibitor_additives_are_recognized_without_urea_substring_collision() -> None:
    # "urease" must not collide with the "urea" playbook trigger.
    urease_intent = parse_intent("NBPT urease inhibitor")
    assert urease_intent.playbook_id is None
    assert urease_intent.archetype_id == "chemical_and_materials"

    # Standalone NBPT/DCD (including common typo "Volatization") must not be rejected as gibberish
    # or unknown; they offer both urea+inhibitor and chemical-synthesis screening options.
    for prompt in ("Volatization Inhibitor (NBPT)", "Volatilization Inhibitor (NBPT)", "1 kg NBPT", "DCD nitrification inhibitor"):
        turn = process_turn(AgentTurnRequest(action="start", user_input=prompt, data_mode="no_database"))
        assert turn.session.interaction_kind == "clarify"
        assert turn.session.phase == "clarify"
        assert len(turn.session.clarify_options) >= 2
        assert any("inhibitor" in opt.lower() for opt in turn.session.clarify_options)

    # Selecting the synthesis option builds a chemical_and_materials screening model without looping.
    synth = process_turn(
        AgentTurnRequest(action="start", user_input="1 kg NBPT chemical synthesis (no database)", data_mode="no_database")
    )
    assert synth.session.phase == "plan"
    assert synth.session.archetype_id == "chemical_and_materials"
    assert synth.session.plan is not None


def test_nitroprotec_nbpt_duo_and_dmpp_are_distinguished_cleanly() -> None:
    # Standalone prompts describe the exact additive(s), not the wrong molecule.
    nbpt_t = process_turn(AgentTurnRequest(action="start", user_input="1 t NitroProtec Volatilization Inhibitor (NBPT)", data_mode="no_database"))
    assert "NBPT" in nbpt_t.messages[0].text and "DCD" not in nbpt_t.messages[0].text

    duo_t = process_turn(AgentTurnRequest(action="start", user_input="1 t NitroProtec duo Volatilization and Nitrification Inhibitor (NBPT + DCD)", data_mode="no_database"))
    assert "NBPT" in duo_t.messages[0].text and "DCD" in duo_t.messages[0].text
    assert "dual" in duo_t.messages[0].text.lower()

    dmpp_t = process_turn(AgentTurnRequest(action="start", user_input="1 t NitroProtec Pro Nitrification Inhibitor (DMPP)", data_mode="no_database"))
    assert "DMPP" in dmpp_t.messages[0].text and "3,4-dimethylpyrazole" in dmpp_t.messages[0].text
    assert "DCD" not in dmpp_t.messages[0].text

    # Treated urea parses DMPP directly even without the words "nitrification inhibitor".
    dmpp_urea = parse_intent("1 t granular urea with DMPP")
    assert dmpp_urea.fertilizer_profile is not None
    assert dmpp_urea.fertilizer_profile.inhibitor_mode == "dcd_nitrification"
    assert dmpp_urea.scope == "cradle_to_grave"

    duo_urea = parse_intent("1 t granular urea with NBPT + DMPP")
    assert duo_urea.fertilizer_profile is not None
    assert duo_urea.fertilizer_profile.inhibitor_mode == "double_inhibitor"
    assert duo_urea.scope == "cradle_to_grave"


def test_generic_chemical_synthesis_scales_per_kg_to_tonne_and_uses_thermal_energy() -> None:
    kg_res = _build_solved_session("1 kg NBPT chemical synthesis cradle-to-gate (no database)")
    t_res = _build_solved_session("1 t NBPT chemical synthesis cradle-to-gate (no database)")
    assert kg_res.diagram is not None and t_res.diagram is not None
    kg_val = float(kg_res.explanation["impact_per_unit"])
    t_val = float(t_res.explanation["impact_per_unit"])
    assert t_val == pytest.approx(kg_val * 1000.0, rel=1e-3)
    # Must wire thermal_energy in MJ instead of falling back to FEEDSTOCK_RATIO m3 natural_gas.
    assert any(e.flow == "thermal_energy" and e.unit == "MJ" for e in kg_res.diagram.edges)
    assert not any(e.flow == "natural_gas" for e in kg_res.diagram.edges)
    # Mass balance should be within 5% (1.05 kg raw_material -> 1.00 kg product).
    bal_gate = next(g for g in kg_res.qa.gates if g.id == "G-BALANCE")
    assert bal_gate.status == "pass"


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
        AgentTurnRequest(action="modify_structure", session=r_elec.session, structure_edit={
            "operation": "add_credit", "recovered_kg": 0.5, "substitution_ratio": 0.6,
            "displaced_flow": "aluminum_ingot", "evidence": "Test recycling log",
        })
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


# --- Regression tests for the 6 critical model/QA bugs ----------------------


def test_fertilizer_playbooks_have_no_duplicate_nodes_and_solve_cleanly() -> None:
    # 1. Urea cradle-to-grave: no duplicate field nodes, realistic ~4,500 kg CO2e/t (not 208.5!)
    urea_c2g = _build_solved_session("1 t granular urea cradle-to-grave")
    assert urea_c2g.diagram is not None and urea_c2g.qa is not None
    assert urea_c2g.done is True
    assert next(g for g in urea_c2g.qa.gates if g.id == "G-REACH").status == "pass"
    assert 3500.0 <= float(urea_c2g.explanation["impact_per_unit"]) <= 6000.0
    assert len([n for n in urea_c2g.diagram.nodes if "field" in n.id]) == 1

    # 2. Default cradle-to-gate scope no longer ends Blocked for urea, NPK, or organic
    for prompt, lo, hi in (
        ("1 t granular urea", 900.0, 2500.0),
        ("1 t NPK 15-15-15", 600.0, 1500.0),
        ("1 t digestate organic fertilizer", 50.0, 500.0),
    ):
        res = _build_solved_session(prompt)
        assert res.diagram is not None and res.qa is not None, prompt
        assert res.qa.grade != "Blocked", f"{prompt} was Blocked: {res.qa.reasons}"
        assert res.done is True, prompt
        assert next(g for g in res.qa.gates if g.id == "G-REACH").status == "pass", prompt
        assert lo <= float(res.explanation["impact_per_unit"]) <= hi, prompt


def test_can_and_an_build_honest_an_can_models_not_urea() -> None:
    for prompt, expected_label, expect_limestone in (
        ("1 t CAN fertilizer cradle-to-grave", "Calcium Ammonium Nitrate", True),
        ("1 t ammonium nitrate cradle-to-grave", "Ammonium Nitrate", False),
    ):
        res = _build_solved_session(prompt)
        assert res.diagram is not None and res.qa is not None
        assert res.done is True
        assert expected_label in res.diagram.project.name
        assert next(g for g in res.qa.gates if g.id == "G-REACH").status == "pass"
        # AN/CAN must not carry urea flow or urea hydrolysis CO2 in the field stage.
        assert not any(e.flow == "urea" for e in res.diagram.edges)
        assert any(e.flow == "ammonium_nitrate" for e in res.diagram.edges)
        assert not any(e.source_node == "field_app" and e.flow == "co2_fossil" for e in res.diagram.edges)
        assert any(n.id == "limestone_filler" for n in res.diagram.nodes) is expect_limestone
        assert 1500.0 <= float(res.explanation["impact_per_unit"]) <= 5000.0


def test_pv_cradle_to_grave_solves_without_m2_to_kg_error() -> None:
    res = _build_solved_session("1 m2 crystalline silicon solar PV panel cradle-to-grave")
    assert res.diagram is not None and res.qa is not None
    assert res.qa.grade != "Blocked", res.qa.reasons
    assert res.done is True
    assert next(g for g in res.qa.gates if g.id == "G-REACH").status == "pass"
    assert 150.0 <= float(res.explanation["impact_per_unit"]) <= 350.0


def test_cement_wires_kiln_heat_and_realistic_limestone_factor() -> None:
    res = _build_solved_session("1 t CEM I cement")
    assert res.diagram is not None and res.qa is not None
    assert res.done is True
    assert next(g for g in res.qa.gates if g.id == "G-REACH").status == "pass"
    # Kiln thermal energy must be wired directly into the clinker kiln node.
    kiln_heat = [
        e for e in res.diagram.edges
        if e.target_node == "conc_clinker_kiln" and e.flow == "thermal_energy" and e.unit == "MJ"
    ]
    assert kiln_heat and kiln_heat[0].amount == pytest.approx(3400.0, rel=1e-2)
    # Limestone raw meal uses lime_caco3 (0.015 kg CO2e/kg), not generic raw_material (1.8).
    assert any(e.flow == "lime_caco3" for e in res.diagram.edges)
    # Total CEM I Portland cement cradle-to-gate lands in realistic ~750-980 kg CO2e/t range.
    assert 750.0 <= float(res.explanation["impact_per_unit"]) <= 980.0


def test_reachability_qa_gate_blocks_disconnected_process_nodes() -> None:
    from ecolens.agent.qa import run_qa_gates
    from ecolens.models import Node

    solved = _build_solved_session("1 t granular urea")
    assert solved.diagram is not None
    broken_diag = solved.diagram.model_copy(
        update={
            "nodes": list(solved.diagram.nodes)
            + [Node(id="orphan_process", type="process", name="Disconnected Step", stage="gate")]
        }
    )
    qa = run_qa_gates(solved.session, broken_diag, run_mc=False)
    reach = next(g for g in qa.gates if g.id == "G-REACH")
    assert reach.status == "fail"
    assert "orphan_process" in reach.details["unreachable_core"]
    assert qa.grade == "Blocked"
