from __future__ import annotations

import csv
import io

from fastapi.testclient import TestClient
import pytest

from api.index import app
from ecolens.data_io import get_method, get_template, load_grid_factors
from ecolens.databases.ecospold1 import parse_ecospold1_xml
from ecolens.engine import run_lca
from ecolens.models import ProjectDiagram
from ecolens.provenance import compute_project_hash


def test_explain_missing_factors_and_provenance_endpoints() -> None:
    client = TestClient(app)
    bakery = get_template("bakery").diagram.model_copy(deep=True)
    proc_id = next(n.id for n in bakery.nodes if n.type == "process")
    env_id = next(n.id for n in bakery.nodes if n.type == "environment")
    # Add an uncharacterized flow (pm has 0 CF under IPCC AR6 GWP100) to verify missing-factor detection
    bakery.edges.append(
        bakery.edges[0].model_copy(
            update={
                "source_node": proc_id,
                "target_node": env_id,
                "flow": "pm",
                "kind": "emission",
                "amount": 0.45,
                "unit": "kg",
                "data_type": "measured",
                "license": "Plant CEMS log",
            }
        )
    )
    payload = bakery.model_dump(by_alias=True)

    calc = client.post("/api/calculate", json=payload)
    assert calc.status_code == 200
    cdata = calc.json()
    assert cdata["stamp"]["engine_version"]
    assert cdata["stamp"]["project_hash"] == compute_project_hash(bakery)
    assert cdata["stamp"]["data_type_breakdown"]["measured"] == 1
    assert "not automatically" in cdata["stamp"]["disclaimer"].lower()

    explain = client.post("/api/explain", json=payload)
    assert explain.status_code == 200
    ex = explain.json()
    assert sum(ex["box_impacts"].values()) == pytest.approx(ex["total_impact"], rel=1e-6)
    assert len(ex["A_matrix"]) == len(ex["process_ids"])
    assert ex["residual_error"] < 1e-9

    missing = client.post("/api/missing-factors", json=payload)
    assert missing.status_code == 200
    mf = missing.json()
    assert mf["missing_count"] >= 1
    assert any(item["flow_id"] == "pm" for item in mf["missing_flows"])


def test_csv_jsonld_report_and_glossary_exports() -> None:
    client = TestClient(app)
    tmpl = get_template("bakery").diagram.model_dump(by_alias=True)

    calc = client.post("/api/calculate", json=tmpl).json()
    csv_res = client.post("/api/export/csv", json={"diagram": tmpl, "calculation": calc})
    assert csv_res.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_res.json()["csv"])))
    assert any(r and r[0] == "Box Hotspot" for r in rows)

    jsonld_res = client.post("/api/export/jsonld", json=tmpl)
    assert jsonld_res.status_code == 200
    jdoc = jsonld_res.json()
    assert jdoc["schemaVersion"] == 5
    assert jdoc["productSystem"]["@type"] == "ProductSystem"
    assert len(jdoc["processes"]) >= 2
    assert len(jdoc["impactMethods"]) == 1

    rep_res = client.post("/api/report", json=tmpl)
    assert rep_res.status_code == 200
    rdata = rep_res.json()
    assert len(rdata["interpretation_checklist"]) == 4

    gloss_res = client.get("/api/docs/glossary")
    assert gloss_res.status_code == 200
    terms = {item["term"] for item in gloss_res.json()}
    assert {"Functional Unit (FU)", "Technosphere Matrix (`A`)", "Pedigree Matrix / DQI"} <= terms


def test_pedigree_dqi_ecospold_uncertainty_and_open_grids() -> None:
    client = TestClient(app)
    qual = client.post(
        "/api/quality",
        json={
            "scores": [
                {"reliability": 1, "completeness": 1, "temporal": 1, "geographical": 1, "technological": 1},
                {"reliability": 4, "completeness": 3, "temporal": 4, "geographical": 3, "technological": 4},
            ]
        },
    )
    assert qual.status_code == 200
    qitems = qual.json()["results"]
    assert qitems[1]["gsd95"] > qitems[0]["gsd95"]
    assert qitems[1]["uncertainty"]["distribution"] == "lognormal"

    # Verify EcoSpold exchange attribute parsing for standardDeviation95 & pedigree
    xml = b"""<?xml version="1.0" encoding="utf-8"?>
<ecoSpold xmlns="http://www.EcoInvent.org/EcoSpold01">
  <dataset number="1">
    <metaInformation><processInformation><referenceFunction name="Power Grid" unit="kWh" amount="1.0" /></processInformation></metaInformation>
    <flowData>
      <exchange name="Natural gas" unit="m3" meanValue="0.2" uncertaintyType="1" standardDeviation95="1.15" generalComment="(1,2,2,1,3,BU:1.05)"><inputGroup>5</inputGroup></exchange>
    </flowData>
  </dataset>
</ecoSpold>"""
    proc = parse_ecospold1_xml(xml, "test-unc")
    assert proc is not None
    assert proc.exchanges[0].sd95 == pytest.approx(1.15)
    assert proc.exchanges[0].pedigree == "1,2,2,1,3"
    assert proc.exchanges[0].uncertainty_type == 1

    # Verify open OWID/Ember regional grid options are bundled with no *_bafu rows
    grids = load_grid_factors()
    assert not any(region.endswith("_bafu") for region in grids)
    assert "india" in grids
    assert grids["india"].co2_per_mwh == pytest.approx(670.13)
    assert "switzerland" in grids
    assert grids["switzerland"].co2_per_mwh == pytest.approx(39.22)


def test_subprocess_flattening_linearity_and_roundtrip() -> None:
    gwp = get_method("gwp100_ar6")
    parent = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Nested Sub-Process Demo",
                "functional_unit": {"node": "final_product", "amount": 1.0, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "raw_in", "type": "source", "name": "Raw Supply"},
                {
                    "id": "reactor_unit",
                    "type": "process",
                    "name": "Reactor Complex",
                    "stage": "gate",
                    "sub_diagram": {
                        "nodes": [
                            {"id": "sub_prep", "type": "process", "name": "Feed Prep"},
                            {"id": "sub_synth", "type": "process", "name": "Synthesis"},
                            {"id": "sub_env", "type": "environment", "name": "Env"},
                        ],
                        "edges": [
                            {"from": "sub_prep", "to": "sub_synth", "flow": "ammonia", "kind": "material", "amount": 1.0, "unit": "kg"},
                            {"from": "sub_synth", "to": "sub_env", "flow": "co2_fossil", "kind": "emission", "amount": 3.5, "unit": "kg"},
                        ],
                    },
                },
                {"id": "final_product", "type": "product", "name": "Final Product"},
            ],
            "edges": [
                {"from": "raw_in", "to": "reactor_unit", "flow": "water", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "reactor_unit", "to": "final_product", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "kg"},
            ],
        }
    )

    res1 = run_lca(parent, gwp)
    assert res1.solution.total_impact >= 3.5

    # Linearity: doubling functional unit amount doubles total impact
    doubled = parent.model_copy(deep=True)
    doubled.project.functional_unit.amount = 2.0
    res2 = run_lca(doubled, gwp)
    assert res2.solution.total_impact == pytest.approx(2.0 * res1.solution.total_impact, rel=1e-9)

    # JSON round-trip preserves hash & exact result
    dumped = parent.model_dump(by_alias=True)
    reloaded = ProjectDiagram.model_validate(dumped)
    assert compute_project_hash(reloaded) == compute_project_hash(parent)
    assert run_lca(reloaded, gwp).solution.total_impact == pytest.approx(res1.solution.total_impact)
