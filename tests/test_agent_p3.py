from __future__ import annotations

import pytest

from ecolens.agent import (
    AgentSession,
    BoundaryDraft,
    PipelineStage,
    apply_structure_edit,
    build_pipeline_plan,
    load_archetypes,
    load_playbooks,
    parse_intent,
    plan_to_diagram,
    reingest_user_diagram,
    repair_diagram,
    resolve_session_parameters,
    run_qa_gates,
    tools,
)
from ecolens.agent.schemas import StructureEditRequest
from ecolens.databases import DatabaseStore
from ecolens.models import Edge, FunctionalUnit, Node, ProjectDiagram, ProjectMetadata


def _run_pipeline(prompt: str, monkeypatch=None, block_db: bool = False):
    if block_db and monkeypatch is not None:
        def _boom(*args, **kwargs):
            raise AssertionError("DatabaseStore must never be called in no_database mode")

        monkeypatch.setattr(DatabaseStore, "search_processes", _boom)
        monkeypatch.setattr(DatabaseStore, "get_process", _boom)

    archetypes = load_archetypes()
    playbooks = load_playbooks()
    intent = parse_intent(prompt, archetypes=archetypes, playbooks=playbooks)
    arch = archetypes[intent.archetype_id]
    pb = playbooks.get(intent.playbook_id) if intent.playbook_id else None
    plan = build_pipeline_plan(intent, arch, pb)

    session = AgentSession(
        session_id=f"p3-{abs(hash(prompt)) % 10000}",
        phase="structure",
        data_mode=intent.data_mode,
        prompt=prompt,
        archetype_id=arch.id,
        playbook_id=pb.id if pb else None,
        functional_unit=intent.functional_unit,
        boundary=BoundaryDraft(scope=intent.scope, region=intent.grid_region),
        plan=plan,
    )
    outcome = resolve_session_parameters(session, arch, pb)
    session.assumptions = outcome.assumptions
    diagram = plan_to_diagram(session, plan, arch, pb, outcome)
    repaired, val_report, logs = repair_diagram(diagram)
    calc = tools.calculate_project(repaired)
    qa = run_qa_gates(session, repaired, playbook=pb, validation=val_report, calculation=calc)
    return session, repaired, val_report, calc, qa, logs


def test_novel_non_db_product_builds_repairs_and_solves_without_database(monkeypatch) -> None:
    """Any arbitrary product absent from DB builds from first-principles plan, repairs, and solves."""
    session, diagram, val_report, calc, qa, _logs = _run_pipeline(
        "Build an LCA of vertical mushroom farm with cold storage and packaging — don't use the database",
        monkeypatch=monkeypatch,
        block_db=True,
    )
    assert session.data_mode == "no_database"
    assert val_report.valid is True
    assert len(diagram.nodes) >= 6
    assert any(n.id == "cold_storage" for n in diagram.nodes)
    assert all(n.sub_diagram is None for n in diagram.nodes)
    assert calc.result.solution.total_impact > 0.0
    xcheck = next(g for g in qa.gates if g.id == "G-XCHECK")
    assert xcheck.status == "na"
    assert qa.valid is True
    assert qa.grade in {"B", "C"}


def test_polyethylene_combustion_no_db_passes_sanity_and_skips_xcheck(monkeypatch) -> None:
    """PE combustion without database solves exact stoichiometry and keeps G-SANITY green."""
    session, _diagram, val_report, calc, qa, _logs = _run_pipeline(
        "Build an LCA of combustion of polyethylene — don't use the database",
        monkeypatch=monkeypatch,
        block_db=True,
    )
    assert session.playbook_id == "combustion_polyethylene"
    assert val_report.valid is True
    gross = sum(b.impact for b in calc.result.contributions.by_box if b.impact > 0.0) / calc.result.functional_unit_amount
    assert 2.5 <= gross <= 3.6
    sanity = next(g for g in qa.gates if g.id == "G-SANITY")
    assert sanity.status == "pass"
    xcheck = next(g for g in qa.gates if g.id == "G-XCHECK")
    assert xcheck.status == "na"
    assert qa.grade in {"B", "C"}


def test_gold_mining_playbook_builds_and_solves_within_band() -> None:
    """Gold mining playbook validates, solves (~10^4 kg CO2e/kg), and passes sanity & completeness."""
    session, _diagram, val_report, calc, qa, _logs = _run_pipeline(
        "Model LCA of 1 kg gold mining",
    )
    assert session.playbook_id == "gold_mining"
    assert val_report.valid is True
    assert 3000.0 <= calc.result.impact_per_unit <= 60000.0
    assert next(g for g in qa.gates if g.id == "G-SANITY").status == "pass"
    assert next(g for g in qa.gates if g.id == "G-COMPLETE").status == "pass"


def test_conversational_structure_edits_and_canvas_reingest_stay_solvable() -> None:
    """Add stage, add credit, strip DB links, free-text edit, and re-ingest preserve solvability."""
    session, diagram, _vr, _calc, _qa, _logs = _run_pipeline("Build an LCA of a cotton T-shirt")

    with_stage, ch1 = apply_structure_edit(
        diagram,
        StructureEditRequest(
            operation="add_stage",
            stage=PipelineStage(
                id="dyeing_finishing",
                name="Textile Dyeing & Finishing",
                node_type="process",
                stage="gate",
                ghg_scope="scope_1",
            ),
        ),
    )
    assert ch1 and any(n.id == "dyeing_finishing" for n in with_stage.nodes)

    unchanged, guidance = apply_structure_edit(with_stage, StructureEditRequest(instruction="Add a recycling credit"))
    assert unchanged == with_stage and "No credit applied" in guidance[0]
    with_credit, ch2 = apply_structure_edit(with_stage, StructureEditRequest(
        operation="add_credit", recovered_kg=0.1, substitution_ratio=0.8,
        displaced_flow="aluminum_ingot", evidence="Test recovery record"))
    assert ch2 and any(e.avoided and e.amount == pytest.approx(0.08) for e in with_credit.edges)

    stripped, _ = apply_structure_edit(with_credit, StructureEditRequest(operation="strip_db_links"), data_mode="no_database")
    assert stripped.project.data_status == "structural"
    assert all(n.sub_diagram is None for n in stripped.nodes)

    reingested = reingest_user_diagram(session, stripped)
    repaired, vr, _ = repair_diagram(reingested)
    assert vr.valid is True
    sol = tools.calculate_project(repaired)
    assert sol.result.solution.total_impact != 0.0


def test_repair_diagram_fixes_corrupted_graph_across_issue_codes() -> None:
    """Broken graphs (self-loops, broken targets, bad units, unlinked sinks, no provenance) self-heal."""
    broken = ProjectDiagram(
        project=ProjectMetadata(
            name="Broken Test",
            functional_unit=FunctionalUnit(node="missing_product", amount=1.0, unit="badunit"),
            method="gwp100_ar6",
            scope="gate_to_gate",
            grid_region="global_average",
            comparative_assertion=True,
        ),
        nodes=[
            Node(id="dup", type="source", name="Feedstock", stage="cradle"),
            Node(id="dup", type="process", name="Reactor", stage="cradle"),  # duplicate id & out-of-scope stage
            Node(id="final_out", type="product", name="Product", stage="gate"),
        ],
        edges=[
            Edge(**{"from": "dup", "to": "dup"}, flow="raw_material", kind="material", amount=0.0, unit="litres"),
            Edge(**{"from": "dup", "to": "final_out"}, flow="co2_fossil", kind="emission", amount=2.5, unit="badu"),
        ],
    )

    repaired, val_report, logs = repair_diagram(broken)
    assert logs
    assert val_report.valid is False
    assert repaired.project.comparative_assertion is True
    assert repaired.project.functional_unit.unit == "badunit"
    assert repaired.edges[0].amount == 0
    assert repaired.edges[1].unit == "badu"
