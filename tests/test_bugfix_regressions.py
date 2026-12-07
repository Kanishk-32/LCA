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
    mc = run_montecarlo(diag, get_method("gwp100_ar6"), iterations=40, seed=123)
    assert mc.successful_runs == 40
    assert mc.uncertain_edges == 2
    assert mc.std > 0.5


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
