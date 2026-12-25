"""Tests for the autonomous, DB-grounded multi-step flowsheet synthesizer (Ollama-ready)."""
from __future__ import annotations

import pytest

from ecolens.agent import flowsheet, orchestrator
from ecolens.agent.schemas import AgentTurnRequest


_NBPT_SAMPLE = {
    "valid_lca": True,
    "title": "NBPT Multi-Step Synthesis",
    "nodes": [
        {"id": "pscl3_supply", "type": "source", "name": "Thiophosphoryl Chloride", "stage": "cradle", "ghg_scope": "scope_3", "db_query": "phosphorus trichloride"},
        {"id": "butylamine_supply", "type": "source", "name": "n-Butylamine", "stage": "cradle", "ghg_scope": "scope_3", "db_query": "butylamine"},
        {"id": "nh3_supply", "type": "source", "name": "Anhydrous Ammonia", "stage": "cradle", "ghg_scope": "scope_3", "db_query": "ammonia"},
        {"id": "power_supply", "type": "source", "name": "Plant Electricity", "stage": "gate", "ghg_scope": "scope_2", "db_query": "electricity"},
        {"id": "steam_supply", "type": "source", "name": "Process Steam", "stage": "gate", "ghg_scope": "scope_1", "db_query": "steam"},
        {"id": "amination", "type": "process", "name": "Amination Reactor", "stage": "gate", "ghg_scope": "scope_1"},
        {"id": "ammoniation", "type": "process", "name": "Ammoniation & Salt Filtration", "stage": "gate", "ghg_scope": "scope_1"},
        {"id": "purification", "type": "process", "name": "Solvent Recovery & Drying", "stage": "gate", "ghg_scope": "scope_2"},
        {"id": "product_out", "type": "product", "name": "NBPT (1 kg)", "stage": "gate"},
        {"id": "env_sink", "type": "environment", "name": "Environment", "stage": "gate"},
    ],
    "edges": [
        {"from": "pscl3_supply", "to": "amination", "flow": "raw_material", "kind": "material", "amount": 1.19, "unit": "kg", "db_query": "phosphorus trichloride"},
        {"from": "butylamine_supply", "to": "amination", "flow": "raw_material", "kind": "material", "amount": 0.51, "unit": "kg", "db_query": "butylamine"},
        {"from": "amination", "to": "ammoniation", "flow": "intermediate_material", "kind": "material", "amount": 1.5, "unit": "kg"},
        {"from": "nh3_supply", "to": "ammoniation", "flow": "ammonia", "kind": "material", "amount": 0.60, "unit": "kg"},
        {"from": "ammoniation", "to": "purification", "flow": "intermediate_material", "kind": "material", "amount": 1.2, "unit": "kg"},
        {"from": "power_supply", "to": "purification", "flow": "electricity_grid", "kind": "energy", "amount": 4.5, "unit": "kWh"},
        {"from": "steam_supply", "to": "purification", "flow": "thermal_energy", "kind": "energy", "amount": 25.0, "unit": "MJ"},
        {"from": "purification", "to": "product_out", "flow": "finished_product", "kind": "material", "amount": 1.0, "unit": "kg"},
        {"from": "purification", "to": "env_sink", "flow": "co2_fossil", "kind": "emission", "amount": 1.0, "unit": "kg"},
    ],
}


def test_flowsheet_synthesizer_dormant_when_provider_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ECOLENS_AGENT_PROVIDER", raising=False)
    assert flowsheet.synthesize_flowsheet(
        "1 kg NBPT chemical synthesis",
        product_name="NBPT",
        fu_amount=1.0,
        fu_unit="kg",
        scope="cradle_to_gate",
        grid_region="global_average",
        data_mode="no_database",
    ) is None


def test_flowsheet_synthesizer_builds_retries_and_solves_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ECOLENS_AGENT_PROVIDER", "ollama")

    # First call returns a disconnected node; second call fixes it after receiving repair feedback.
    broken = {
        **_NBPT_SAMPLE,
        "edges": [e for e in _NBPT_SAMPLE["edges"] if e["to"] != "product_out"],
    }
    calls: list[str] = []

    def _fake_llm(instruction: str, *, max_tokens: int | None = None):
        calls.append(instruction)
        return (broken if len(calls) == 1 else _NBPT_SAMPLE), {
            "provider": "ollama",
            "model": "llama3.2",
            "input_tokens": 120,
            "output_tokens": 220,
            "total_tokens": 340,
        }

    monkeypatch.setattr(flowsheet, "call_llm_json", _fake_llm)

    r1 = orchestrator.process_turn(
        AgentTurnRequest(action="start", user_input="1 kg NBPT chemical synthesis cradle-to-gate", data_mode="no_database")
    )
    assert len(calls) == 2  # retried once with exact validation feedback
    assert "PREVIOUS DRAFT FAILED VALIDATION" in calls[1]
    assert r1.session.phase == "plan"
    assert r1.session.diagram is not None
    assert r1.session.llm_usage["provider"] == "ollama"
    assert r1.session.llm_usage["total_tokens"] == 680

    # Both "approve_plan" AND "skip_default" ("Build Now" button) must keep the synthesized graph!
    r2_skip = orchestrator.process_turn(AgentTurnRequest(action="skip_default", session=r1.session))
    assert r2_skip.session.phase == "result"
    assert r2_skip.diagram is not None
    assert {"amination", "ammoniation", "purification"} <= {n.id for n in r2_skip.diagram.nodes}
    assert 5.0 <= float(r2_skip.explanation["impact_per_unit"]) <= 20.0

    # Approve directly solves the synthesized multi-step diagram (not the generic 1-box archetype!).
    r2 = orchestrator.process_turn(AgentTurnRequest(action="approve_plan", session=r1.session))
    assert r2.session.phase == "result"
    assert r2.done is True
    assert r2.diagram is not None
    node_ids = {n.id for n in r2.diagram.nodes}
    assert {"amination", "ammoniation", "purification"} <= node_ids
    assert next(g for g in r2.qa.gates if g.id == "G-REACH").status == "pass"
    assert 5.0 <= float(r2.explanation["impact_per_unit"]) <= 20.0
    # Unmatched precursors are explicitly marked estimated / proxy (never fabricated as measured).
    raw_edges = [e for e in r2.diagram.edges if e.flow == "raw_material"]
    assert raw_edges and all(e.data_type == "estimated" for e in raw_edges)


def test_flowsheet_synthesizer_falls_back_cleanly_when_ollama_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ECOLENS_AGENT_PROVIDER", "ollama")
    monkeypatch.setattr(flowsheet, "call_llm_json", lambda *_a, **_kw: None)

    r1 = orchestrator.process_turn(
        AgentTurnRequest(action="start", user_input="1 kg NBPT chemical synthesis cradle-to-gate", data_mode="no_database")
    )
    assert r1.session.phase == "plan"
    assert r1.session.plan is not None
