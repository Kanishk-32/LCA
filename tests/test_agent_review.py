"""Study integrity checks: exercise real solves rather than success strings."""
from __future__ import annotations

import pytest

from ecolens.agent import tools
from ecolens.agent.flowsheet import _ground_diagram
from ecolens.agent.orchestrator import process_turn
from ecolens.agent.schemas import AgentTurnRequest, Answer, StructureEditRequest
from ecolens.agent.structure import apply_structure_edit
from ecolens.engine.parameters import resolve_diagram_parameters


def study(prompt):
    start = process_turn(AgentTurnRequest(action="start", data_mode="no_database", user_input=prompt))
    assert not start.diagram_changed
    result = process_turn(AgentTurnRequest(action="skip_default", session=start.session))
    assert result.done and result.diagram_changed
    return result


def test_formula_edit_changes_pv_electricity_not_water():
    baseline = study("1 m2 crystalline silicon solar PV panel in India")
    changed = process_turn(AgentTurnRequest(action="modify_structure", session=baseline.session,
                                           user_input="Reduce electricity by 50%"))
    resolved = resolve_diagram_parameters(changed.diagram)
    amounts = {e.flow: e.amount for e in resolved.edges}
    assert amounts["electricity_grid"] == pytest.approx(0.007)
    assert amounts["process_water"] == next(e.amount for e in baseline.diagram.edges if e.flow == "process_water")
    assert changed.explanation["total_impact"] < baseline.explanation["total_impact"]
    assert changed.diagram_changed
    assert not next(e.avoided for e in changed.diagram.edges if e.flow == "electricity_grid")


def test_edit_answer_preserves_manual_edits_and_measured_evidence():
    baseline = study("1 m2 crystalline silicon solar PV panel in India")
    canvas = baseline.diagram.model_copy(deep=True)
    canvas.nodes[0].x = 345
    canvas.project.name = "Manual rename"
    changed = process_turn(AgentTurnRequest(action="change_answer", session=baseline.session, diagram=canvas,
        answer=Answer(qid="pv_assembly_electricity", value=0.012, unit="MWh", measured=True, evidence="Meter 3")))
    assert changed.diagram.nodes[0].x == 345
    assert changed.diagram.project.name == "Manual rename"
    edge = next(e for e in changed.diagram.edges if e.flow == "electricity_grid")
    assert edge.amount == pytest.approx(0.012)
    assert "Meter 3" in edge.source
    assert not any(a.text.startswith("How much electricity") for a in changed.session.assumptions)


def test_invalid_answers_do_not_mutate_session():
    start = process_turn(AgentTurnRequest(action="start", data_mode="no_database", user_input="1 t granular urea"))
    for fields in (dict(value=""), dict(value=1, unit="kg"), dict(value=float("inf")), dict(value=1, measured=True)):
        with pytest.raises(ValueError):
            process_turn(AgentTurnRequest(action="answer", session=start.session,
                                          answer=Answer(qid="plant_electricity_kwh", **fields)))
    assert not start.session.answers
    result = process_turn(AgentTurnRequest(action="change_answer", session=start.session,
        answer=Answer(qid="plant_electricity_kwh", value=0.3, unit="MWh")))
    assert next(p.value for p in result.diagram.parameters if p.name == "ELECTRICITY_KWH_PER_T") == pytest.approx(300)
    assert next(r.ref for r in result.session.resolved if r.flow == "ELECTRICITY_KWH_PER_T").startswith("User estimate")


def test_current_canvas_read_only_and_measurement_sensitivity():
    result = study("1 m2 solar PV panel")
    active = result.diagram.model_copy(deep=True)
    active.project.grid_region = "france"
    active.nodes[0].x = 555
    original = active.model_dump_json()
    for prompt in ("What is my biggest hotspot?", "What if I switch to India grid?", "Should I add a recycling credit?"):
        answer = process_turn(AgentTurnRequest(action="modify_structure", session=result.session, diagram=active, user_input=prompt))
        assert not answer.diagram_changed and answer.session.diagram == active
        assert answer.explanation["total_impact"] == pytest.approx(tools.calculate_project(active).result.solution.total_impact)
    advice = process_turn(AgentTurnRequest(action="measure_next", session=result.session, diagram=active))
    assert not advice.diagram_changed and advice.measurements
    assert advice.measurements == sorted(advice.measurements, key=lambda r: -r["swing"])
    assert all(r["swing"] > 0 and r["low"] <= r["current"] <= r["high"] for r in advice.measurements)
    assert active.model_dump_json() == original


def test_standalone_keeps_manual_nested_model():
    result = study("1 m2 solar PV panel")
    result.diagram.nodes[0].sub_diagram = {"nodes": [], "edges": []}
    result.diagram.nodes[1].sub_diagram = {"provider_meta": {"db_id": "test"}}
    updated, _ = apply_structure_edit(result.diagram, StructureEditRequest(operation="strip_db_links"))
    assert updated.nodes[0].sub_diagram == {"nodes": [], "edges": []}
    assert updated.nodes[1].sub_diagram is None


def test_missing_substances_are_not_mapped_to_co2_or_power():
    draft = {"nodes": [{"id": key, "type": typ} for key, typ in [("input", "source"), ("make", "process"),
              ("out", "product"), ("air", "environment")]],
             "edges": [{"from": a, "to": b, "flow": f, "kind": k, "unit": u, "amount": 1.0}
                       for a,b,f,k,u in [("input", "make", "unknown_fuel", "energy", "MJ"),
                                          ("make", "out", "finished_product", "material", "kg"),
                                          ("make", "air", "unknown_refrigerant", "emission", "kg")]]}
    grounded = _ground_diagram(draft, prompt="test", product_name="test", fu_amount=1, fu_unit="kg",
                               scope="cradle_to_gate", grid_region="india", data_mode="no_database")
    assert grounded is not None
    assert {e.flow for e in grounded[1].edges} == {"unmapped_unknown_fuel", "unmapped_unknown_refrigerant", "finished_product"}
