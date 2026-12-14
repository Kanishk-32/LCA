from __future__ import annotations

import urllib.request

import pytest
from fastapi.testclient import TestClient

from api.index import app


def _start(prompt: str) -> dict:
    client = TestClient(app)
    res = client.post("/api/agent/turn", json={"action": "start", "user_input": prompt})
    assert res.status_code == 200, res.text
    return res.json()


def _run_to_completion(prompt: str) -> dict:
    client = TestClient(app)
    body = _start(prompt)
    session = body["session"]
    body = client.post("/api/agent/turn", json={"action": "approve_plan", "session": session}).json()
    session = body["session"]
    guard = 0
    while not body.get("done") and guard < 12:
        body = client.post("/api/agent/turn", json={"action": "skip_default", "session": session}).json()
        session = body["session"]
        guard += 1
    assert body.get("done") is True
    return body


@pytest.mark.parametrize("prompt", ["Hi", "Hello!", "thanks", "ok", "help", "what is functional unit?"])
def test_conversational_prompts_never_build_an_lca(prompt: str) -> None:
    body = _start(prompt)
    session = body["session"]
    assert session["phase"] in {"chat", "clarify"}
    assert session["plan"] is None
    assert body["diagram"] is None


@pytest.mark.parametrize(
    "prompt",
    [
        "1 kg stardust alloy",
        "1 kg zargon crystal",
        "Build an LCA of unicorn tears",
        "1 kg dragon scale",
        "asdfghjkl",
    ],
)
def test_imaginary_and_gibberish_prompts_are_rejected(prompt: str) -> None:
    body = _start(prompt)
    session = body["session"]
    assert session["phase"] == "chat"
    assert session["interaction_kind"] == "reject_imaginary"
    assert session["plan"] is None
    assert body["diagram"] is None


def test_products_get_distinct_specialized_routes() -> None:
    shirt = _start("1 kg polyester shirt — don't use the database")["session"]["plan"]["stages"]
    bread = _start("1 kg bread — don't use the database")["session"]["plan"]["stages"]
    bicycle = _start("1 kg bicycle — don't use the database")["session"]["plan"]["stages"]
    electricity = _start("1 kWh electricity — don't use the database")["session"]["plan"]["stages"]

    shirt_ids = {s["id"] for s in shirt}
    bread_ids = {s["id"] for s in bread}
    bicycle_ids = {s["id"] for s in bicycle}
    electricity_ids = {s["id"] for s in electricity}

    assert {"textile_yarn", "textile_fabric", "textile_dyeing", "textile_cut_sew"} <= shirt_ids
    assert {"bread_mixing", "bread_proofing", "bread_baking"} <= bread_ids
    assert {"bike_tube", "bike_welding", "bike_painting", "bike_assembly"} <= bicycle_ids
    assert {"grid_fuel_mix", "grid_generation", "grid_td"} <= electricity_ids

    # The old failure mode was one generic template for everything.
    assert shirt_ids != bread_ids != bicycle_ids != electricity_ids
    assert len(shirt_ids & bread_ids) < len(shirt_ids)


def test_generated_models_do_not_claim_measured_data_and_keep_sources() -> None:
    body = _run_to_completion("Build an LCA of a cotton t-shirt — don't use the database")
    explanation = body["explanation"]

    counts = explanation["provenance_summary"]["counts"]
    assert counts["measured"] == 0
    assert all((flow.get("source") or "").strip() for flow in explanation["inventory_flows"])


def test_agent_turn_is_network_free_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    def _blocked(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("agent turn attempted an outbound network call")

    monkeypatch.setattr(urllib.request, "urlopen", _blocked)
    monkeypatch.setenv("ECOLENS_AGENT_PROVIDER", "none")
    monkeypatch.delenv("ECOLENS_ALLOW_ONLINE_GROUNDING", raising=False)

    for prompt in ("Hi", "1 kg stardust alloy", "1 kg PET bottle — don't use the database"):
        res = TestClient(app).post("/api/agent/turn", json={"action": "start", "user_input": prompt})
        assert res.status_code == 200, res.text


def test_emergency_llm_stays_dormant_when_provider_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    from ecolens.agent.llm import emergency_decompose_prompt

    monkeypatch.setenv("ECOLENS_AGENT_PROVIDER", "none")
    assert emergency_decompose_prompt("1 kg industrial boiler") is None


def _impact(prompt: str) -> float:
    body = _run_to_completion(prompt)
    return float(body["explanation"]["total_impact"])


def test_recipe_units_are_converted_to_database_reference_units() -> None:
    """A kg component must not be passed to a per-tonne DB process as if it were tonnes."""
    steel = _impact("1 kg steel")
    assert 1.0 <= steel <= 15.0, f"steel intensity {steel} kg CO2e/kg is implausible"


def test_freight_intensities_are_per_tonne_km_not_per_item() -> None:
    truck = _impact("1 tkm truck")
    rail = _impact("1 tkm rail freight")
    ship = _impact("1 tkm ocean freight")
    air = _impact("1 tkm air freight")

    assert 0.03 <= truck <= 0.30, truck
    assert 0.005 <= rail <= 0.15, rail
    assert 0.002 <= ship <= 0.08, ship
    assert 0.30 <= air <= 1.50, air


def test_item_recipes_scale_to_mass_functional_units() -> None:
    """1 kg of a bicycle is a slice of the item, not a whole 12 kg bicycle."""
    per_kg = _impact("1 kg bicycle")
    per_item = _impact("1 item bicycle")

    assert 3.0 <= per_kg <= 25.0, per_kg
    assert per_item > per_kg * 5.0


def test_cross_unit_scaling_and_timber_process_steps() -> None:
    """Mass/area/energy unit conversions scale proportionally and manufacturing BOM steps become process nodes."""
    # Timber must solve cleanly (previously failed 422 due to m3 vs kg raw_material mismatch)
    timber_m3 = _impact("1 m3 timber — don't use the database")
    assert 50.0 <= timber_m3 <= 500.0, timber_m3

    # Area vs kg scaling on Solar PV BOM
    pv_m2 = _impact("1 m2 solar PV panel — don't use the database")
    pv_kg = _impact("1 kg solar PV panel — don't use the database")
    assert 20.0 <= pv_m2 <= 120.0, pv_m2
    assert 1.5 <= pv_kg <= 12.0, pv_kg
    assert pv_m2 > pv_kg * 5.0

    # Energy unit scaling (1 MWh == 1000 * 1 kWh, and zero-fuel solar is low-carbon)
    solar_kwh = _impact("1 kWh solar electricity — don't use the database")
    solar_mwh = _impact("1 MWh solar electricity — don't use the database")
    coal_kwh = _impact("1 kWh coal electricity — don't use the database")
    coal_mwh = _impact("1 MWh coal electricity — don't use the database")
    assert 0.01 <= solar_kwh <= 0.12, solar_kwh
    assert solar_mwh == pytest.approx(solar_kwh * 1000.0, rel=0.05)
    assert 0.4 <= coal_kwh <= 1.5, coal_kwh
    assert coal_mwh == pytest.approx(coal_kwh * 1000.0, rel=0.05)

    # Manufacturing BOM process steps must remain 'process' nodes, not get hijacked as 'transport'
    pv_done = _run_to_completion("1 m2 solar PV panel — don't use the database")
    proc_ids = {n["id"] for n in pv_done["diagram"]["nodes"] if n["type"] == "process"}
    assert {"pv_wafer_cell", "pv_module_lamination", "pv_frame_test"} <= proc_ids
