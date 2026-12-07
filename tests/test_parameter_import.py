from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.index import app
from ecolens.data_io.parameters import (
    ParameterImportError,
    apply_parameter_rows,
    read_parameter_rows,
    read_parameter_rows_bytes,
)
from ecolens.models import ProjectDiagram
from tests.helpers import make_minimal_xlsx as _make_minimal_xlsx


def _diagram() -> ProjectDiagram:
    return ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Parameter Test",
                "functional_unit": {"node": "product", "amount": 1, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "process", "type": "process", "name": "Process"},
                {"id": "product", "type": "product", "name": "Product"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {
                    "from": "process",
                    "to": "product",
                    "flow": "finished_product",
                    "kind": "material",
                    "amount": 1,
                    "unit": "kg",
                }
            ],
            "parameters": [
                {"name": "gas", "value": 1.0, "unit": "m3", "min_value": 0.0, "max_value": 10.0},
                {"name": "power", "value": 2.0},
            ],
        }
    )


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_csv_updates_existing_and_appends_new_parameters(tmp_path: Path) -> None:
    csv_path = _write(
        tmp_path / "params.csv",
        "PARAMETER_NAME,VALUE,UNIT,MIN_VALUE,MAX_VALUE,DESCRIPTION,PARAMETER_UUID\n"
        "gas,3.5,m3,0,10,Meter reading,abc-123\n"
        "power,4.0,kWh,,,,\n"
        "new_param,7,,1,20,Added from workbook,\n",
    )

    rows = read_parameter_rows(csv_path)
    assert [row.name for row in rows] == ["gas", "power", "new_param"]
    assert rows[0].row_number == 2

    diagram, warnings = apply_parameter_rows(_diagram(), rows)
    params = {p.name: p for p in diagram.parameters}

    assert params["gas"].value == pytest.approx(3.5)
    assert params["gas"].unit == "m3"
    assert params["gas"].description == "Meter reading"
    assert params["power"].value == pytest.approx(4.0)
    assert params["new_param"].value == pytest.approx(7.0)
    assert params["new_param"].min_value == pytest.approx(1.0)
    assert params["new_param"].max_value == pytest.approx(20.0)
    assert warnings == []


def test_semicolon_csv_and_decimal_comma(tmp_path: Path) -> None:
    csv_path = _write(
        tmp_path / "params.csv",
        "name;value;min_value;max_value\n"
        "gas;2,5;0;3\n",
    )
    rows = read_parameter_rows(csv_path)
    assert rows[0].value == pytest.approx(2.5)


def test_out_of_range_value_warns_but_is_applied(tmp_path: Path) -> None:
    csv_path = _write(tmp_path / "params.csv", "name,value,min_value,max_value\ngas,99,0,10\n")
    rows = read_parameter_rows(csv_path)
    diagram, warnings = apply_parameter_rows(_diagram(), rows)
    assert {p.name: p for p in diagram.parameters}["gas"].value == pytest.approx(99.0)
    assert any("above max_value" in warning for warning in warnings)


def test_invalid_parameter_name_is_rejected(tmp_path: Path) -> None:
    csv_path = _write(tmp_path / "params.csv", "name,value\nbad name,1\n")
    with pytest.raises(ParameterImportError, match="invalid parameter name"):
        read_parameter_rows(csv_path)


def test_missing_value_is_rejected(tmp_path: Path) -> None:
    csv_path = _write(tmp_path / "params.csv", "name,value\ngas,\n")
    with pytest.raises(ParameterImportError, match="missing value"):
        read_parameter_rows(csv_path)


def test_missing_name_column_is_rejected(tmp_path: Path) -> None:
    csv_path = _write(tmp_path / "params.csv", "value,unit\n1,kg\n")
    with pytest.raises(ParameterImportError, match="No parameter name column"):
        read_parameter_rows(csv_path)


def test_xlsx_parameter_file(tmp_path: Path) -> None:
    xlsx_path = tmp_path / "params.xlsx"
    xlsx_path.write_bytes(
        _make_minimal_xlsx(
            [
                ["PARAMETER_NAME", "VALUE", "UNIT", "MIN_VALUE", "MAX_VALUE"],
                ["gas", "5.5", "m3", "0", "10"],
                ["new_param", "2", "", "0", "5"],
            ]
        )
    )
    rows = read_parameter_rows(xlsx_path)
    assert [row.name for row in rows] == ["gas", "new_param"]
    diagram, warnings = apply_parameter_rows(_diagram(), rows)
    params = {p.name: p for p in diagram.parameters}
    assert params["gas"].value == pytest.approx(5.5)
    assert params["new_param"].value == pytest.approx(2.0)
    assert warnings == []


def test_bytes_reader_matches_path_reader(tmp_path: Path) -> None:
    text = "name,value\ngas,3.5\nnew_param,7\n"
    path = _write(tmp_path / "params.csv", text)
    from_path = read_parameter_rows(path)
    from_bytes = read_parameter_rows_bytes("params.csv", text.encode("utf-8"))
    assert [(r.name, r.value) for r in from_path] == [
        (r.name, r.value) for r in from_bytes
    ]


def test_parameter_import_api_returns_updated_diagram() -> None:
    client = TestClient(app)
    res = client.post(
        "/api/import/parameters",
        json={
            "filename": "params.csv",
            "text": "name,value,unit\ngas,4.0,m3\nnew_param,9\n",
            "diagram": _diagram().model_dump(by_alias=True, exclude_none=True),
        },
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["parameters_read"] == 2
    assert payload["parameters_updated"] == 1
    assert payload["parameters_added"] == 1

    params = {p["name"]: p for p in payload["diagram"]["parameters"]}
    assert params["gas"]["value"] == pytest.approx(4.0)
    assert params["new_param"]["value"] == pytest.approx(9.0)

    bad = client.post(
        "/api/import/parameters",
        json={
            "filename": "params.csv",
            "text": "name,value\nbad name,1\n",
            "diagram": _diagram().model_dump(by_alias=True, exclude_none=True),
        },
    )
    assert bad.status_code == 422

