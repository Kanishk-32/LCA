from __future__ import annotations

import base64
import io
import zipfile

from fastapi.testclient import TestClient
import pytest

from api.index import app
from ecolens.data_io import get_method, parse_tabular_activity_bytes
from ecolens.engine import ParameterFormulaError, run_lca, run_montecarlo, run_sensitivity, safe_eval_formula
from ecolens.models import EdgeUncertainty, ProjectDiagram


def _sample_multi_output_diagram(alloc_method: str = "mass", explicit_a: float | None = None) -> ProjectDiagram:
    edge_a: dict = {
        "from": "plant",
        "to": "prod_a",
        "flow": "urea",
        "kind": "material",
        "amount": 100.0,
        "unit": "kg",
        "economic_value": 2.0,
    }
    if explicit_a is not None:
        edge_a["allocation_factor"] = explicit_a

    return ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Multi-output plant",
                "functional_unit": {"node": "prod_a", "amount": 100.0, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "plant", "type": "process", "name": "Chemical Plant", "allocation_method": alloc_method},
                {"id": "prod_a", "type": "product", "name": "Product A"},
                {"id": "prod_b", "type": "product", "name": "Co-Product B"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                edge_a,
                {
                    "from": "plant",
                    "to": "prod_b",
                    "flow": "steam_export",
                    "kind": "material",
                    "amount": 50.0,
                    "unit": "kg",
                    "economic_value": 1.0,
                },
                {
                    "from": "plant",
                    "to": "env",
                    "flow": "co2_fossil",
                    "kind": "emission",
                    "amount": 300.0,
                    "unit": "kg",
                },
            ],
        }
    )


def _make_minimal_xlsx(rows: list[list[str]]) -> bytes:
    shared: list[str] = []
    shared_idx: dict[str, int] = {}

    def intern(val: str) -> int:
        if val not in shared_idx:
            shared_idx[val] = len(shared)
            shared.append(val)
        return shared_idx[val]

    row_xml_parts: list[str] = []
    for r_i, row in enumerate(rows, start=1):
        cells = []
        for c_i, val in enumerate(row):
            col = chr(ord("A") + c_i)
            try:
                float(val)
                is_num = True
            except ValueError:
                is_num = False
            if is_num:
                cells.append(f'<c r="{col}{r_i}"><v>{val}</v></c>')
            else:
                si = intern(val)
                cells.append(f'<c r="{col}{r_i}" t="s"><v>{si}</v></c>')
        row_xml_parts.append(f'<row r="{r_i}">{"".join(cells)}</row>')

    ss_xml = "<sst xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\">" + "".join(
        f"<si><t>{s}</t></si>" for s in shared
    ) + "</sst>"
    sheet_xml = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        + "".join(row_xml_parts)
        + "</sheetData></worksheet>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/sharedStrings.xml", ss_xml)
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


def test_parameters_formulas_and_sensitivity_api() -> None:
    assert safe_eval_formula("2.5 * gas_intensity + min(10, offset)", {"gas_intensity": 4.0, "offset": 3.0}) == pytest.approx(13.0)
    with pytest.raises(ParameterFormulaError):
        safe_eval_formula("__import__('os').system('ls')", {"gas_intensity": 1.0})
    with pytest.raises(ParameterFormulaError):
        safe_eval_formula("unknown_var * 2", {"gas_intensity": 1.0})

    diag = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Parametric Plant",
                "functional_unit": {"node": "prod", "amount": 1.0, "unit": "t"},
                "method": "gwp100_ar6",
            },
            "parameters": [
                {"name": "co2_intensity", "value": 100.0, "unit": "kg/t", "min_value": 50.0, "max_value": 150.0},
            ],
            "nodes": [
                {"id": "step", "type": "process", "name": "Step 1"},
                {"id": "prod", "type": "product", "name": "Product"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "step", "to": "prod", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "t"},
                {
                    "from": "step",
                    "to": "env",
                    "flow": "co2_fossil",
                    "kind": "emission",
                    "amount": 10.0,
                    "unit": "kg",
                    "formula": "2.0 * co2_intensity",
                },
            ],
        }
    )

    res = run_lca(diag, get_method("gwp100_ar6"))
    assert res.solution.total_impact == pytest.approx(200.0)

    client = TestClient(app)
    sens = client.post("/api/sensitivity", json={"diagram": diag.model_dump(by_alias=True), "steps": 5})
    assert sens.status_code == 200
    sdata = sens.json()
    assert sdata["baseline_impact"] == pytest.approx(200.0)
    p0 = sdata["parameters"][0]
    assert p0["impact_at_min"] == pytest.approx(100.0)
    assert p0["impact_at_max"] == pytest.approx(300.0)
    assert p0["swing_abs"] == pytest.approx(200.0)


def test_multi_output_allocation_mass_economic_and_explicit() -> None:
    gwp = get_method("gwp100_ar6")

    mass_res = run_lca(_sample_multi_output_diagram("mass"), gwp)
    assert mass_res.solution.total_impact == pytest.approx(200.0)

    econ_a = run_lca(_sample_multi_output_diagram("economic"), gwp)
    assert econ_a.solution.total_impact == pytest.approx(240.0)

    diag_b = _sample_multi_output_diagram("economic")
    diag_b.project.functional_unit.node = "prod_b"
    diag_b.project.functional_unit.amount = 50.0
    econ_b = run_lca(diag_b, gwp)
    assert econ_b.solution.total_impact == pytest.approx(60.0)
    assert econ_a.solution.total_impact + econ_b.solution.total_impact == pytest.approx(300.0)

    explicit_diag = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Allocated single output",
                "functional_unit": {"node": "prod", "amount": 100.0, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "plant", "type": "process", "name": "Plant"},
                {"id": "prod", "type": "product", "name": "Main Product"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "plant", "to": "prod", "flow": "urea", "kind": "material", "amount": 100.0, "unit": "kg", "allocation_factor": 0.75},
                {"from": "plant", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 400.0, "unit": "kg"},
            ],
        }
    )
    assert run_lca(explicit_diag, gwp).solution.total_impact == pytest.approx(300.0)


def test_montecarlo_uncertainty_and_api() -> None:
    diag = _sample_multi_output_diagram("none")
    diag.edges[2].uncertainty = EdgeUncertainty(distribution="triangular", sd_pct=15.0)
    mc = run_montecarlo(diag, get_method("gwp100_ar6"), iterations=120, default_sd_pct=10.0, seed=42)
    assert mc.successful_runs == 120
    assert mc.p5 < mc.p50 < mc.p95
    assert sum(b.count for b in mc.histogram) == 120

    client = TestClient(app)
    res = client.post(
        "/api/montecarlo",
        json={"diagram": diag.model_dump(by_alias=True), "iterations": 60, "default_sd_pct": 10.0, "seed": 7},
    )
    assert res.status_code == 200
    assert res.json()["successful_runs"] == 60


def test_csv_and_xlsx_activity_import_and_api() -> None:
    base = _sample_multi_output_diagram("none")
    csv_text = "from,to,flow,amount,unit,source\nplant,env,co2_fossil,450,kg,Plant CEMS 2026\n"
    imported = parse_tabular_activity_bytes("plant_meter.csv", csv_text.encode("utf-8"), existing_diagram=base)
    assert imported.updated_edges == 1
    co2_edge = next(e for e in imported.diagram.edges if e.flow == "co2_fossil")
    assert co2_edge.amount == pytest.approx(450.0)
    assert co2_edge.source == "Plant CEMS 2026"

    xlsx_bytes = _make_minimal_xlsx(
        [
            ["from", "to", "flow", "kind", "amount", "unit", "source"],
            ["gas_grid", "reformer", "natural_gas", "material", "220", "m3", "Meter XLSX"],
            ["reformer", "final_product", "ammonia", "material", "100", "kg", "Plant log"],
            ["reformer", "env", "co2_fossil", "emission", "180", "kg", "Stack sensor"],
        ]
    )
    client = TestClient(app)
    res = client.post(
        "/api/import",
        json={
            "filename": "activity.xlsx",
            "content_base64": base64.b64encode(xlsx_bytes).decode("ascii"),
        },
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["rows_parsed"] == 3
    assert payload["added_edges"] == 3
    calc = client.post("/api/calculate", json=payload["diagram"])
    assert calc.status_code == 200
    assert calc.json()["result"]["solution"]["total_impact"] >= 180.0
