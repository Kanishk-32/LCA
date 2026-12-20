from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from api.index import app
from ecolens.data_io import get_template, load_methods
from ecolens.graph import parse_diagram, validate_diagram
from ecolens.models import ProjectDiagram


def test_iso_goal_scope_validation_and_report_compliance() -> None:
    client = TestClient(app)
    diagram = get_template("bakery").diagram.model_copy(deep=True)
    diagram.project.intended_application = None
    diagram.project.reasons_for_study = None
    diagram.project.intended_audience = None
    diagram.project.cut_off_criteria = None
    diagram.project.assumptions_limitations = None
    diagram.project.conclusions_recommendations = None
    diagram.project.comparative_assertion = True
    diagram.project.critical_review_type = None

    val_res = client.post("/api/check", json=diagram.model_dump(by_alias=True))
    assert val_res.status_code == 200
    vdata = val_res.json()
    assert any(i["code"] == "comparative_assertion_needs_review" for i in vdata["issues"])

    rep_incomplete = client.post("/api/report", json=diagram.model_dump(by_alias=True))
    assert rep_incomplete.status_code == 200
    r_inc = rep_incomplete.json()
    assert len(r_inc["interpretation_checklist"]) == 4
    iso_by_id = {x["id"]: x for x in r_inc["iso_compliance"]}
    assert iso_by_id["goal_and_scope"]["status"] is False
    assert iso_by_id["cut_off_criteria"]["status"] is False
    assert iso_by_id["critical_review"]["status"] is False
    assert iso_by_id["interpretation_written"]["status"] is False

    diagram.project.intended_application = "Process hotspot screening"
    diagram.project.reasons_for_study = "Compare electric vs gas oven routes"
    diagram.project.intended_audience = "External consumers"
    diagram.project.critical_review_type = "interested_party_panel"
    diagram.project.cut_off_criteria = "<1% mass and energy"
    diagram.project.assumptions_limitations = "Starter generic grid factors used"
    diagram.project.conclusions_recommendations = "Electrify with low-carbon PPA"

    val_ok = client.post("/api/check", json=diagram.model_dump(by_alias=True))
    assert val_ok.status_code == 200
    assert not any(
        i["code"] == "comparative_assertion_needs_review" for i in val_ok.json()["issues"]
    )

    rep_ok = client.post("/api/report", json=diagram.model_dump(by_alias=True))
    assert rep_ok.status_code == 200
    iso_ok = {x["id"]: x for x in rep_ok.json()["iso_compliance"]}
    assert all(item["status"] is True for item in iso_ok.values())


def test_energy_balance_with_and_without_waste_heat() -> None:
    base_payload = {
        "project": {
            "name": "Energy Balance Test",
            "functional_unit": {"node": "prod", "amount": 1.0, "unit": "unit"},
            "method": "ipcc_ar6_gwp100",
            "energy_balance_tolerance_pct": 5.0,
        },
        "nodes": [
            {"id": "src_heat", "name": "Process Heat Supply", "type": "source", "x": 0, "y": 0},
            {
                "id": "proc_oven",
                "name": "Oven",
                "type": "process",
                "reference_amount": 1.0,
                "reference_unit": "unit",
                "x": 200,
                "y": 0,
            },
            {"id": "prod", "name": "Baked Item", "type": "product", "x": 400, "y": 0},
            {"id": "env", "name": "Environment", "type": "environment", "x": 200, "y": 150},
        ],
        "edges": [
            {
                "from": "src_heat",
                "to": "proc_oven",
                "flow": "process_heat",
                "kind": "energy",
                "amount": 55.0,
                "unit": "MJ",
            },
            {
                "from": "proc_oven",
                "to": "prod",
                "flow": "item",
                "kind": "material",
                "amount": 1.0,
                "unit": "unit",
            },
            {
                "from": "proc_oven",
                "to": "env",
                "flow": "waste_heat",
                "kind": "emission",
                "amount": 55.0,
                "unit": "MJ",
            },
        ],
    }

    balanced = ProjectDiagram.model_validate(base_payload)
    rep_bal = validate_diagram(balanced)
    assert len(rep_bal.energy_balances) == 1
    eb = rep_bal.energy_balances[0]
    assert eb.energy_in_mj == pytest.approx(55.0)
    assert eb.energy_out_mj == pytest.approx(55.0)
    assert eb.waste_heat_untracked is False
    assert eb.within_tolerance is True
    assert not any(i.code == "energy_balance_mismatch" for i in rep_bal.issues)

    # Unbalanced thermal output (55 MJ in vs 20 MJ out) must emit warning
    unbalanced_payload = {
        **base_payload,
        "edges": [
            base_payload["edges"][0],
            base_payload["edges"][1],
            {**base_payload["edges"][2], "amount": 20.0},
        ],
    }
    unbalanced = ProjectDiagram.model_validate(unbalanced_payload)
    rep_unbal = validate_diagram(unbalanced)
    assert rep_unbal.energy_balances[0].within_tolerance is False
    assert any(i.code == "energy_balance_mismatch" for i in rep_unbal.issues)

    # Omitted waste_heat edge should mark waste_heat_untracked=True with no mismatch warning
    untracked_payload = {
        **base_payload,
        "edges": [base_payload["edges"][0], base_payload["edges"][1]],
    }
    untracked = ProjectDiagram.model_validate(untracked_payload)
    rep_untr = validate_diagram(untracked)
    assert rep_untr.energy_balances[0].waste_heat_untracked is True
    assert rep_untr.energy_balances[0].within_tolerance is True
    assert not any(i.code == "energy_balance_mismatch" for i in rep_untr.issues)

    # Verify parse_diagram builds cleanly on balanced model
    assert len(parse_diagram(balanced).technosphere_nodes) >= 1


def test_normalization_grouping_and_weighting() -> None:
    client = TestClient(app)
    diagram = get_template("bakery").diagram.model_copy(deep=True)
    primary_method = diagram.project.method
    methods = load_methods()
    assert primary_method in methods

    norm_ref = 150_000_000.0
    weight = 2.5
    diagram.project.normalization_factors = {primary_method: norm_ref}
    diagram.project.weighting_factors = {primary_method: weight}
    diagram.project.grouping_labels = {primary_method: "Climate Group"}

    res = client.post("/api/calculate", json=diagram.model_dump(by_alias=True))
    assert res.status_code == 200
    data = res.json()["result"]

    cat_map = {c["method_id"]: c for c in data["category_impacts"]}
    c = cat_map[primary_method]
    expected_neb = c["total_impact"] / norm_ref
    expected_wt = expected_neb * weight

    assert c["normalization_ref"] == pytest.approx(norm_ref)
    assert c["normalized_impact"] == pytest.approx(expected_neb)
    assert c["weight_factor"] == pytest.approx(weight)
    assert c["weighted_score"] == pytest.approx(expected_wt)
    assert c["group_label"] == "Climate Group"

    nw = data["normalization_weighting"]
    assert nw["active"] is True
    assert nw["normalized_count"] == 1
    assert nw["weighted_count"] == 1
    assert nw["total_weighted_score"] == pytest.approx(expected_wt)


def test_infrastructure_amortization_endpoint() -> None:
    client = TestClient(app)
    res = client.post(
        "/api/helpers/infrastructure-amortization",
        json={
            "facilities": 1.0,
            "annual_production": 100_000_000.0,
            "lifetime_years": 50.0,
            "production_unit": "glass",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["amortized_per_unit"] == pytest.approx(2e-10)
    assert body["total_lifetime_output"] == pytest.approx(5_000_000_000.0)
    assert body["production_unit"] == "glass"

    bad = client.post(
        "/api/helpers/infrastructure-amortization",
        json={"facilities": 1.0, "annual_production": 0.0, "lifetime_years": 25.0},
    )
    assert bad.status_code == 422
