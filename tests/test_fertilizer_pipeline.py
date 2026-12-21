from __future__ import annotations

import pytest

from ecolens.agent.builder import assemble_playbook_diagram
from ecolens.agent.intent import parse_intent
from ecolens.agent.loader import load_archetypes, load_playbooks
from ecolens.agent.qa import run_qa_gates
from ecolens.agent.resolver import resolve_session_parameters
from ecolens.agent.schemas import AgentSession, BoundaryDraft, FunctionalUnitDraft
from ecolens.engine.fertilizer_physics import (
    UREA_HYDROLYSIS_CO2_KG_PER_T,
    compute_field_emissions,
    compute_nutrient_kpis,
    route_sanity_band_kg_per_t,
    solve_npk_blend,
)


def test_urea_hydrolysis_matches_ipcc_eq_11_13() -> None:
    assert UREA_HYDROLYSIS_CO2_KG_PER_T == pytest.approx(733.333333, rel=1e-5)


def test_npk_blend_solver_exact_closure_and_impossible_grade_rejected() -> None:
    blend = solve_npk_blend(15.0, 15.0, 15.0, n_carrier="urea")
    assert blend.dap_kg_per_t == pytest.approx(326.087, rel=1e-4)
    assert blend.mop_kg_per_t == pytest.approx(250.0, rel=1e-4)
    assert blend.total_kg_per_t == pytest.approx(1000.0, abs=1e-3)
    assert blend.filler_kg_per_t > 0

    with pytest.raises(ValueError, match="exceeds 100%|exceed"):
        solve_npk_blend(40.0, 40.0, 40.0)

    with pytest.raises(ValueError, match="cannot be formulated with DAP"):
        solve_npk_blend(5.0, 46.0, 0.0)

    with pytest.raises(ValueError, match="non-negative"):
        solve_npk_blend(-1.0, 10.0, 10.0)


def test_ipcc_2019_field_emissions_and_inhibitors() -> None:
    base = compute_field_emissions(
        n_applied_kg=460.0,
        p2o5_applied_kg=0.0,
        urea_applied_kg=1000.0,
        climate_zone="temperate_default",
        fertilizer_form="urea",
        inhibitor_mode="none",
    )
    assert base.urea_hydrolysis_co2_kg == pytest.approx(733.333333, rel=1e-4)
    assert base.direct_n2o_kg == pytest.approx(460.0 * 0.010 * (44.0 / 28.0), rel=1e-4)
    assert base.nh3_kg == pytest.approx(460.0 * 0.15 * (17.0 / 14.0), rel=1e-4)
    assert base.nitrate_water_kg == pytest.approx(460.0 * 0.24 * (62.0 / 14.0), rel=1e-4)
    assert base.urea_co2_flow_id == "co2_fossil"

    inhibited = compute_field_emissions(
        n_applied_kg=460.0,
        urea_applied_kg=1000.0,
        climate_zone="wet",
        fertilizer_form="urea",
        inhibitor_mode="double_inhibitor",
        biogenic_urea_co2=True,
    )
    assert inhibited.nh3_kg == pytest.approx(base.nh3_kg * 0.5, rel=1e-4)
    assert inhibited.direct_n2o_kg == pytest.approx(460.0 * 0.016 * 0.65 * (44.0 / 28.0), rel=1e-4)
    assert inhibited.urea_co2_flow_id == "co2_biogenic"


def test_nutrient_kpis_and_sanity_bands() -> None:
    kpis = compute_nutrient_kpis(
        1840.0,
        n_pct=46.0,
        application_rate_kg_n_ha=120.0,
    )
    assert kpis["per_kg_N"] == pytest.approx(4.0, rel=1e-4)
    assert kpis["per_ha"] == pytest.approx(480.0, rel=1e-4)
    lo, hi = route_sanity_band_kg_per_t("N1_UREA", "cradle_to_gate")
    assert lo < hi


@pytest.mark.parametrize(
    ("prompt", "expected_route", "expected_playbook"),
    [
        ("1 t granular urea cradle-to-gate", "N1_UREA", "fertilizer_nitrogen"),
        ("ammonium nitrate plant LCA", "N2_AN_CAN", "fertilizer_nitrogen"),
        ("liquid UAN solution 30% N", "N3_UAN", "fertilizer_nitrogen"),
        ("green ammonia via electrolysis in Europe", "N4_AMMONIA", "fertilizer_nitrogen"),
        ("DAP 18-46-0 fertilizer in India", "NPK_BLEND", "fertilizer_phosphate_potash_npk"),
        ("diammonium phosphate factory gate", "P_PHOSPHATE", "fertilizer_phosphate_potash_npk"),
        ("muriate of potash KCl mining", "K_POTASH", "fertilizer_phosphate_potash_npk"),
        ("NPK 15-15-15 compound fertilizer per kg N", "NPK_BLEND", "fertilizer_phosphate_potash_npk"),
        ("organic digestate biofertilizer field application", "BIO_ORGANIC", "fertilizer_organic_bio"),
    ],
)
def test_intent_routes_all_fertilizer_families(
    prompt: str,
    expected_route: str,
    expected_playbook: str,
) -> None:
    res = parse_intent(prompt)
    assert res.fertilizer_profile is not None
    assert res.fertilizer_profile.route == expected_route
    assert res.playbook_id == expected_playbook


def test_fertilizer_playbooks_scope_pruning_and_qa_checks() -> None:
    playbooks = load_playbooks()
    archetypes = load_archetypes()
    assert {
        "fertilizer_nitrogen",
        "fertilizer_phosphate_potash_npk",
        "fertilizer_organic_bio",
    }.issubset(playbooks.keys())

    pb = playbooks["fertilizer_nitrogen"]
    arch = archetypes[pb.archetype_id]

    # Cradle-to-gate must prune field_app cleanly
    sess_gate = AgentSession(
        session_id="test_fert_gate",
        prompt="1 t granular urea cradle-to-gate",
        data_mode="no_database",
        archetype_id=arch.id,
        playbook_id=pb.id,
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="t", product="granular urea"),
        boundary=BoundaryDraft(scope="cradle_to_gate", region="europe", method="gwp100_ar6"),
    )
    out_gate = resolve_session_parameters(sess_gate, arch, pb)
    diag_gate = assemble_playbook_diagram(sess_gate, arch, pb, out_gate)
    assert not any(n.id == "field_app" for n in diag_gate.nodes)

    # Cradle-to-grave must keep field_app and trigger F2 hydrolysis + F5 tradeoff QA gates
    sess_grave = sess_gate.model_copy(
        update={
            "session_id": "test_fert_grave",
            "boundary": BoundaryDraft(scope="cradle_to_grave", region="europe", method="gwp100_ar6"),
        }
    )
    out_grave = resolve_session_parameters(sess_grave, arch, pb)
    diag_grave = assemble_playbook_diagram(sess_grave, arch, pb, out_grave)
    assert any(n.id == "field_app" for n in diag_grave.nodes)

    qa = run_qa_gates(sess_grave, diag_grave, playbook=pb, run_mc=False)
    gate_ids = {g.id for g in qa.gates}
    assert "G-FERT-HYDROLYSIS" in gate_ids
    assert "G-FERT-TRADEOFF" in gate_ids
    hydro = next(g for g in qa.gates if g.id == "G-FERT-HYDROLYSIS")
    assert hydro.status == "pass"
