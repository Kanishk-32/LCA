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
            "grid_region": "global_average",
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

    # Every electricity_grid background pollutant uses the 2025 OWID/Ember actual intensities
    # and scales non-CO2 pollutants proportionally when no regional pollutant row exists.
    assert res_global.solution.inventory["co2_fossil"] == pytest.approx(458.29)
    assert res_eu.solution.inventory["co2_fossil"] == pytest.approx(209.90)
    assert res_ren.solution.inventory["co2_fossil"] == pytest.approx(24.0)
    assert res_eu.solution.inventory["ch4_fossil"] < res_global.solution.inventory["ch4_fossil"]
    assert res_ren.solution.inventory["nox"] < res_global.solution.inventory["nox"]
    assert res_global.solution.total_impact > res_eu.solution.total_impact > res_ren.solution.total_impact
    assert res_eu.scope_breakdown is not None
    assert res_global.scope_breakdown is not None
    assert res_global.scope_breakdown.scope_2_impact > res_eu.scope_breakdown.scope_2_impact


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
    # Nordic 2025 avg (31.69 kg/MWh)
    assert res_env.solution.inventory["co2_fossil"] == pytest.approx(31.69)

    explicit = diagram.model_copy(deep=True)
    explicit.project.grid_region = "united_states"
    res_explicit = run_lca(explicit, gwp)
    assert res_explicit.solution.inventory["co2_fossil"] == pytest.approx(384.4)


def test_unknown_grid_region_raises_422_and_library_endpoint_lists_regions() -> None:
    client = TestClient(app)
    resp = client.get("/api/library/grid_regions")
    assert resp.status_code == 200
    regions = {item["region"] for item in resp.json()}
    assert "global_fossil" not in regions
    assert {"global_average", "europe", "india", "nordic", "renewable", "united_kingdom"} <= regions

    diagram = get_template("bakery").diagram.model_dump(by_alias=True)
    diagram["project"]["grid_region"] = "mars_grid"
    bad = client.post("/api/calculate", json=diagram)
    assert bad.status_code == 422

    with pytest.raises(MatrixBuildError):
        run_lca(ProjectDiagram.model_validate(diagram), load_methods()["gwp100_ar6"])


def test_compare_endpoint_reflects_grid_region_switch() -> None:
    client = TestClient(app)
    base = get_template("bakery").diagram.model_dump(by_alias=True)
    base["project"]["grid_region"] = "global_average"
    alt = get_template("bakery").diagram.model_dump(by_alias=True)
    alt["project"]["grid_region"] = "renewable"

    cmp_resp = client.post("/api/compare", json={"baseline": base, "alternative": alt})
    assert cmp_resp.status_code == 200
    data = cmp_resp.json()
    assert data["delta_impact"] < -34.0


def test_custom_grid_override_and_live_grid_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    import io
    import json as _json
    from ecolens.data_io import grid as grid_mod

    client = TestClient(app)
    diag = {
        "project": {
            "name": "Custom Grid Test",
            "functional_unit": {"node": "prod", "amount": 1, "unit": "t"},
            "method": "gwp100_ar6",
            "grid_region": "custom",
            "custom_grid_co2_per_mwh": 125.5,
            "custom_grid_source": "Facility PPA Meter 2026",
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
    calc = client.post("/api/calculate", json=diag)
    assert calc.status_code == 200
    cj = calc.json()
    assert cj["result"]["solution"]["inventory"]["co2_fossil"] == pytest.approx(125.5)
    assert "Facility PPA Meter 2026" in (cj["stamp"]["grid_source"] or "")

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def _fake_urlopen(req, timeout=8.0):
        url = getattr(req, "full_url", str(req))
        if "carbonintensity.org.uk" in url:
            payload = {"data": [{"from": "2026-12-17T08:00Z", "to": "2026-12-17T08:30Z", "intensity": {"actual": 142, "forecast": 138, "index": "moderate"}}]}
            return _FakeResp(_json.dumps(payload).encode("utf-8"))
        csv_body = (
            "entity,code,year,co2_intensity__gco2_kwh,co2_intensity__gco2_kwh__original_year\n"
            "India,IND,2025,670.13,2025\n"
            "World,OWID_WRL,2025,458.29,2025\n"
        )
        return _FakeResp(csv_body.encode("utf-8"))

    grid_mod._LIVE_CACHE.clear()
    monkeypatch.setattr(grid_mod.urllib.request, "urlopen", _fake_urlopen)

    live_gb = client.get("/api/library/grid-live?target=GB_LIVE")
    assert live_gb.status_code == 200
    assert live_gb.json()["co2_per_mwh"] == pytest.approx(142.0)

    live_in = client.get("/api/library/grid-live?target=IND")
    assert live_in.status_code == 200
    assert live_in.json()["co2_per_mwh"] == pytest.approx(670.13)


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
    # Introduce an intentional mass imbalance so strict vs relaxed tolerance can be verified.
    for edge in diagram.edges:
        if edge.target_node == "ammonia" and edge.flow == "natural_gas":
            edge.amount *= 2.0
            break
    strict_report = validate_diagram(diagram)
    assert any(w.code == "mass_balance_mismatch" for w in strict_report.warnings)

    diagram.project.mass_balance_tolerance_pct = 50.0
    relaxed_report = validate_diagram(diagram)
    assert not any(w.code == "mass_balance_mismatch" for w in relaxed_report.warnings)
