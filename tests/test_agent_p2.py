from __future__ import annotations

import pytest

from ecolens.agent import (
    AgentSession,
    Answer,
    BoundaryDraft,
    FunctionalUnitDraft,
    PipelineStage,
    apply_plan_edit,
    build_pipeline_plan,
    convert_agent_unit,
    gold_ore_metrics,
    load_archetypes,
    load_playbooks,
    needs_user_confirmation,
    parse_intent,
    rank_db_candidates,
    resolve_session_parameters,
    sanitize_prompt_text,
    stoich_co2_kg,
    tools,
)
from ecolens.agent.schemas import PlanEdit
from ecolens.databases import DatabaseStore, DbProcessSummary


def test_intent_classifies_novel_prompts_and_no_database_flag() -> None:
    """Any arbitrary product parses cleanly and detects explicit no_database demands."""
    mushroom = parse_intent("Model an LCA of 10 kg vertical mushroom farm with cold storage and packaging in Europe")
    assert mushroom.data_mode == "hybrid"
    assert mushroom.archetype_id == "agriculture_and_food"
    assert mushroom.playbook_id is None
    assert mushroom.functional_unit.amount == pytest.approx(10.0)
    assert mushroom.functional_unit.unit == "kg"
    assert mushroom.grid_region == "europe"
    assert "cold storage" in mushroom.operations
    assert "packaging" in mushroom.operations

    no_db = parse_intent("Build an LCA of combustion of polyethylene — don't use the database")
    assert no_db.data_mode == "no_database"
    assert no_db.explicit_no_db_requested is True
    assert no_db.playbook_id == "combustion_polyethylene"

    gold = parse_intent("LCA of 1 kg gold mining in India")
    assert gold.playbook_id == "gold_mining"
    assert gold.archetype_id == "mining_and_metals"
    assert gold.grid_region == "india"

    saas = parse_intent("LCA of a cloud SaaS analytics server without database")
    assert saas.data_mode == "no_database"
    assert saas.archetype_id == "digital_and_service"


def test_planner_builds_custom_stages_without_db_and_supports_edits() -> None:
    """Planner proposes domain-tailored stages without DB access and handles plan edits cleanly."""
    archetypes = load_archetypes()
    playbooks = load_playbooks()

    intent = parse_intent(
        "Build an LCA of vertical mushroom farm with cold storage, packaging, and recycling — don't use the database",
        archetypes=archetypes,
        playbooks=playbooks,
    )
    arch = archetypes[intent.archetype_id]
    plan = build_pipeline_plan(intent, arch, playbook=None)

    stage_ids = [s.id for s in plan.stages]
    assert len(stage_ids) >= 7
    assert "cold_storage" in stage_ids
    assert "eol_recovery" in stage_ids
    # Packaging is already covered by agriculture_and_food's 'processing_and_cooking' stage ("Food Processing & Packaging")
    assert any("packaging" in s.name.lower() for s in plan.stages)
    assert any(s.node_type == "product" for s in plan.stages)
    assert any(s.node_type == "environment" for s in plan.stages)
    assert "database lookup disabled" in plan.rationale.lower()

    edited = apply_plan_edit(
        plan,
        PlanEdit(
            operation="add_stage",
            stage=PipelineStage(
                id="substrate_composting",
                name="Spent Substrate Composting",
                node_type="waste",
                stage="grave",
                default_flows=["organic_feedstock"],
            ),
        ),
    )
    assert any(s.id == "substrate_composting" for s in edited.stages)

    renamed = apply_plan_edit(edited, PlanEdit(operation="rename_stage", stage_id="substrate_composting", new_name="Substrate Bio-Composting"))
    assert next(s for s in renamed.stages if s.id == "substrate_composting").name == "Substrate Bio-Composting"

    removed = apply_plan_edit(renamed, PlanEdit(operation="remove_stage", stage_id="substrate_composting"))
    assert all(s.id != "substrate_composting" for s in removed.stages)


def test_no_database_strictly_blocks_dbmatch_tools_and_resolver(monkeypatch) -> None:
    """In no_database mode, neither tools, dbmatch, nor resolver may touch DatabaseStore."""
    def _boom(*args, **kwargs):
        raise AssertionError("DatabaseStore must never be queried when data_mode == 'no_database'")

    monkeypatch.setattr(DatabaseStore, "search_processes", _boom)
    monkeypatch.setattr(DatabaseStore, "get_process", _boom)

    assert rank_db_candidates("polyethylene incineration", data_mode="no_database") == []

    with pytest.raises(tools.DatabaseDisabledError):
        tools.search_db_processes("urea", data_mode="no_database")

    archetypes = load_archetypes()
    playbooks = load_playbooks()
    pb = playbooks["combustion_polyethylene"]
    arch = archetypes[pb.archetype_id]

    sess = AgentSession(
        session_id="no-db-test",
        phase="questions",
        data_mode="no_database",
        prompt="Combustion of polyethylene no database",
        archetype_id=arch.id,
        playbook_id=pb.id,
        boundary=BoundaryDraft(scope="cradle_to_grave", region="global_average"),
        answers=[
            Answer(qid="burning_route", value="open_burning", origin="user"),
            Answer(qid="moisture_pct", value=5.0, unit="%", origin="user"),
        ],
    )
    outcome = resolve_session_parameters(sess, arch, pb)
    assert outcome.selected_db_ref is None
    assert outcome.db_candidates == []
    assert outcome.params["EL_EFFICIENCY"] == pytest.approx(0.0)
    assert outcome.params["DRY_SHARE"] == pytest.approx(0.95)
    assert all(rf.origin != "database" for rf in outcome.resolved_flows)
    assert len(outcome.assumptions) >= 1  # defaulted questions logged visibly


def test_calc_stoichiometry_units_and_gold_metrics() -> None:
    """Verify stoichiometric PE oxidation, troy oz ore-grade conversion, and gold mass math."""
    co2 = stoich_co2_kg(mass_kg=1000.0, carbon_fraction=0.856, dry_share=0.996, oxidation_fraction=0.99)
    assert co2 == pytest.approx(3093.314, rel=1e-3)

    assert convert_agent_unit(1.0, "oz/t", "g/t") == pytest.approx(31.1034768, rel=1e-6)
    assert convert_agent_unit(2500.0, "kWh", "MWh") == pytest.approx(2.5)
    assert convert_agent_unit(1.0, "troy_oz", "g") == pytest.approx(31.1034768, rel=1e-6)

    gold = gold_ore_metrics(grade_g_per_t=2.0, recovery=0.90, strip_ratio=3.0)
    assert gold["ore_t"] == pytest.approx(555.5556, rel=1e-4)
    assert gold["total_rock_t"] == pytest.approx(2222.2222, rel=1e-4)
    assert gold["electricity_mwh"] == pytest.approx(15.5556, rel=1e-4)


def test_dbmatch_ranks_candidates_deterministically_and_flags_low_confidence() -> None:
    """Verify deterministic DB ranking scores exact unit/geo matches highest."""
    class _FakeStore:
        def search_processes(self, q: str = "", geography=None, limit: int = 20):
            return [
                DbProcessSummary(
                    db_id="other_db",
                    process_id="p-weak",
                    name="Plastic packaging disposal",
                    geography="US",
                    category="Waste",
                    unit="t",
                    amount=1.0,
                ),
                DbProcessSummary(
                    db_id="bafu_2026",
                    process_id="p-strong",
                    name="Disposal, polyethylene, municipal incineration",
                    geography="CH",
                    category="Waste treatment",
                    unit="kg",
                    amount=1.0,
                ),
            ]

    ranked = rank_db_candidates(
        ["polyethylene municipal incineration"],
        data_mode="hybrid",
        prefer_geo=["CH", "RER"],
        prefer_unit="kg",
        store=_FakeStore(),  # type: ignore[arg-type]
    )
    assert len(ranked) == 2
    assert ranked[0].process_id == "p-strong"
    assert ranked[0].score > ranked[1].score
    assert not needs_user_confirmation(ranked, threshold=0.80)

    low_ranked = [ranked[1].model_copy(update={"score": 0.45})]
    assert needs_user_confirmation(low_ranked, threshold=0.80)


def test_resolver_converts_unit_answers_and_logs_prompt_sanitization() -> None:
    """Ensure unit conversion on user answers (e.g. oz/t -> g/t) and control-char stripping work."""
    assert sanitize_prompt_text("LCA\x00 of \n gold   mining") == "LCA of gold mining"

    archetypes = load_archetypes()
    playbooks = load_playbooks()
    pb = playbooks["gold_mining"]
    arch = archetypes[pb.archetype_id]

    sess = AgentSession(
        session_id="gold-unit-test",
        phase="questions",
        data_mode="no_database",
        prompt="LCA of gold mining",
        archetype_id=arch.id,
        playbook_id=pb.id,
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="kg", product="refined gold"),
        answers=[
            Answer(qid="ore_grade", value=0.1, unit="oz/t", origin="user"),
            Answer(qid="mine_type", value="underground", origin="user"),
        ],
    )
    outcome = resolve_session_parameters(sess, arch, pb)
    assert outcome.params["GRADE_G_PER_T"] == pytest.approx(3.11034768, rel=1e-5)
    assert outcome.params["STRIP_RATIO"] == pytest.approx(0.2)
    assert any(a.id == "A1" for a in outcome.assumptions)
