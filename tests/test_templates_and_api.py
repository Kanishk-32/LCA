from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.index import app
from ecolens.data_io import get_scope, get_template, load_methods
from ecolens.engine import run_lca
from ecolens.graph import apply_boundary_scope


def test_granular_urea_matches_paper_cradle_and_gate_totals() -> None:
    tmpl = get_template("granular_urea_boundaries").diagram
    methods = load_methods()
    gwp = methods["gwp100_ar6"]

    # Verify template has no manually hardcoded emission edges on cradle sources;
    # upstream impacts are calculated dynamically from background_lci.csv.
    cradle_source_ids = {n.id for n in tmpl.nodes if n.type == "source"}
    assert not [e for e in tmpl.edges if e.source_node in cradle_source_ids and e.kind == "emission"]

    cradle_to_gate = apply_boundary_scope(tmpl, set(get_scope("cradle_to_gate").included_stages))
    res_c2g = run_lca(cradle_to_gate, gwp, list(methods.values()))
    # Masjedi et al. (2024) Table 4: ~1.37E+09 kg CO2 eq for 1.8E+6 ton granular urea
    assert res_c2g.solution.total_impact == pytest.approx(1.37e9, rel=0.02)
    assert res_c2g.impact_per_unit == pytest.approx(761.11, rel=0.02)
    assert res_c2g.site_specific_share_pct == pytest.approx(38.5, abs=1.0)

    gate_to_gate = apply_boundary_scope(tmpl, set(get_scope("gate_to_gate").included_stages))
    res_g2g = run_lca(gate_to_gate, gwp, list(methods.values()))
    # Table 1 direct foreground emissions: ~5.27E+08 kg CO2 eq
    assert res_g2g.solution.total_impact == pytest.approx(5.27276e8, rel=0.01)


def test_api_endpoints_end_to_end() -> None:
    client = TestClient(app)

    assert client.get("/api/health").status_code == 200
    methods = client.get("/api/library/methods").json()
    method_ids = {m["id"] for m in methods}
    assert {"gwp100_ar6", "acidification_cml", "eutrophication_cml", "pocp_cml", "pm_formation_recipe", "odp_recipe"} <= method_ids

    templates = client.get("/api/templates").json()
    assert len(templates) >= 5
    template_ids = {t["id"] for t in templates}
    assert {
        "ammonia_urea",
        "bakery",
        "granular_urea_boundaries",
        "packaging",
        "solar_pv_india_2024",
        "urea_cradle_to_grave",
    } <= template_ids

    statuses = {t["id"]: t["data_status"] for t in templates}
    for derived_id in (
        "ammonia_urea",
        "bakery",
        "granular_urea_boundaries",
        "packaging",
        "solar_pv_india_2024",
        "urea_cradle_to_grave",
    ):
        assert statuses[derived_id] == "derived", statuses[derived_id]

    for tmpl in templates:
        diagram = tmpl["diagram"]
        chk = client.post("/api/check", json=diagram)
        assert chk.status_code == 200
        assert chk.json()["valid"] is True

        calc = client.post("/api/calculate", json=diagram)
        assert calc.status_code == 200
        payload = calc.json()
        assert payload["result"]["solution"]["residual_error"] < 1e-5
        assert payload["result"]["scope_breakdown"] is not None
        assert payload["result"]["climate_scopes"] is not None
        assert len(payload["result"]["category_impacts"]) >= 6

    base = get_template("ammonia_urea").diagram.model_dump(by_alias=True)
    alt = get_template("ammonia_urea").diagram.model_dump(by_alias=True)
    ammonia_co2 = next(
        e for e in alt["edges"] if e["from"] == "ammonia" and e["flow"] == "co2_fossil"
    )
    ammonia_co2["amount"] = 304.5  # 50% CCS on 609.0 kg ammonia CO2
    cmp_resp = client.post("/api/compare", json={"baseline": base, "alternative": alt})
    assert cmp_resp.status_code == 200
    assert cmp_resp.json()["delta_impact"] == pytest.approx(-304.5)


def test_universal_blueprints_and_generic_library() -> None:
    client = TestClient(app)

    processes = client.get("/api/library/processes").json()
    process_ids = {p["id"] for p in processes}
    assert {
        "raw_material_supply",
        "electricity_grid",
        "road_transport",
        "manufacturing_step",
        "service_operation",
        "use_phase",
        "recycling_loop",
        "grave_disposal",
        "final_product",
    } <= process_ids
    assert not {"baking_oven", "ammonia_plant", "urea_plant"} & process_ids

    blueprints = client.get("/api/blueprints").json()
    lib_blueprints = client.get("/api/library/blueprints").json()
    assert len(blueprints) >= 5
    assert [b["id"] for b in blueprints] == [b["id"] for b in lib_blueprints]

    expected_ids = {
        "cradle_to_gate",
        "cradle_to_grave",
        "gate_to_gate",
        "circular_recycling",
        "service_operations",
    }
    assert expected_ids <= {b["id"] for b in blueprints}

    for bp in blueprints:
        assert bp["data_status"] == "structural", bp["id"]

    for bp in blueprints:
        detail = client.get(f"/api/blueprints/{bp['id']}")
        assert detail.status_code == 200
        diagram = detail.json()["diagram"]

        chk = client.post("/api/check", json=diagram)
        assert chk.status_code == 200
        chk_payload = chk.json()
        assert chk_payload["valid"] is True
        assert not [i for i in chk_payload["issues"] if i["severity"] in ("error", "warning")]

        calc = client.post("/api/calculate", json=diagram)
        assert calc.status_code == 200
        assert calc.json()["result"]["solution"]["residual_error"] < 1e-5
