from __future__ import annotations

import random
import warnings

import pytest

from ecolens.agent.builder import assemble_playbook_diagram
from ecolens.agent.intent import parse_intent
from ecolens.agent.loader import load_archetypes, load_playbooks
from ecolens.agent.qa import run_qa_gates
from ecolens.agent.resolver import resolve_session_parameters
from ecolens.agent.schemas import AgentSession, BoundaryDraft, FunctionalUnitDraft
from ecolens.engine.fertilizer_physics import (
    AN_NH3_NEUTRALIZATION_PER_T,
    AN_NH3_PER_T,
    AN_NH3_VIA_HNO3_PER_T,
    AN_N_FRACTION,
    CAN_AN_PER_T,
    CAN_NH3_PER_T,
    CLIMATE_ZONE_ALIASES,
    DAP_N_FRACTION,
    DAP_P2O5_FRACTION,
    FERTILIZER_FORM_ALIASES,
    FertilizerAliasWarning,
    IPCC_EF1,
    IPCC_EF4,
    IPCC_EF5,
    IPCC_FRAC_GASF,
    IPCC_FRAC_LEACH,
    IPCC_FACTOR_PROVENANCE,
    MAP_N_FRACTION,
    MAP_P2O5_FRACTION,
    MOP_K2O_FRACTION,
    NH3_PER_T_HNO3,
    PO4_PER_P2O5,
    TSP_P2O5_FRACTION,
    UREA_HYDROLYSIS_CO2_KG_PER_T,
    UREA_N_FRACTION,
    compute_field_emissions,
    compute_nutrient_kpis,
    resolve_climate_zone,
    resolve_fertilizer_form,
    route_sanity_band_kg_per_t,
    solve_npk_blend,
)

# Specification fractions, written out rather than imported: if a carrier constant in the module is
# wrong, the closure/property tests must fail instead of agreeing with it. The two N-carrier keys
# match `NPKBlendResult.n_carrier` ("urea" / "ammonium_nitrate").
_SPEC = {
    "urea": 0.46,
    "ammonium_nitrate": 0.345,
    "dap_n": 0.18,
    "dap_p2o5": 0.46,
    "map_n": 0.11,
    "map_p2o5": 0.52,
    "tsp_p2o5": 0.46,
    "mop_k2o": 0.60,
}


def _blend_nutrients(blend) -> tuple[float, float, float]:
    """Recompute N, P2O5, K2O (kg/t) delivered by a solved carrier set using the spec fractions."""
    n_kg = (
        _SPEC["dap_n"] * blend.dap_kg_per_t
        + _SPEC["map_n"] * blend.map_kg_per_t
        + _SPEC[blend.n_carrier] * blend.n_carrier_kg_per_t
    )
    p_kg = (
        _SPEC["dap_p2o5"] * blend.dap_kg_per_t
        + _SPEC["map_p2o5"] * blend.map_kg_per_t
        + _SPEC["tsp_p2o5"] * blend.tsp_kg_per_t
    )
    k_kg = _SPEC["mop_k2o"] * blend.mop_kg_per_t
    return n_kg, p_kg, k_kg


def test_carrier_spec_fractions_match_module_constants() -> None:
    """A drift in either the module constants or the specification literals must fail here."""
    assert _SPEC["urea"] == UREA_N_FRACTION
    assert _SPEC["ammonium_nitrate"] == AN_N_FRACTION
    assert _SPEC["dap_n"] == DAP_N_FRACTION
    assert _SPEC["dap_p2o5"] == DAP_P2O5_FRACTION
    assert _SPEC["map_n"] == MAP_N_FRACTION
    assert _SPEC["map_p2o5"] == MAP_P2O5_FRACTION
    assert _SPEC["tsp_p2o5"] == TSP_P2O5_FRACTION
    assert _SPEC["mop_k2o"] == MOP_K2O_FRACTION


def test_urea_hydrolysis_matches_ipcc_eq_11_13() -> None:
    assert UREA_HYDROLYSIS_CO2_KG_PER_T == pytest.approx(733.333333, rel=1e-5)


def test_npk_blend_solver_exact_closure_and_impossible_grade_rejected() -> None:
    blend = solve_npk_blend(15.0, 15.0, 15.0, n_carrier="urea")
    assert blend.dap_kg_per_t == pytest.approx(326.087, rel=1e-4)
    assert blend.mop_kg_per_t == pytest.approx(250.0, rel=1e-4)
    assert blend.total_kg_per_t == pytest.approx(1000.0, abs=1e-3)
    assert blend.tsp_kg_per_t == 0.0
    assert blend.map_kg_per_t == 0.0
    assert blend.filler_kg_per_t > 0

    # Carrier mass, not the raw N+P+K percentage, is the physical limit: 400/0.46 (DAP)
    # + 243.5/0.46 (urea) + 400/0.60 (MOP) = 2,065.5 kg/t of carriers for a 1,000 kg product.
    with pytest.raises(ValueError, match=r"minimum carriers require 2,065\.5 kg/t"):
        solve_npk_blend(40.0, 40.0, 40.0)

    with pytest.raises(ValueError, match="non-negative"):
        solve_npk_blend(-1.0, 10.0, 10.0)


def test_npk_solver_tops_up_phosphate_when_dap_overshoots_nitrogen() -> None:
    """12-32-16 exhausts the N budget at 666.67 kg DAP; the remaining 13.33 kg P2O5 comes from TSP."""
    blend = solve_npk_blend(12.0, 32.0, 16.0)
    assert blend.dap_kg_per_t == pytest.approx(666.6667, rel=1e-6)
    assert blend.tsp_kg_per_t == pytest.approx(28.9855, rel=1e-6)
    assert blend.n_carrier_kg_per_t == 0.0  # DAP already supplies all 120 kg N/t
    n_kg, p_kg, k_kg = _blend_nutrients(blend)
    assert n_kg == pytest.approx(120.0, rel=1e-6)
    assert p_kg == pytest.approx(320.0, rel=1e-6)
    assert k_kg == pytest.approx(160.0, rel=1e-6)
    assert blend.total_kg_per_t == pytest.approx(1000.0, abs=1e-3)

    # MAP co-supplies N, so DAP+MAP solve jointly inside the 0.211-0.391 N:P2O5 window.
    map_blend = solve_npk_blend(12.0, 32.0, 16.0, p_topup_carrier="map")
    assert map_blend.dap_kg_per_t == pytest.approx(632.5581, rel=1e-6)
    assert map_blend.map_kg_per_t == pytest.approx(55.8140, rel=1e-6)
    n_kg, p_kg, _ = _blend_nutrients(map_blend)
    assert n_kg == pytest.approx(120.0, rel=1e-6)
    assert p_kg == pytest.approx(320.0, rel=1e-6)

    with pytest.raises(ValueError, match="outside the DAP\\+MAP N:P2O5 window"):
        solve_npk_blend(15.0, 15.0, 15.0, p_topup_carrier="map")


def test_npk_solver_handles_pure_and_degenerate_grades() -> None:
    empty = solve_npk_blend(0.0, 0.0, 0.0)
    assert empty.total_kg_per_t == pytest.approx(1000.0, abs=1e-3)
    assert empty.filler_kg_per_t == pytest.approx(1000.0, abs=1e-3)

    pure_p = solve_npk_blend(0.0, 46.0, 0.0)  # no N budget -> DAP unusable, TSP only
    assert pure_p.dap_kg_per_t == 0.0
    assert (pure_p.tsp_kg_per_t * TSP_P2O5_FRACTION) == pytest.approx(460.0, rel=1e-6)

    pure_k = solve_npk_blend(0.0, 0.0, 60.0)
    assert pure_k.mop_kg_per_t == pytest.approx(1000.0, rel=1e-6)

    with pytest.warns(FertilizerAliasWarning):
        an_carrier = solve_npk_blend(15.0, 15.0, 15.0, n_carrier="an")
    assert an_carrier.n_carrier == "ammonium_nitrate"
    assert _blend_nutrients(an_carrier)[0] == pytest.approx(150.0, rel=1e-6)

    with pytest.raises(ValueError, match="minimum carriers require"):
        solve_npk_blend(0.0, 52.0, 0.0)  # 520 kg P2O5 needs 1,130 kg TSP/t


def test_npk_solver_property_exact_nutrients_for_200_seeded_grades() -> None:
    """Every feasible grade must close N, P2O5, K2O and mass to the 4-dp carrier rounding."""
    rng = random.Random(20240307)
    checked = 0
    while checked < 200:
        grade = (rng.randint(0, 30), rng.randint(0, 46), rng.randint(0, 60))
        try:
            blend = solve_npk_blend(*grade)
        except ValueError:
            continue  # physically impossible carrier mass; covered by the rejection tests
        n_kg, p_kg, k_kg = _blend_nutrients(blend)
        for delivered, target in ((n_kg, grade[0] * 10.0), (p_kg, grade[1] * 10.0), (k_kg, grade[2] * 10.0)):
            # Carrier masses are reported to 4 dp, so a nutrient can be off by <=5e-5 kg carrier.
            assert delivered == pytest.approx(target, abs=1e-4), grade
        assert blend.total_kg_per_t == pytest.approx(1000.0, abs=1e-3), grade
        assert min(
            blend.dap_kg_per_t,
            blend.map_kg_per_t,
            blend.tsp_kg_per_t,
            blend.mop_kg_per_t,
            blend.n_carrier_kg_per_t,
            blend.filler_kg_per_t,
        ) >= 0.0, grade
        checked += 1


def test_unset_and_negative_inputs_fail_loudly() -> None:
    """Review follow-up: `FertilizerProfile.fertilizer_form` is None for ambiguous prompts, so the
    resolver must say what to do rather than 'must be a string, got NoneType'; and negative
    nutrient masses (a sign error on an avoided-credit flow) must raise, not clamp to zero."""
    with pytest.raises(ValueError, match="fertilizer_form is unset"):
        compute_field_emissions(n_applied_kg=1.0, fertilizer_form=None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="climate_zone is required"):
        compute_field_emissions(n_applied_kg=1.0, climate_zone=None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="must be non-negative"):
        compute_field_emissions(n_applied_kg=-460.0)
    with pytest.raises(ValueError, match="must be non-negative"):
        compute_field_emissions(n_applied_kg=100.0, p2o5_applied_kg=-1.0)


def test_nutrient_keys_are_validated_strictly_with_explicit_aliases() -> None:
    with pytest.raises(ValueError, match="Unknown fertilizer_form"):
        resolve_fertilizer_form("calcium nitrate")
    with pytest.raises(ValueError, match="Unknown climate_zone"):
        resolve_climate_zone("subtropical")
    with pytest.raises(ValueError, match="Unknown climate_zone"):
        compute_field_emissions(n_applied_kg=1.0, climate_zone="subtropical")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown fertilizer_form"):
        compute_field_emissions(n_applied_kg=1.0, fertilizer_form="npk")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown inhibitor_mode"):
        compute_field_emissions(n_applied_kg=1.0, inhibitor_mode="magic")  # type: ignore[arg-type]


def test_every_documented_alias_resolves_and_warns() -> None:
    for aliases, resolver, canonical_values in (
        (FERTILIZER_FORM_ALIASES, resolve_fertilizer_form, IPCC_FRAC_GASF),
        (CLIMATE_ZONE_ALIASES, resolve_climate_zone, IPCC_EF1),
    ):
        for alias, canonical in aliases.items():
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                assert resolver(alias) == canonical
            if alias == canonical:
                assert not caught, alias
            else:
                assert any(issubclass(w.category, FertilizerAliasWarning) for w in caught), alias
        for canonical in canonical_values:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                assert resolver(canonical) == canonical
            assert not caught, canonical


def test_ipcc_2019_factors_and_provenance_labels() -> None:
    assert IPCC_EF1 == {"wet": 0.016, "dry": 0.005, "temperate_default": 0.010}
    assert IPCC_EF4 == {"wet": 0.014, "dry": 0.005, "temperate_default": 0.010}
    assert IPCC_EF5 == 0.011
    assert IPCC_FRAC_GASF == {
        "urea": 0.15,
        "ammonium_nitrate": 0.05,
        "nitrate": 0.01,
        "ammonium": 0.08,
        "organic": 0.21,
    }
    assert IPCC_FRAC_LEACH == {"wet": 0.24, "dry": 0.0, "temperate_default": 0.24}

    allowed = {"derived", "literature", "assumption", "placeholder", "unverified"}
    for factor in ("IPCC_EF1", "IPCC_EF4", "IPCC_EF5", "IPCC_FRAC_GASF", "IPCC_FRAC_LEACH"):
        assert factor in IPCC_FACTOR_PROVENANCE
    for name, prov in IPCC_FACTOR_PROVENANCE.items():
        assert prov.status in allowed, name
        assert prov.source.strip(), name


def test_an_ammonia_demand_includes_upstream_ostwald_feed() -> None:
    """Task 3: AN needs neutralization NH3 (17.031/80.043) plus the HNO3 plant's NH3 feed."""
    assert AN_NH3_NEUTRALIZATION_PER_T == pytest.approx(0.2128, abs=1e-4)
    assert NH3_PER_T_HNO3 == pytest.approx(0.2845, abs=1e-4)
    assert AN_NH3_VIA_HNO3_PER_T == pytest.approx(0.2240, abs=1e-4)
    # Total = 0.4367 t NH3/t AN; the pre-fix 0.213 counted neutralization only.
    assert AN_NH3_PER_T == pytest.approx(0.4367, abs=1e-3)
    assert AN_NH3_PER_T > 2.0 * 0.213
    # CAN scales with its AN share (0.783 t AN / t CAN).
    assert CAN_NH3_PER_T == pytest.approx(AN_NH3_PER_T * CAN_AN_PER_T, rel=1e-12)


def test_phosphate_runoff_uses_po4_to_p2o5_stoichiometry() -> None:
    """Task 2: 1 kg P2O5 -> 1.3381 kg PO4, so 100 kg P2O5 at 1.5% runoff releases 2.0072 kg PO4."""
    assert PO4_PER_P2O5 == pytest.approx(1.3381, abs=1e-4)
    res = compute_field_emissions(
        n_applied_kg=0.0,
        p2o5_applied_kg=100.0,
        climate_zone="temperate_default",
        p_runoff_frac=0.015,
    )
    assert res.phosphate_water_kg == pytest.approx(2.0072, abs=1e-3)


def test_frac_leach_dry_default_and_irrigated_override() -> None:
    dry = compute_field_emissions(n_applied_kg=100.0, climate_zone="dry", fertilizer_form="urea")
    assert dry.nitrate_water_kg == 0.0  # IPCC: dry climate without irrigation leaches nothing
    irrigated = compute_field_emissions(
        n_applied_kg=100.0,
        climate_zone="dry",
        fertilizer_form="urea",
        frac_leach_override=0.24,
    )
    assert irrigated.nitrate_water_kg == pytest.approx(100.0 * 0.24 * (62.004 / 14.007), rel=1e-6)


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
    assert base.direct_n2o_kg == pytest.approx(460.0 * 0.010 * (44.009 / 28.014), rel=1e-4)
    assert base.nh3_kg == pytest.approx(460.0 * 0.15 * (17.031 / 14.007), rel=1e-4)
    assert base.nitrate_water_kg == pytest.approx(460.0 * 0.24 * (62.004 / 14.007), rel=1e-4)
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
    assert inhibited.direct_n2o_kg == pytest.approx(460.0 * 0.016 * 0.65 * (44.009 / 28.014), rel=1e-4)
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


@pytest.mark.parametrize(
    ("prompt", "expected_form"),
    [
        ("1 t granular urea cradle-to-gate", "urea"),
        ("ammonium nitrate plant LCA", "ammonium_nitrate"),
        ("calcium ammonium nitrate field application", "ammonium_nitrate"),
        ("organic digestate biofertilizer field application", "organic"),
        ("NPK 15-15-15 compound fertilizer per kg N", None),
        ("green ammonia via electrolysis in Europe", None),
        # UAN is a urea/AN blend: neither spelling may inherit a single-category FracGASF.
        ("liquid UAN solution 30% N", None),
        ("urea ammonium nitrate solution 32% N", None),
    ],
)
def test_intent_reports_canonical_fertilizer_form_or_leaves_it_unset(
    prompt: str, expected_form: str | None
) -> None:
    res = parse_intent(prompt)
    assert res.fertilizer_profile is not None
    assert res.fertilizer_profile.fertilizer_form == expected_form
    assert res.fertilizer_profile.climate_zone in IPCC_EF1


def test_fertilizer_playbooks_label_sources_and_match_engine_values() -> None:
    """Task 8 + review follow-up: every fertilizer playbook parameter carries a provenance label,
    and the field emissions the *diagram* receives come from the physics module (the JSON values
    are documented defaults, not the operative numbers)."""
    playbooks = load_playbooks()
    allowed = {"derived", "assumption", "literature"}
    for pb_id in ("fertilizer_nitrogen", "fertilizer_phosphate_potash_npk", "fertilizer_organic_bio"):
        for param in playbooks[pb_id].parameters:
            assert param.data_status in allowed, (pb_id, param.name)

    # Cradle-to-grave diagrams must carry the engine's total field N2O (direct + both indirect
    # terms), not the direct-only figure the JSON default used to hardcode.
    nitrogen = playbooks["fertilizer_nitrogen"]
    arch = load_archetypes()[nitrogen.archetype_id]
    sess = AgentSession(
        session_id="test_fert_engine_sync",
        prompt="1 t granular urea cradle-to-grave",
        data_mode="no_database",
        archetype_id=arch.id,
        playbook_id=nitrogen.id,
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="t", product="granular urea"),
        boundary=BoundaryDraft(scope="cradle_to_grave", region="europe", method="gwp100_ar6"),
    )
    outcome = resolve_session_parameters(sess, arch, nitrogen)
    diag = assemble_playbook_diagram(sess, arch, nitrogen, outcome)

    field = compute_field_emissions(n_applied_kg=460.0, urea_applied_kg=1000.0)
    field_edges = {
        e.flow: float(e.amount)
        for e in diag.edges
        if e.source_node == "field_app" and e.kind == "emission"
    }
    assert field_edges["n2o"] == pytest.approx(field.total_n2o_kg, rel=1e-4)
    assert field_edges["nh3_vent"] == pytest.approx(field.nh3_kg, rel=1e-4)
    assert field_edges["nitrate_water"] == pytest.approx(field.nitrate_water_kg, rel=1e-4)
    assert field_edges["co2_fossil"] == pytest.approx(field.urea_hydrolysis_co2_kg, rel=1e-4)
    # The engine value must equal the playbook's declared default, or the template is stale.
    declared = {p.name: p.value for p in nitrogen.parameters}
    assert declared["FIELD_DIRECT_N2O_KG_PER_T"] == pytest.approx(field.direct_n2o_kg, rel=1e-3)
    assert declared["FIELD_N2O_INDIRECT_VOL_KG_PER_T"] == pytest.approx(field.indirect_n2o_vol_kg, rel=1e-3)
    assert declared["FIELD_N2O_INDIRECT_LEACH_KG_PER_T"] == pytest.approx(
        field.indirect_n2o_leach_kg, rel=1e-3
    )

    # Compound NPK: the phosphate runoff edge follows the grade's P2O5 content and the placeholder
    # runoff fraction, so it cannot drift when the grade parameters change.
    npk = playbooks["fertilizer_phosphate_potash_npk"]
    npk_arch = load_archetypes()[npk.archetype_id]
    npk_outcome = resolve_session_parameters(
        AgentSession(
            session_id="test_fert_engine_npk",
            prompt="NPK 15-15-15 compound fertilizer per kg N",
            data_mode="no_database",
            archetype_id=npk_arch.id,
            playbook_id=npk.id,
            boundary=BoundaryDraft(scope="cradle_to_grave", region="europe", method="gwp100_ar6"),
        ),
        npk_arch,
        npk,
    )
    assert npk_outcome.params["FIELD_P_RUNOFF_KG_PER_T"] == pytest.approx(
        compute_field_emissions(
            n_applied_kg=150.0, p2o5_applied_kg=150.0, p_runoff_frac=0.015
        ).phosphate_water_kg,
        rel=1e-4,
    )

    # Compound NPK also carries the field N pathway: the grade's 150 kg N/t drives direct and
    # indirect N2O, NH3 and nitrate, and every declared default must equal the engine value so
    # the template cannot drift from the IPCC calculation.
    npk_field = compute_field_emissions(n_applied_kg=150.0, p2o5_applied_kg=150.0)
    npk_declared = {p.name: p.value for p in npk.parameters}
    for name, expected in (
        ("FIELD_DIRECT_N2O_KG_PER_T", npk_field.direct_n2o_kg),
        ("FIELD_N2O_INDIRECT_VOL_KG_PER_T", npk_field.indirect_n2o_vol_kg),
        ("FIELD_N2O_INDIRECT_LEACH_KG_PER_T", npk_field.indirect_n2o_leach_kg),
        ("FIELD_NH3_KG_PER_T", npk_field.nh3_kg),
        ("FIELD_NITRATE_KG_PER_T", npk_field.nitrate_water_kg),
    ):
        assert name in npk_declared, f"{name} missing from the NPK playbook"
        assert npk_declared[name] == pytest.approx(expected, rel=1e-3)
        assert npk_outcome.params[name] == pytest.approx(expected, rel=1e-4)

    npk_diag = assemble_playbook_diagram(
        AgentSession(
            session_id="test_fert_engine_npk_diagram",
            prompt="NPK 15-15-15 compound fertilizer",
            data_mode="no_database",
            archetype_id=npk_arch.id,
            playbook_id=npk.id,
            boundary=BoundaryDraft(scope="cradle_to_grave", region="europe", method="gwp100_ar6"),
        ),
        npk_arch,
        npk,
        npk_outcome,
    )
    npk_field_edges = {
        e.flow: float(e.amount)
        for e in npk_diag.edges
        if e.source_node == "field_app" and e.kind == "emission"
    }
    assert npk_field_edges["n2o"] == pytest.approx(npk_field.total_n2o_kg, rel=1e-4)
    assert npk_field_edges["nh3_vent"] == pytest.approx(npk_field.nh3_kg, rel=1e-4)
    assert npk_field_edges["nitrate_water"] == pytest.approx(npk_field.nitrate_water_kg, rel=1e-4)
    assert npk_field_edges["phosphate_water"] == pytest.approx(npk_field.phosphate_water_kg, rel=1e-4)

    # Organic: field emissions scale with the digestate N parameter, not a hidden constant.
    organic = playbooks["fertilizer_organic_bio"]
    org_arch = load_archetypes()[organic.archetype_id]
    org_outcome = resolve_session_parameters(
        AgentSession(
            session_id="test_fert_engine_organic",
            prompt="organic digestate biofertilizer field application",
            data_mode="no_database",
            archetype_id=org_arch.id,
            playbook_id=organic.id,
            boundary=BoundaryDraft(scope="cradle_to_grave", region="europe", method="gwp100_ar6"),
        ),
        org_arch,
        organic,
    )
    org_n_kg = org_outcome.params["DIGESTATE_N_KG_PER_T"]
    organic_field = compute_field_emissions(n_applied_kg=org_n_kg, fertilizer_form="organic")
    assert org_outcome.params["FIELD_NH3_KG_PER_T"] == pytest.approx(organic_field.nh3_kg, rel=1e-4)
    assert org_outcome.params["FIELD_DIRECT_N2O_KG_PER_T"] == pytest.approx(
        organic_field.direct_n2o_kg, rel=1e-4
    )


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
