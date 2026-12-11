from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.index import app
from ecolens.data_io import get_template, load_methods
from ecolens.engine import MatrixBuildError, run_lca
from ecolens.graph import validate_diagram
from ecolens.models import ProjectDiagram


def test_grid_region_changes_calculated_electricity_co2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ECOLENS_GRID_REGION", raising=False)
    methods = load_methods()
    gwp = methods["gwp100_ar6"]

    base_payload = {
        "project": {
            "name": "Grid Sensitivity",
            "functional_unit": {"node": "prod", "amount": 1, "unit": "t"},
            "method": "gwp100_ar6",
            "grid_region": "global_fossil",
        },
        "nodes": [
            {"id": "grid", "type": "source", "name": "Grid"},
            {"id": "plant", "type": "process", "name": "Plant"},
            {"id": "prod", "type": "product", "name": "Product"},
        ],
        "edges": [
            {"from": "grid", "to": "plant", "flow": "electricity_grid", "kind": "energy", "amount": 1.0, "unit": "MWh"},
            {"from": "plant", "to": "prod", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "t"},
        ],
    }

    res_global = run_lca(ProjectDiagram.model_validate(base_payload), gwp)

    eu_payload = {**base_payload, "project": {**base_payload["project"], "grid_region": "europe"}}
    res_eu = run_lca(ProjectDiagram.model_validate(eu_payload), gwp)

    ren_payload = {**base_payload, "project": {**base_payload["project"], "grid_region": "renewable"}}
    res_ren = run_lca(ProjectDiagram.model_validate(ren_payload), gwp)

    # Every electricity_grid background pollutant is now region-aware: CO2 uses the
    # published grid factor and, where no regional pollutant factor exists, CH4/N2O/
    # NOx/SOx/PM are scaled by the region CO2 intensity ratio (200/740 or 50/740).
    assert res_global.solution.inventory["co2_fossil"] == pytest.approx(740.0)
    assert res_eu.solution.inventory["co2_fossil"] == pytest.approx(200.0)
    assert res_ren.solution.inventory["co2_fossil"] == pytest.approx(50.0)
    assert res_eu.solution.inventory["ch4_fossil"] < res_global.solution.inventory["ch4_fossil"]
    assert res_ren.solution.inventory["nox"] < res_global.solution.inventory["nox"]
    assert res_global.solution.total_impact - res_eu.solution.total_impact == pytest.approx(555.7252, rel=1e-4)
    assert res_global.solution.total_impact - res_ren.solution.total_impact == pytest.approx(710.0933, rel=1e-4)
    assert res_eu.scope_breakdown is not None
    assert res_global.scope_breakdown is not None
    assert res_global.scope_breakdown.scope_2_impact - res_eu.scope_breakdown.scope_2_impact == pytest.approx(555.7252, rel=1e-4)


def test_env_grid_region_fallback_and_project_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ECOLENS_GRID_REGION", "nordic")
    methods = load_methods()
    gwp = methods["gwp100_ar6"]

    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Env Fallback",
                "functional_unit": {"node": "prod", "amount": 1, "unit": "t"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "grid", "type": "source", "name": "Grid"},
                {"id": "plant", "type": "process", "name": "Plant"},
                {"id": "prod", "type": "product", "name": "Product"},
            ],
            "edges": [
                {"from": "grid", "to": "plant", "flow": "electricity_grid", "kind": "energy", "amount": 1.0, "unit": "MWh"},
                {"from": "plant", "to": "prod", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "t"},
            ],
        }
    )
    res_env = run_lca(diagram, gwp)
    # Nordic (45 kg/MWh) + 0.528*29.8 CH4 + 0.0213*273 N2O = 66.55 kg CO2e
    assert res_env.solution.inventory["co2_fossil"] == pytest.approx(45.0)

    explicit = diagram.model_copy(deep=True)
    explicit.project.grid_region = "united_states"
    res_explicit = run_lca(explicit, gwp)
    assert res_explicit.solution.inventory["co2_fossil"] == pytest.approx(420.0)


def test_unknown_grid_region_raises_422_and_library_endpoint_lists_regions() -> None:
    client = TestClient(app)
    resp = client.get("/api/library/grid_regions")
    assert resp.status_code == 200
    regions = {item["region"] for item in resp.json()}
    assert {"global_fossil", "europe", "india", "nordic", "renewable"} <= regions

    diagram = get_template("bakery").diagram.model_dump(by_alias=True)
    diagram["project"]["grid_region"] = "mars_grid"
    bad = client.post("/api/calculate", json=diagram)
    assert bad.status_code == 422

    with pytest.raises(MatrixBuildError):
        run_lca(ProjectDiagram.model_validate(diagram), load_methods()["gwp100_ar6"])


def test_compare_endpoint_reflects_grid_region_switch() -> None:
    client = TestClient(app)
    base = get_template("bakery").diagram.model_dump(by_alias=True)
    base["project"]["grid_region"] = "global_fossil"
    alt = get_template("bakery").diagram.model_dump(by_alias=True)
    alt["project"]["grid_region"] = "renewable"

    cmp_resp = client.post("/api/compare", json={"baseline": base, "alternative": alt})
    assert cmp_resp.status_code == 200
    data = cmp_resp.json()
    # Bakery uses 80 kWh = 0.08 MWh. All grid pollutants scale with the region's
    # CO2 intensity, so the delta includes CH4/N2O in addition to CO2.
    assert data["delta_impact"] == pytest.approx(-56.8075, rel=1e-4)


def test_runtime_config_endpoint_exposes_ui_defaults() -> None:
    client = TestClient(app)
    resp = client.get("/api/config")
    assert resp.status_code == 200
    data = resp.json()
    assert data["mc_iterations"] == 250
    assert data["mc_min_iterations"] <= data["mc_iterations"] <= data["mc_max_iterations"]
    assert data["sensitivity_steps"] == 7
    assert data["search_limit"] <= data["max_search_limit"]
    assert data["max_upload_mb"] == 95
    assert data["uncertainty_sd_pct"] == pytest.approx(10.0)


def test_project_mass_balance_tolerance_is_configurable() -> None:
    diagram = get_template("ammonia_urea").diagram.model_copy(deep=True)
    strict_report = validate_diagram(diagram)
    assert any(w.code == "mass_balance_mismatch" for w in strict_report.warnings)

    diagram.project.mass_balance_tolerance_pct = 50.0
    relaxed_report = validate_diagram(diagram)
    assert not any(w.code == "mass_balance_mismatch" for w in relaxed_report.warnings)
