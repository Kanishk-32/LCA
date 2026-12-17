from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from api.index import app
from ecolens.agent.orchestrator import process_turn
from ecolens.agent.schemas import AgentTurnRequest, Answer
from ecolens.engine import compute_pv_lifetime_generation
from ecolens.graph import validate_diagram
from ecolens.models import Edge, FunctionalUnit, Node, ProjectDiagram, ProjectMetadata


def test_pv_generation_reproduces_singh_2024_table19_without_area_confusion() -> None:
    """Verify A=0.75 vs 1.0 separation and 4,972.5 kWh/m2 + ~4.40e-2 kg CO2e/kWh intensity."""
    res = compute_pv_lifetime_generation(
        irradiation_kwh_m2_yr=1700.0,
        module_area_m2=1.0,
        module_efficiency=0.195,
        active_area_factor=0.75,
        performance_ratio=0.80,
        lifetime_years=25.0,
        cradle_to_gate_gwp_kg_co2e=219.0,
    )
    assert res.annual_year1_kwh == pytest.approx(198.9, rel=1e-6)
    assert res.lifetime_kwh == pytest.approx(4972.5, rel=1e-6)
    assert res.manufacturing_intensity_kg_co2e_per_kwh == pytest.approx(219.0 / 4972.5, rel=1e-6)
    assert "do not label as a complete cradle-to-grave footprint" in res.boundary_note.lower()

    # With degradation > 0, lifetime yield is strictly lower
    deg = compute_pv_lifetime_generation(
        irradiation_kwh_m2_yr=1700.0,
        module_area_m2=1.0,
        module_efficiency=0.195,
        active_area_factor=0.75,
        performance_ratio=0.80,
        lifetime_years=25.0,
        degradation_pct_per_yr=0.5,
    )
    assert deg.lifetime_kwh < res.lifetime_kwh

    client = TestClient(app)
    api_resp = client.post(
        "/api/helpers/pv-generation",
        json={
            "irradiation_kwh_m2_yr": 1700.0,
            "module_area_m2": 1.0,
            "module_efficiency": 0.195,
            "active_area_factor": 0.75,
            "performance_ratio": 0.80,
            "lifetime_years": 25.0,
            "cradle_to_gate_gwp_kg_co2e": 219.0,
        },
    )
    assert api_resp.status_code == 200
    assert api_resp.json()["lifetime_kwh"] == pytest.approx(4972.5, rel=1e-6)


def test_double_counting_and_duplicate_credit_audits() -> None:
    """Validation warns when energy source carries direct GHGs or avoided credit appears twice."""
    diag = ProjectDiagram(
        project=ProjectMetadata(
            name="Double Count Check",
            functional_unit=FunctionalUnit(node="prod", amount=1.0, unit="kg"),
            method="gwp100_ar6",
            scope="cradle_to_gate",
        ),
        nodes=[
            Node(id="grid", type="source", name="Grid Supply", stage="gate"),
            Node(id="proc", type="process", name="Assembly", stage="gate"),
            Node(id="prod", type="product", name="Product", stage="gate"),
            Node(id="env", type="environment", name="Environment", stage="gate"),
        ],
        edges=[
            Edge(**{"from": "grid", "to": "proc"}, flow="electricity_grid", kind="energy", amount=10.0, unit="kWh"),
            Edge(**{"from": "grid", "to": "env"}, flow="co2_fossil", kind="emission", amount=7.4, unit="kg"),
            Edge(**{"from": "proc", "to": "env"}, flow="electricity_export", kind="energy", amount=1.0, unit="kWh", avoided=True),
            Edge(**{"from": "proc", "to": "env"}, flow="electricity_export", kind="energy", amount=0.5, unit="kWh", avoided=True),
            Edge(**{"from": "proc", "to": "prod"}, flow="finished_product", kind="material", amount=1.0, unit="kg"),
        ],
    )
    report = validate_diagram(diag)
    codes = {issue.code for issue in report.issues}
    assert "possible_double_counting" in codes
    assert "duplicate_avoided_credit" in codes


def test_solar_pv_india_template_and_15_section_iso_report() -> None:
    """Indian Solar PV case study template solves cleanly, reconciles, and outputs 15 ISO report sections."""
    client = TestClient(app)
    tmpl = client.get("/api/templates/solar_pv_india_2024")
    assert tmpl.status_code == 200
    diag_dict = tmpl.json()["diagram"]

    calc = client.post("/api/calculate", json=diag_dict)
    assert calc.status_code == 200
    calc_json = calc.json()
    assert calc_json["result"]["reconciled"] is True
    assert calc_json["result"]["reconciliation_delta"] < 1e-5
    total_gwp = calc_json["result"]["solution"]["total_impact"]
    assert 180.0 <= total_gwp <= 260.0

    rep = client.post("/api/report", json=diag_dict)
    assert rep.status_code == 200
    rep_json = rep.json()
    assert len(rep_json["report_sections"]) == 15
    assert rep_json["report_sections"][0]["title"] == "Executive Summary"
    assert rep_json["report_sections"][-1]["title"] == "Traceable Calculation Appendix"


def test_comparison_compatibility_warnings_for_mismatched_fu_or_scope() -> None:
    """Comparing incompatible FU units or boundaries sets comparable=False with warnings."""
    client = TestClient(app)
    root = Path(__file__).resolve().parents[1]
    pv_diag = json.loads((root / "data" / "templates" / "solar_pv_india_2024.json").read_text(encoding="utf-8"))
    alt_diag = json.loads(json.dumps(pv_diag))
    alt_diag["project"]["scope"] = "gate_to_gate"
    alt_diag["project"]["grid_region"] = "renewable"

    cmp_resp = client.post("/api/compare", json={"baseline": pv_diag, "alternative": alt_diag})
    assert cmp_resp.status_code == 200
    cmp_json = cmp_resp.json()
    assert cmp_json["comparable"] is False
    assert any("boundaries differ" in w.lower() for w in cmp_json["compatibility_warnings"])
    assert any("grid / geography differs" in w.lower() for w in cmp_json["compatibility_warnings"])
    assert any("scope changed" in c.lower() for c in cmp_json["change_summary"])


def test_freight_renewable_and_recycled_double_credit_audits() -> None:
    """Verify freight tonne-km/vehicle-km math, unsubstantiated renewable warning, and double-credit check."""
    client = TestClient(app)
    f_tkm = client.post(
        "/api/helpers/freight",
        json={
            "basis": "tonne_km",
            "mass_tonnes": 0.02,
            "distance_km": 500.0,
            "emission_factor": 0.10,
            "origin": "Faridabad",
            "destination": "Jaipur",
            "is_estimate": True,
        },
    )
    assert f_tkm.status_code == 200
    assert f_tkm.json()["emissions_kg_co2e"] == pytest.approx(1.0, rel=1e-6)
    assert any("estimate" in w.lower() for w in f_tkm.json()["warnings"])

    f_vkm = client.post(
        "/api/helpers/freight",
        json={
            "basis": "vehicle_km",
            "distance_km": 200.0,
            "emission_factor": 0.85,
            "load_factor": 0.5,
            "empty_return_factor": 1.0,
            "origin": "Plant A",
            "destination": "Site B",
        },
    )
    assert f_vkm.status_code == 200
    assert f_vkm.json()["emissions_kg_co2e"] == pytest.approx(340.0, rel=1e-6)

    diag = ProjectDiagram(
        project=ProjectMetadata(
            name="Renewable & Double Recycling Check",
            functional_unit=FunctionalUnit(node="prod", amount=1.0, unit="kg"),
            method="gwp100_ar6",
            scope="cradle_to_gate",
            grid_region="renewable",
        ),
        nodes=[
            Node(id="alu_rec", type="source", name="Recycled Aluminum", stage="cradle"),
            Node(id="proc", type="process", name="Forming", stage="gate"),
            Node(id="prod", type="product", name="Frame", stage="gate"),
            Node(id="env", type="environment", name="Env", stage="gate"),
        ],
        edges=[
            Edge(**{"from": "alu_rec", "to": "proc"}, flow="recycled_aluminum", kind="material", amount=1.0, unit="kg"),
            Edge(**{"from": "proc", "to": "env"}, flow="recycled_aluminum", kind="material", amount=0.2, unit="kg", avoided=True),
            Edge(**{"from": "proc", "to": "prod"}, flow="finished_product", kind="material", amount=1.0, unit="kg"),
        ],
    )
    report = validate_diagram(diag)
    codes = {issue.code for issue in report.issues}
    assert "unsubstantiated_renewable_claim" in codes
    assert "recycled_content_plus_eol_credit" in codes


def test_crystalline_silicon_pv_playbook_agent_workflow_and_tech_switch() -> None:
    """Agent routes crystalline silicon PV prompts to dedicated playbook with PV formula audit."""
    t0 = process_turn(
        AgentTurnRequest(
            action="start",
            user_input="Build an LCA of 1 m2 mono-crystalline silicon PV module in India — don't use the database",
            data_mode="no_database",
        )
    )
    assert t0.session.playbook_id == "crystalline_silicon_pv"
    assert t0.session.boundary.region == "india"

    done = process_turn(AgentTurnRequest(action="skip_default", session=t0.session))
    assert done.done is True
    assert done.explanation is not None
    assert 180.0 <= done.explanation["total_impact"] <= 260.0
    assert done.explanation["reconciliation"]["reconciled"] is True
    assert any("PV Lifetime Generation" in fa["label"] for fa in done.explanation["formula_audit"])
    assert "limitations_register" in done.explanation and done.explanation["limitations_register"]

    # Switch technology to CdTe thin-film and verify lower GWP matching Singh et al. Table 9
    t_cdte = process_turn(
        AgentTurnRequest(
            action="answer",
            session=t0.session,
            answer=Answer(qid="pv_technology", value="cdte", origin="user"),
        )
    )
    cdte_done = process_turn(AgentTurnRequest(action="skip_default", session=t_cdte.session))
    assert cdte_done.explanation is not None
    assert cdte_done.explanation["total_impact"] < done.explanation["total_impact"] * 0.6
