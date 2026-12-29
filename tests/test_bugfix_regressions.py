from __future__ import annotations

import base64
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from api.index import app
from ecolens.data_io import get_method, parse_tabular_activity_bytes
from ecolens.data_io.parameters import ParameterImportError, read_parameter_rows_bytes
from ecolens.databases import DatabaseStore, ProcessToDiagramRequest, process_to_diagram
from ecolens.engine import (
    MatrixBuildError,
    ParameterFormulaError,
    build_matrices,
    run_lca,
    run_montecarlo,
    safe_eval_formula,
    solve_lca,
)
from ecolens.models import ProjectDiagram
from ecolens.provenance import compute_data_version
from tests.helpers import make_minimal_xlsx


def test_scoped_diagram_preserves_parameters_and_sensitivity() -> None:
    client = TestClient(app)
    diag = {
        "project": {
            "name": "Scoped Params",
            "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"},
            "method": "gwp100_ar6",
            "scope": "cradle_to_gate",
        },
        "parameters": [{"name": "steam_factor", "value": 2.0, "min_value": 1.0, "max_value": 4.0}],
        "nodes": [
            {"id": "plant", "type": "process", "name": "Plant", "stage": "gate"},
            {"id": "prod", "type": "product", "name": "Product", "stage": "gate"},
            {"id": "env", "type": "environment", "name": "Environment"},
        ],
        "edges": [
            {"from": "plant", "to": "prod", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "kg"},
            {
                "from": "plant",
                "to": "env",
                "flow": "co2_fossil",
                "kind": "emission",
                "amount": 1.0,
                "formula": "10 * steam_factor",
                "unit": "kg",
            },
        ],
    }

    calc = client.post("/api/calculate", json=diag)
    assert calc.status_code == 200
    assert calc.json()["result"]["solution"]["total_impact"] == pytest.approx(20.0)

    sens = client.post("/api/sensitivity", json={"diagram": diag, "steps": 3})
    assert sens.status_code == 200
    params = sens.json()["parameters"]
    assert len(params) == 1
    assert params[0]["swing_abs"] == pytest.approx(30.0)


def test_montecarlo_samples_formulas_and_subdiagrams() -> None:
    diag = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "MC Formula & Sub",
                "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "parameters": [{"name": "k", "value": 10.0}],
            "nodes": [
                {
                    "id": "plant",
                    "type": "process",
                    "name": "Plant",
                    "sub_diagram": {
                        "nodes": [
                            {"id": "sub_op", "type": "process", "name": "SubOp"},
                            {"id": "sub_env", "type": "environment", "name": "Env"},
                        ],
                        "edges": [
                            {
                                "from": "sub_op",
                                "to": "sub_env",
                                "flow": "co2_fossil",
                                "kind": "emission",
                                "amount": 5.0,
                                "unit": "kg",
                                "uncertainty": {"distribution": "normal", "sd_pct": 20.0},
                            }
                        ],
                    },
                },
                {"id": "prod", "type": "product", "name": "Product"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "plant", "to": "prod", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "kg"},
                {
                    "from": "plant",
                    "to": "env",
                    "flow": "co2_fossil",
                    "kind": "emission",
                    "amount": 1.0,
                    "formula": "k * 2",
                    "unit": "kg",
                    "uncertainty": {"distribution": "lognormal", "sd_pct": 15.0},
                },
            ],
        }
    )
    mc = run_montecarlo(diag, get_method("gwp100_ar6"), iterations=40, default_sd_pct=10.0, seed=123)
    assert mc.successful_runs == 40
    # 2 explicit uncertain edges (formula + sub-diagram) + 1 default-sampled edge (plant -> prod)
    assert mc.uncertain_edges == 3
    assert mc.std > 0.5

    mc_explicit_only = run_montecarlo(
        diag, get_method("gwp100_ar6"), iterations=40, default_sd_pct=0.0, seed=123
    )
    assert mc_explicit_only.successful_runs == 40
    assert mc_explicit_only.uncertain_edges == 2
    assert mc_explicit_only.std > 0.5


def test_number_parsing_thousands_vs_decimal_and_xlsx_formula_clear() -> None:
    csv_bytes = b"name,value\nthousands_val,\"1,000\"\n"
    rows_th = read_parameter_rows_bytes("params.csv", csv_bytes)
    assert rows_th[0].value == pytest.approx(1000.0)

    semi_bytes = b"name;value\ndec_val;1,25\n"
    rows_dec = read_parameter_rows_bytes("params.csv", semi_bytes)
    assert rows_dec[0].value == pytest.approx(1.25)

    with pytest.raises(ParameterImportError):
        read_parameter_rows_bytes("bad.csv", b"name,value\nbad,NaN\n")

    existing = ProjectDiagram.model_validate(
        {
            "project": {"name": "Imp", "functional_unit": {"node": "p", "amount": 1, "unit": "kg"}, "method": "gwp100_ar6"},
            "parameters": [{"name": "x", "value": 99.0}],
            "nodes": [
                {"id": "step", "type": "process", "name": "Step"},
                {"id": "p", "type": "product", "name": "Product"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "step", "to": "p", "flow": "urea", "kind": "material", "amount": 1, "unit": "kg"},
                {"from": "step", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 99, "formula": "x", "unit": "kg"},
            ],
        }
    )
    xlsx = make_minimal_xlsx(
        [
            ["Source Node", "to", "flow", "amount", "unit"],
            ["Step", "Environment", "co2_fossil", "42", "kg"],
        ]
    )
    imported = parse_tabular_activity_bytes("update.xlsx", xlsx, existing_diagram=existing)
    co2 = next(e for e in imported.diagram.edges if e.flow == "co2_fossil")
    assert co2.amount == pytest.approx(42.0)
    assert co2.formula is None


def test_unknown_unit_raises_matrix_build_error_and_source_ref_no_double_scale() -> None:
    bad_unit_diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Bad Unit", "functional_unit": {"node": "p", "amount": 1, "unit": "kg"}, "method": "gwp100_ar6"},
            "nodes": [
                {"id": "s", "type": "process", "name": "Step"},
                {"id": "p", "type": "product", "name": "Product"},
                {"id": "e", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "s", "to": "p", "flow": "urea", "kind": "material", "amount": 1, "unit": "kg"},
                {"from": "s", "to": "e", "flow": "co2_fossil", "kind": "emission", "amount": 1, "unit": "blargons"},
            ],
        }
    )
    with pytest.raises(MatrixBuildError):
        build_matrices(bad_unit_diag, get_method("gwp100_ar6"))

    client = TestClient(app)
    resp = client.post("/api/explain", json=bad_unit_diag.model_dump(by_alias=True))
    assert resp.status_code == 422

    # Source node with reference_amount should NOT double-scale auto background emissions
    src_ref = ProjectDiagram.model_validate(
        {
            "project": {"name": "SrcRef", "functional_unit": {"node": "p", "amount": 2, "unit": "kg"}, "method": "gwp100_ar6"},
            "nodes": [
                {"id": "grid", "type": "source", "name": "Grid", "reference_amount": 1.0, "reference_unit": "kWh"},
                {"id": "s", "type": "process", "name": "Step"},
                {"id": "p", "type": "product", "name": "Product"},
            ],
            "edges": [
                {"from": "grid", "to": "s", "flow": "electricity_grid", "kind": "energy", "amount": 2.0, "unit": "kWh"},
                {"from": "s", "to": "p", "flow": "urea", "kind": "material", "amount": 2.0, "unit": "kg"},
            ],
        }
    )
    src_noref = src_ref.model_copy(deep=True)
    src_noref.nodes[0].reference_amount = None
    src_noref.nodes[0].reference_unit = None

    r_ref = run_lca(src_ref, get_method("gwp100_ar6"))
    r_noref = run_lca(src_noref, get_method("gwp100_ar6"))
    assert r_ref.solution.total_impact == pytest.approx(r_noref.solution.total_impact, rel=1e-6)


def test_formula_safety_and_zolca_pack_fallback_and_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ParameterFormulaError):
        safe_eval_formula("(-2) ** 0.5", {})
    with pytest.raises(ParameterFormulaError):
        safe_eval_formula("min()", {})

    monkeypatch.setenv("ECOLENS_DATA_DIR", str(tmp_path))
    assert compute_data_version() == "starter-unavailable"
    monkeypatch.delenv("ECOLENS_DATA_DIR", raising=False)
    monkeypatch.delenv("ECOLENS_PACK_PATH", raising=False)
    monkeypatch.delenv("ECOLENS_PACK_NAME", raising=False)

    # Zolca-only databases dir should fall back gracefully to existing pack sqlite
    db_dir = tmp_path / "databases"
    packs_dir = tmp_path / "packs"
    db_dir.mkdir()
    packs_dir.mkdir()
    (db_dir / "agribalyse.zolca").write_bytes(b"PK\x03\x04")
    import sqlite3
    from ecolens.databases.store import _SCHEMA_SQL

    pack_path = packs_dir / "ecolens_pack.sqlite"
    with sqlite3.connect(pack_path) as conn:
        conn.executescript(_SCHEMA_SQL)
        conn.execute(
            "INSERT INTO databases VALUES ('pack_db','Pack','olca_jsonld','p.zip','sig',1,0,0,'pack')"
        )
        conn.execute(
            "INSERT INTO processes VALUES ('pack_db','p1','Root Proc','root proc','GLO','Cat','','kg',1.0,'','','','')"
        )
        conn.execute(
            "INSERT INTO exchanges (db_id,process_id,flow_name,flow_name_lower,category,sub_category,unit,amount,is_input,is_elementary,location) "
            "VALUES ('pack_db','p1','Input A','input a','Technosphere','','kg',1.0,1,0,'')"
        )
        conn.execute(
            "INSERT INTO exchanges (db_id,process_id,flow_name,flow_name_lower,category,sub_category,unit,amount,is_input,is_elementary,location) "
            "VALUES ('pack_db','p1','Carbon dioxide, fossil','carbon dioxide, fossil','Elementary flows/Emission to air','','kg',7.5,0,1,'')"
        )

    store = DatabaseStore(data_dir=tmp_path)
    diag = process_to_diagram(
        store,
        ProcessToDiagramRequest(db_id="pack_db", process_id="p1", amount=1.0),
    )
    # Direct emission after an input exchange MUST NOT be dropped by the old loop indentation bug!
    assert any(e.flow == "co2_fossil" and e.amount == pytest.approx(7.5) for e in diag.edges)


def test_blueprints_show_all_three_scopes_and_switch_boundaries() -> None:
    client = TestClient(app)
    blueprints = client.get("/api/blueprints").json()
    assert len(blueprints) >= 5

    for bp in blueprints:
        calc = client.post("/api/calculate", json=bp["diagram"])
        assert calc.status_code == 200
        cs = calc.json()["result"]["climate_scopes"]
        assert cs is not None
        assert cs["scope_1_impact"] > 0.0, f"{bp['id']} missing Scope 1"
        assert cs["scope_2_impact"] > 0.0, f"{bp['id']} missing Scope 2"
        assert cs["scope_3_impact"] > 0.0, f"{bp['id']} missing Scope 3"

    for bp_id in ("cradle_to_grave", "circular_recycling"):
        diag = client.get(f"/api/blueprints/{bp_id}").json()["diagram"]
        for scope_id in ("cradle_to_gate", "gate_to_gate", "gate_to_grave", "cradle_to_grave", "grave"):
            d_copy = {**diag, "project": {**diag["project"], "scope": scope_id}}
            res = client.post("/api/calculate", json=d_copy)
            assert res.status_code == 200, f"{bp_id} x {scope_id} failed: {res.json()}"


def test_fuel_energy_scope3_preservation_and_source_subdiagram_inheritance() -> None:
    gwp = get_method("gwp100_ar6")

    # 1. Fuel inputs marked kind="energy" (m3 or MJ) must stay Scope 3 Cat. 3, not Scope 2
    for amt, unit in ((1.0, "m3"), (36.0, "MJ")):
        fuel_diag = ProjectDiagram.model_validate(
            {
                "project": {"name": "Fuel S3", "functional_unit": {"node": "prod", "amount": 1, "unit": "kg"}, "method": "gwp100_ar6"},
                "nodes": [
                    {"id": "ng", "type": "source", "name": "Natural gas supply", "stage": "cradle"},
                    {"id": "oil", "type": "source", "name": "Light fuel oil", "stage": "cradle"},
                    {"id": "plant", "type": "process", "name": "Boiler", "stage": "gate"},
                    {"id": "prod", "type": "product", "name": "Steam", "stage": "gate"},
                    {"id": "env", "type": "environment", "name": "Environment"},
                ],
                "edges": [
                    {"from": "ng", "to": "plant", "flow": "natural_gas", "kind": "energy", "amount": amt, "unit": unit},
                    {"from": "oil", "to": "plant", "flow": "light_fuel_oil", "kind": "energy", "amount": 1.0, "unit": "MJ"},
                    {"from": "oil", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 0.08, "unit": "kg"},
                    {"from": "plant", "to": "prod", "flow": "heat", "kind": "material", "amount": 1.0, "unit": "kg"},
                    {"from": "plant", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 2.0, "unit": "kg"},
                ],
            }
        )
        res = run_lca(fuel_diag, gwp)
        assert res.scope_breakdown is not None
        assert res.scope_breakdown.scope_2_impact == pytest.approx(0.0)
        assert res.scope_breakdown.scope_3_impact > 0.2
        assert res.scope_breakdown.scope_1_impact == pytest.approx(2.0)

    # 2. Provider sub_diagram linked to an upstream source must stay Scope 3 (not leak into Scope 1/2)
    sub_diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Supplier Subdiagram", "functional_unit": {"node": "prod", "amount": 1, "unit": "kg"}, "method": "gwp100_ar6"},
            "nodes": [
                {
                    "id": "mat_supply",
                    "type": "source",
                    "name": "Upstream chemical supplier",
                    "stage": "cradle",
                    "sub_diagram": {
                        "nodes": [
                            {"id": "grid", "type": "source", "name": "Supplier grid", "stage": "cradle"},
                            {"id": "db_proc", "type": "process", "name": "Supplier reactor", "stage": "gate", "reference_amount": 1.0, "reference_unit": "kg"},
                            {"id": "db_env", "type": "environment", "name": "Env"},
                        ],
                        "edges": [
                            {"from": "grid", "to": "db_proc", "flow": "electricity_grid", "kind": "energy", "amount": 2.0, "unit": "kWh"},
                            {"from": "db_proc", "to": "db_env", "flow": "co2_fossil", "kind": "emission", "amount": 3.0, "unit": "kg"},
                        ],
                        "entry_node": "db_proc",
                        "exit_node": "db_proc",
                    },
                },
                {"id": "plant", "type": "process", "name": "My Plant", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Product", "stage": "gate"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "mat_supply", "to": "plant", "flow": "raw_material", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "plant", "to": "prod", "flow": "finished_product", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "plant", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 1.0, "unit": "kg"},
            ],
        }
    )
    sub_res = run_lca(sub_diag, gwp)
    assert sub_res.scope_breakdown is not None
    assert sub_res.scope_breakdown.scope_1_impact == pytest.approx(1.0)
    assert sub_res.scope_breakdown.scope_2_impact == pytest.approx(0.0)
    assert sub_res.scope_breakdown.scope_3_impact > 3.5


def test_tiny_infrastructure_diagonal_and_micro_impact_shares_and_activity_import() -> None:
    gwp = get_method("gwp100_ar6")

    # Small infrastructure capital flow (4e-10 item) & sub-1e-8 total impact must solve and keep shares
    infra_diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Infra Flow", "functional_unit": {"node": "prod", "amount": 1, "unit": "kg"}, "method": "gwp100_ar6"},
            "nodes": [
                {"id": "infra", "type": "source", "name": "Chemical plant", "stage": "cradle"},
                {"id": "step", "type": "process", "name": "Synthesis", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Product", "stage": "gate"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "infra", "to": "step", "flow": "chemical_plant_organics", "kind": "material", "amount": 4e-10, "unit": "item"},
                {"from": "infra", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 5e-9, "unit": "kg"},
                {"from": "step", "to": "prod", "flow": "finished_product", "kind": "material", "amount": 1.0, "unit": "kg"},
            ],
        }
    )
    infra_res = run_lca(infra_diag, gwp)
    assert infra_res.solution.total_impact == pytest.approx(5e-9)
    assert infra_res.scope_breakdown is not None
    assert infra_res.scope_breakdown.scope_3_share_pct == pytest.approx(100.0)

    # Tabular step_name + direction import must build a valid multi-scope diagram
    csv_text = (
        "stage,step_name,flow,kind,direction,amount,unit,source,data_type\n"
        "cradle,Steel Supply,raw_material,material,input,2.0,kg,Generic,generic\n"
        "cradle,Grid Power,electricity_grid,energy,input,5.0,kWh,Grid,generic\n"
        "gate,Main Line,co2_fossil,emission,output,3.0,kg,CEMS,measured\n"
        "gate,Main Line,finished_product,material,output,1.0,kg,Plant,measured\n"
    )
    imp = parse_tabular_activity_bytes("plant.csv", csv_text.encode("utf-8"))
    imp_res = run_lca(imp.diagram, gwp)
    assert imp_res.climate_scopes is not None
    assert imp_res.climate_scopes.scope_1_impact == pytest.approx(3.0)
    assert imp_res.climate_scopes.scope_2_impact > 0.0
    assert imp_res.climate_scopes.scope_3_impact > 0.0

    with pytest.raises(ValueError):
        parse_tabular_activity_bytes("empty_map.csv", b"col_a,col_b\nfoo,bar\n")


def test_zero_scored_factor_warnings_and_unit_mismatch_fail_loudly(tmp_path: Path) -> None:
    from ecolens.data_io import load_methods
    from ecolens.databases import ProductSystemRequest, solve_database_process
    from ecolens.models import ImpactMethod

    # 1. Explicit 0.0 characterization factor + missing CF must trigger warnings
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Zero CF Warn", "functional_unit": {"node": "p", "amount": 1.0, "unit": "kg"}, "method": "m_zero"},
            "nodes": [
                {"id": "s", "type": "process", "name": "Plant"},
                {"id": "p", "type": "product", "name": "Prod"},
                {"id": "e", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "s", "to": "p", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "s", "to": "e", "flow": "co2_fossil", "kind": "emission", "amount": 2.0, "unit": "kg"},
                {"from": "s", "to": "e", "flow": "pm", "kind": "emission", "amount": 0.5, "unit": "kg"},
            ],
        }
    )
    m_zero = ImpactMethod(
        id="m_zero",
        name="Zero-CF Test Method",
        category="custom",
        unit="pt",
        factors={"co2_fossil": 0.0},
        factor_units={"co2_fossil": "kg"},
    )
    res_zero = run_lca(diag, m_zero)
    assert res_zero.solution.total_impact == pytest.approx(0.0)
    assert len(res_zero.warnings) == 2
    assert any("0.0 characterization factor" in w and "co2_fossil" in w for w in res_zero.warnings)
    assert any("no characterization factor" in w and "pm" in w for w in res_zero.warnings)

    # API /api/calculate surfaces zero-factor warnings for real methods too
    client = TestClient(app)
    calc_resp = client.post(
        "/api/calculate",
        json={**diag.model_dump(by_alias=True), "project": {**diag.project.model_dump(), "method": "ef31_acidification"}},
    )
    assert calc_resp.status_code == 200
    cjson = calc_resp.json()
    assert cjson["result"]["warnings"]
    assert any(i["code"] == "zero_scored_factors" for i in cjson["validation"]["issues"])

    # 2. Direct build_matrices must fail loudly on unit mismatch (no silent C=0 fallback)
    bad_cf_diag = diag.model_copy(deep=True)
    bad_cf_diag.edges[1].unit = "MJ"
    with pytest.raises(MatrixBuildError):
        build_matrices(bad_cf_diag, get_method("gwp100_ar6"))

    # 3. Database solver must fail loudly on incompatible technosphere units (no raw-amount fallback)
    import sqlite3
    import json as _json
    from ecolens.databases.store import _SCHEMA_SQL

    (tmp_path / "packs").mkdir(parents=True)
    (tmp_path / "starter").mkdir(parents=True)
    pack_path = tmp_path / "packs" / "ecolens_pack.sqlite"
    with sqlite3.connect(pack_path) as conn:
        conn.executescript(_SCHEMA_SQL)
        conn.execute("INSERT INTO databases VALUES ('db','DB','olca_jsonld','d.zip','sig',2,1,1,'pack')")
        conn.execute("INSERT INTO processes VALUES ('db','prov','Elec','elec','GLO','Energy','','kWh',1.0,'','','','')")
        conn.execute("INSERT INTO processes VALUES ('db','cons','Widget','widget','GLO','Mfg','','kg',1.0,'','','','')")
        # Consumer demands 'Elec' in kg instead of kWh -> dimension mismatch!
        conn.execute(
            "INSERT INTO exchanges (db_id,process_id,flow_name,flow_name_lower,category,sub_category,unit,amount,is_input,is_elementary,location) "
            "VALUES ('db','cons','Elec','elec','Energy','','kg',2.5,1,0,'GLO')"
        )
        conn.execute(
            "INSERT INTO exchanges (db_id,process_id,flow_name,flow_name_lower,category,sub_category,unit,amount,is_input,is_elementary,location) "
            "VALUES ('db','prov','Carbon dioxide, fossil','carbon dioxide, fossil','air','','kg',0.8,0,1,'')"
        )
        conn.execute("INSERT INTO lcia_methods VALUES ('m1','db','EF Test')")
        conn.execute("INSERT INTO lcia_categories VALUES ('m1::c1','m1','Climate change','kg CO2-Eq',1)")
        conn.execute("INSERT INTO lcia_factors VALUES ('m1::c1','carbon dioxide, fossil','emission to air/unspecified','kg',1.0)")

    store = DatabaseStore(data_dir=tmp_path)
    with pytest.raises(ValueError, match="Unit mismatch"):
        solve_database_process(store, ProductSystemRequest(db_id="db", process_id="cons", lcia_method_id="m1"))
    with pytest.raises(ValueError, match="Unit mismatch"):
        process_to_diagram(store, ProcessToDiagramRequest(db_id="db", process_id="cons", upstream_depth=1))

    # 4. Verify EF 3.1 & ReCiPe 2016 starter methods loaded cleanly
    all_methods = load_methods()
    assert {"ef31_climate_change", "ef31_acidification", "ef31_eutrophication_marine", "recipe2016_climate_change", "recipe2016_acidification"} <= set(all_methods.keys())


def test_negative_scaling_substitution_and_recycling_credits() -> None:
    gwp = get_method("gwp100_ar6")
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Recycling Substitution Credit", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": "gwp100_ar6"},
            "nodes": [
                {"id": "virgin", "type": "source", "name": "Virgin Metal Supply", "stage": "cradle"},
                {"id": "recycler", "type": "process", "name": "Secondary Metal Recovery", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Recycled Ingot", "stage": "gate"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "virgin", "to": "recycler", "flow": "raw_material", "kind": "material", "amount": 0.85, "unit": "kg", "avoided": True},
                {"from": "virgin", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 10.0, "unit": "kg"},
                {"from": "recycler", "to": "prod", "flow": "recycled_material", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "recycler", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 1.5, "unit": "kg"},
            ],
        }
    )
    res = run_lca(diag, gwp)
    # Scaling factor of avoided virgin supply must be -1.0 -> -10.0 kg credit + 1.5 kg burden = -8.5 kg CO2e
    assert res.solution.scaling_vector["virgin"] == pytest.approx(-1.0)
    assert "Virgin Metal Supply" in res.solution.credited_steps
    assert res.solution.total_impact == pytest.approx(-8.5)
    assert any(b.node_id == "virgin" and b.impact == pytest.approx(-10.0) for b in res.contributions.by_box)
