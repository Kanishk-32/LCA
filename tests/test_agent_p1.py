from __future__ import annotations

import re

import pytest

from ecolens.agent import (
    AgentSession,
    BoundaryDraft,
    DataMode,
    FunctionalUnitDraft,
    GoalDraft,
    PipelinePlan,
    PipelineStage,
    load_agent_strings,
    load_agent_system_prompt,
    load_archetypes,
    load_playbooks,
)
from ecolens.data_io.library import load_background_lci, load_flows


PARAM_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def test_agent_starter_supplements_are_additive() -> None:
    """Supplemental CSVs must merge into starter library without overwriting core rows."""
    flow_ids = {f.id for f in load_flows()}
    bg = load_background_lci()

    # Core rows remain intact
    for core_flow in ("co2_fossil", "ch4_fossil", "electricity_grid", "natural_gas"):
        assert core_flow in flow_ids
    assert "electricity_grid" in bg

    # Agent supplemental flows & background LCI rows are present
    for agent_flow in ("polyethylene_waste", "gold_ore", "diesel", "sodium_cyanide", "tailings", "hcl_air", "mercury_air"):
        assert agent_flow in flow_ids
    for agent_bg in ("sodium_cyanide", "quicklime", "activated_carbon", "polyethylene_resin"):
        assert agent_bg in bg


def test_universal_archetypes_load_and_validate() -> None:
    """All 8 universal lifecycle archetypes must load and validate with stages and questions."""
    archetypes = load_archetypes()
    expected_ids = {
        "manufacturing_product",
        "chemical_and_materials",
        "mining_and_metals",
        "energy_and_electricity",
        "agriculture_and_food",
        "waste_and_combustion",
        "transport_and_logistics",
        "digital_and_service",
    }
    assert set(archetypes.keys()) == expected_ids

    for aid, arch in archetypes.items():
        assert arch.id == aid
        assert arch.title
        assert len(arch.default_stages) >= 3
        assert len(arch.questions) >= 2
        for param in arch.parameters:
            assert PARAM_RE.match(param.name), f"Invalid parameter name in {aid}: {param.name}"
            assert param.source.strip()


def test_specialized_playbooks_load_and_validate() -> None:
    """Polyethylene combustion and gold mining playbooks must define valid parameters, formulas, and sanity bands."""
    playbooks = load_playbooks()
    assert {"combustion_polyethylene", "gold_mining"}.issubset(set(playbooks.keys()))

    archetypes = load_archetypes()
    for pid, pb in playbooks.items():
        assert pb.archetype_id in archetypes
        assert len(pb.default_stages) >= 3
        assert len(pb.structure.nodes) >= 3
        assert len(pb.structure.edges) >= 3
        assert pb.sanity_bands, f"{pid} missing sanity bands"
        for band in pb.sanity_bands:
            assert band.min < band.max
            assert band.basis.strip()
        for param in pb.parameters:
            assert PARAM_RE.match(param.name)
            assert param.source.strip()

        node_ids = {n.id for n in pb.structure.nodes}
        for edge in pb.structure.edges:
            assert edge.from_node in node_ids, f"{pid} edge unknown source {edge.from_node}"
            assert edge.to_node in node_ids, f"{pid} edge unknown target {edge.to_node}"


def test_agent_strings_and_prompt_load() -> None:
    """UI string bundle and optional LLM system prompt must load cleanly."""
    strings = load_agent_strings("en")
    assert {"phases", "data_modes", "messages", "grades"}.issubset(strings.keys())
    assert strings["data_modes"]["no_database"]["label"]
    assert strings["messages"]["no_db_honored"]

    sys_prompt = load_agent_system_prompt()
    assert "EcoLens LCA Agent" in sys_prompt
    assert "no_database" in sys_prompt


def test_agent_session_supports_hybrid_and_no_database_roundtrip() -> None:
    """AgentSession and PipelinePlan serialize cleanly for both hybrid and no_database modes."""
    for mode in ("hybrid", "no_database"):
        mode_typed: DataMode = mode  # type: ignore[assignment]
        session = AgentSession(
            session_id=f"sess-{mode}",
            phase="plan",
            data_mode=mode_typed,
            prompt="Model LCA of gold mining without database",
            archetype_id="mining_and_metals",
            playbook_id="gold_mining",
            goal=GoalDraft(reasons_for_study="Method check"),
            functional_unit=FunctionalUnitDraft(amount=1.0, unit="kg", product="Refined gold"),
            boundary=BoundaryDraft(scope="cradle_to_gate", region="IN"),
            plan=PipelinePlan(
                title="Gold Mining Pipeline",
                product_name="Refined gold",
                stages=[PipelineStage(id="extract", name="Ore Extraction", node_type="source", stage="cradle")],
                approved=False,
            ),
        )
        raw = session.model_dump_json()
        restored = AgentSession.model_validate_json(raw)
        assert restored.data_mode == mode
        assert restored.plan is not None
        assert restored.plan.stages[0].id == "extract"


def test_playbook_edge_amounts_are_derived_from_formulas() -> None:
    """Static amounts are gone; the loader recomputes them from formula + parameters."""
    playbooks = load_playbooks()

    pe = playbooks["combustion_polyethylene"]
    co2_edge = next(
        edge
        for edge in pe.structure.edges
        if edge.from_node == "incinerator" and edge.flow == "co2_fossil"
    )
    assert co2_edge.amount == pytest.approx(3092.72, rel=1e-4)

    credit_edge = next(edge for edge in pe.structure.edges if edge.avoided)
    assert credit_edge.amount == pytest.approx(2.3517, rel=1e-3)

    gold = playbooks["gold_mining"]
    diesel_edge = next(edge for edge in gold.structure.edges if edge.flow == "diesel")
    assert diesel_edge.amount == pytest.approx(2444.44, rel=1e-4)
