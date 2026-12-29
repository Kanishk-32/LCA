from __future__ import annotations

import json
from pathlib import Path
import shutil
import zipfile

from fastapi.testclient import TestClient
import pytest

from api.index import app
from ecolens.databases import (
    DatabaseStore,
    ProcessToDiagramRequest,
    ProductSystemRequest,
    process_to_diagram,
    solve_database_process,
)
from ecolens.databases.ecospold1 import parse_ecospold1_xml
from ecolens.databases.olca_jsonld import iter_jsonld_lcia_methods
from ecolens.databases.pack_builder import build_compact_pack
from ecolens.databases.zolca_reader import inspect_zolca_archive
from ecolens.graph import validate_diagram


def _make_ecospold_xml(
    name: str,
    geo: str,
    unit: str,
    amount: float,
    exchanges_xml: str,
) -> bytes:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<ecoSpold xmlns="http://www.EcoInvent.org/EcoSpold01">
  <dataset number="1" generator="test">
    <metaInformation>
      <processInformation>
        <referenceFunction name="{name}" unit="{unit}" amount="{amount}" category="Chemicals" subCategory="Fertilizers" />
        <geography location="{geo}" />
        <technology text="Steam reforming &amp; synthesis" />
        <timePeriod startDate="2020-01-01" endDate="2025-12-31" />
        <dataSetInformation generalComment="Synthetic unit process test" />
      </processInformation>
    </metaInformation>
    <flowData>
      <exchange number="1" name="{name}" unit="{unit}" meanValue="{amount}" category="Chemicals" subCategory="Fertilizers">
        <outputGroup>0</outputGroup>
      </exchange>
      {exchanges_xml}
    </flowData>
  </dataset>
</ecoSpold>""".encode("utf-8")


def _build_synthetic_data_dir(tmp_path: Path) -> Path:
    data_dir = tmp_path / "data"
    db_dir = data_dir / "databases"
    (data_dir / "starter").mkdir(parents=True)
    db_dir.mkdir(parents=True)

    # 1. EcoSpold v1 ZIP with 2 linked processes: Electricity -> Urea
    elec_xml = _make_ecospold_xml(
        "Electricity, medium voltage",
        "IN",
        "kWh",
        1.0,
        '<exchange number="2" name="Carbon dioxide, fossil" unit="kg" meanValue="0.80" category="air" subCategory="unspecified"><outputGroup>4</outputGroup></exchange>',
    )
    urea_xml = _make_ecospold_xml(
        "Urea, as N, at plant",
        "IN",
        "kg",
        1.0,
        """
        <exchange number="2" name="Electricity, medium voltage" unit="kWh" meanValue="2.0" category="Energy" subCategory="Electricity" location="IN"><inputGroup>5</inputGroup></exchange>
        <exchange number="3" name="Carbon dioxide, fossil" unit="kg" meanValue="1.40" category="air" subCategory="unspecified"><outputGroup>4</outputGroup></exchange>
        """,
    )
    with zipfile.ZipFile(db_dir / "synth_bafu.zip", "w") as z:
        z.writestr("ecoSpold files/process_0001.xml", elec_xml)
        z.writestr("ecoSpold files/process_0002.xml", urea_xml)

    # 2. openLCA JSON-LD LCIA methods ZIP
    with zipfile.ZipFile(db_dir / "synth_methods.zip", "w") as z:
        z.writestr("openlca.json", json.dumps({"schemaVersion": 5}))
        z.writestr(
            "lcia_categories/cat-cc.json",
            json.dumps(
                {
                    "@id": "cat-cc",
                    "name": "Climate change",
                    "refUnit": "kg CO2-Eq",
                    "impactFactors": [
                        {
                            "value": 1.0,
                            "flow": {"name": "Carbon dioxide, fossil", "category": "Elementary flows/Emission to air"},
                            "unit": {"name": "kg"},
                        }
                    ],
                }
            ),
        )
        z.writestr(
            "lcia_methods/method-ef.json",
            json.dumps(
                {
                    "@id": "method-ef",
                    "name": "EF v3.1",
                    "impactCategories": [{"@id": "cat-cc", "name": "Climate change"}],
                }
            ),
        )

    # 3. Synthetic .zolca Apache Derby archive
    with zipfile.ZipFile(db_dir / "sample_archive.zolca", "w") as z:
        z.writestr("seg0/c10.dat", b"derby-page-data")

    return data_dir


def test_ecospold1_parser_and_zolca_inspector(tmp_path: Path) -> None:
    xml = _make_ecospold_xml(
        "Ammonia, liquid",
        "RER",
        "kg",
        1.0,
        '<exchange number="2" name="Methane, fossil" unit="kg" meanValue="0.01" category="air" subCategory="unspecified"><outputGroup>4</outputGroup></exchange>',
    )
    proc = parse_ecospold1_xml(xml, "fallback-1")
    assert proc is not None
    assert proc.name == "Ammonia, liquid"
    assert proc.geography == "RER"
    assert len(proc.exchanges) == 1
    assert any(e.is_elementary and e.flow_name == "Methane, fossil" for e in proc.exchanges)

    zolca_path = tmp_path / "demo.zolca"
    with zipfile.ZipFile(zolca_path, "w") as z:
        z.writestr("seg0/c20.dat", b"derby")
    info = inspect_zolca_archive(zolca_path)
    assert info.format == "zolca_derby"
    assert info.available is False
    assert info.indexed is False
    assert "Derby" in (info.note or "")


def test_jsonld_lcia_and_recursive_solver_and_pack_fallback(tmp_path: Path) -> None:
    data_dir = _build_synthetic_data_dir(tmp_path)
    methods_parsed = list(iter_jsonld_lcia_methods(data_dir / "databases" / "synth_methods.zip", "synth_methods"))
    assert len(methods_parsed) == 1
    assert methods_parsed[0].method.name == "EF v3.1"

    store = DatabaseStore(data_dir=data_dir)
    dbs = store.list_databases()
    formats = {d.format for d in dbs}
    assert {"ecospold1", "olca_jsonld", "zolca_derby"} <= formats

    procs = store.search_processes(q="urea", geography="IN")
    assert len(procs) == 1
    urea_summary = procs[0]

    detail = store.get_process(urea_summary.db_id, urea_summary.process_id)
    assert detail.geography == "IN"
    assert len(detail.exchanges) == 2

    methods = store.list_lcia_methods()
    assert methods[0].name == "EF v3.1"

    # Analytic check: 1 kg Urea emits 1.40 CO2 directly + 2.0 kWh * 0.80 CO2 = 3.00 kg CO2-Eq
    res = solve_database_process(
        store,
        ProductSystemRequest(
            db_id=urea_summary.db_id,
            process_id=urea_summary.process_id,
            amount=1.0,
            lcia_method_id=methods[0].id,
        ),
    )
    assert res.linked_process_count == 2
    assert res.residual_error < 1e-9
    assert res.category_scores[0].total_impact == pytest.approx(3.0, rel=1e-6)

    # Convert process + upstream input into editable EcoLens ProjectDiagram
    diagram = process_to_diagram(
        store,
        ProcessToDiagramRequest(
            db_id=urea_summary.db_id,
            process_id=urea_summary.process_id,
            amount=1.0,
            upstream_depth=1,
            method="IPCC_2021_GWP100",
        ),
    )
    report = validate_diagram(diagram)
    assert report.valid
    assert len(diagram.nodes) >= 3

    # Build compact pack and verify offline/Vercel mode without data/databases/
    gz_pack = build_compact_pack(
        store,
        db_id=urea_summary.db_id,
        seed_patterns=("urea",),
        target_geos={"IN"},
        method_names=("EF v3.1",),
        max_processes=50,
    )
    assert gz_pack.exists()
    shutil.rmtree(data_dir / "databases")

    pack_store = DatabaseStore(data_dir=data_dir)
    pack_procs = pack_store.search_processes(q="urea", geography="IN")
    assert len(pack_procs) == 1
    pack_res = solve_database_process(
        pack_store,
        ProductSystemRequest(
            db_id=pack_procs[0].db_id,
            process_id=pack_procs[0].process_id,
            amount=1.0,
            lcia_method_id=methods[0].id,
        ),
    )
    assert pack_res.category_scores[0].total_impact == pytest.approx(3.0, rel=1e-6)
    pack_db = next(d for d in pack_store.list_databases() if d.id == urea_summary.db_id)
    assert pack_db.process_count == 2


_HAS_LOCAL_DBS = any((Path(__file__).resolve().parents[1] / "data" / "databases").glob("*.zip"))


@pytest.mark.skipif(not _HAS_LOCAL_DBS, reason="Local gitignored LCA archives not present in CI")
def test_real_database_and_api_endpoints() -> None:
    client = TestClient(app)

    res = client.get("/api/databases")
    assert res.status_code == 200
    payload = res.json()
    assert payload["databases"]
    assert payload["methods"]

    search_res = client.get("/api/databases/processes", params={"q": "urea, as n", "geography": "RER"})
    assert search_res.status_code == 200
    procs = search_res.json()
    assert procs
    target = procs[0]

    detail_res = client.get(f"/api/databases/processes/{target['db_id']}/{target['process_id']}")
    assert detail_res.status_code == 200
    assert detail_res.json()["name"] == target["name"]

    ef_method = next(m for m in payload["methods"] if m["name"] == "EF v3.1")
    calc_res = client.post(
        "/api/databases/calculate",
        json={
            "db_id": target["db_id"],
            "process_id": target["process_id"],
            "amount": 1.0,
            "lcia_method_id": ef_method["id"],
        },
    )
    assert calc_res.status_code == 200
    calc_data = calc_res.json()
    cc = next(c for c in calc_data["category_scores"] if c["category_name"] == "Climate change")
    assert cc["total_impact"] == pytest.approx(3.44, rel=0.05)
    fossil = next(c for c in calc_data["category_scores"] if c["category_name"] == "Energy resources: non-renewable")
    assert fossil["total_impact"] == pytest.approx(61.95, rel=0.02)

    diag_res = client.post(
        "/api/databases/to-diagram",
        json={
            "db_id": target["db_id"],
            "process_id": target["process_id"],
            "amount": 1.0,
            "upstream_depth": 2,
            "method": "IPCC_2021_GWP100",
        },
    )
    assert diag_res.status_code == 200
    diag = diag_res.json()
    check_res = client.post("/api/check", json=diag)
    assert check_res.status_code == 200
    assert check_res.json()["valid"] is True


@pytest.mark.skipif(not _HAS_LOCAL_DBS, reason="Local gitignored LCA archives not present in CI")
def test_provider_subdiagram_linking_scales_and_balances() -> None:
    client = TestClient(app)
    hits = client.get("/api/databases/processes", params={"q": "polyethylene", "db_id": "bafu_2026", "limit": 1}).json()
    assert hits
    prov = hits[0]

    sub_res = client.post(
        "/api/databases/provider-subdiagram",
        json={
            "db_id": prov["db_id"],
            "process_id": prov["process_id"],
            "amount": 1.0,
            "upstream_depth": 1,
        },
    )
    assert sub_res.status_code == 200
    sub = sub_res.json()
    assert sub["provider_meta"]["db_id"] == prov["db_id"]
    assert sub["provider_meta"]["process_id"] == prov["process_id"]
    assert sub["exit_node"]

    def make_parent(amount: float, unit: str) -> dict:
        return {
            "project": {
                "name": "Linked Provider Scaling Test",
                "functional_unit": {"node": "prod", "amount": amount, "unit": unit},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "raw", "type": "source", "name": "Linked Input", "stage": "cradle", "sub_diagram": sub},
                {"id": "step", "type": "process", "name": "Core Process", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Final Product", "stage": "gate"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "raw", "to": "step", "flow": "raw_material", "kind": "material", "amount": amount, "unit": unit},
                {"from": "step", "to": "prod", "flow": "finished_product", "kind": "material", "amount": amount, "unit": unit},
            ],
        }

    p1 = make_parent(1.0, "kg")
    p25 = make_parent(25.0, "kg")
    p25_ton = make_parent(0.025, "t")

    chk25 = client.post("/api/check", json=p25)
    assert chk25.status_code == 200
    assert chk25.json()["valid"] is True
    assert not [i for i in chk25.json()["issues"] if i["severity"] in ("error", "warning")]

    c1 = client.post("/api/calculate", json=p1).json()["result"]["solution"]["total_impact"]
    c25 = client.post("/api/calculate", json=p25).json()["result"]["solution"]["total_impact"]
    c25_t = client.post("/api/calculate", json=p25_ton).json()["result"]["solution"]["total_impact"]

    assert c1 > 0.0
    assert c25 == pytest.approx(25.0 * c1, rel=1e-6)
    assert c25_t == pytest.approx(c25, rel=1e-6)


def test_custom_process_crud_and_zip_upload_in_pack_mode(tmp_path: Path, monkeypatch) -> None:
    """Verify custom unit processes & uploaded .zip databases persist cleanly over read-only compact packs."""
    import base64
    import io

    from ecolens.api import routes_databases
    from ecolens.config import ecospold_db_id

    data_dir = _build_synthetic_data_dir(tmp_path)
    base_store = DatabaseStore(data_dir=data_dir)
    gz_pack = build_compact_pack(
        base_store,
        db_id=ecospold_db_id(),
        seed_patterns=("urea",),
        target_geos={"IN"},
        method_names=("EF v3.1",),
        max_processes=25,
    )
    assert gz_pack.exists()
    shutil.rmtree(data_dir / "databases")
    (data_dir / "databases").mkdir(parents=True)

    pack_store = DatabaseStore(data_dir=data_dir)
    monkeypatch.setattr(routes_databases, "_db_store", pack_store)
    client = TestClient(app)

    # 1. Create a custom process via HTTP endpoint
    create_res = client.post(
        "/api/databases/processes",
        json={
            "name": "Bio-based Adhesive Production",
            "geography": "GLO",
            "category": "Polymers",
            "unit": "kg",
            "amount": 1.0,
            "technology": "Custom synthesis test",
            "exchanges": [
                {
                    "flow_name": "Carbon dioxide, fossil",
                    "category": "Elementary flows/emission/air",
                    "unit": "kg",
                    "amount": 2.5,
                    "is_input": False,
                    "is_elementary": True,
                }
            ],
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["db_id"] == "custom_processes"
    assert created["name"] == "Bio-based Adhesive Production"

    # Search merges base pack ("urea") AND custom DB
    assert len(pack_store.search_processes(q="urea")) >= 1
    assert len(pack_store.search_processes(q="Adhesive")) == 1

    # Solve custom process with EF v3.1 method from pack
    ef_id = pack_store.list_lcia_methods()[0].id
    solve_res = client.post(
        "/api/databases/calculate",
        json={
            "db_id": created["db_id"],
            "process_id": created["process_id"],
            "amount": 2.0,
            "lcia_method_id": ef_id,
        },
    )
    assert solve_res.status_code == 200
    assert solve_res.json()["category_scores"][0]["total_impact"] == pytest.approx(5.0, rel=1e-6)

    # 2. Upload an openLCA 1.x style JSON-LD archive via /api/databases/upload without losing pack processes
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("meta.info", "{}")
        z.writestr(
            "processes/p1.json",
            json.dumps(
                {
                    "@id": "sib-test-1",
                    "name": "Sodium-Ion Cathode Mix",
                    "location": {"name": "Europe"},
                    "category": {"name": "Batteries", "categoryPath": ["Manufacturing", "Batteries"]},
                    "exchanges": [
                        {
                            "input": False,
                            "quantitativeReference": True,
                            "amount": 1.0,
                            "unit": {"name": "kg"},
                            "flow": {"name": "Cathode Mix", "flowType": "PRODUCT_FLOW"},
                        },
                        {
                            "input": False,
                            "amount": 1.4,
                            "unit": {"name": "kg"},
                            "flow": {
                                "name": "Carbon dioxide, fossil",
                                "flowType": "ELEMENTARY_FLOW",
                                "category": {"name": "air", "categoryPath": ["Elementary flows", "emission"]},
                            },
                        },
                    ],
                }
            ),
        )
    import base64

    up_res = client.post(
        "/api/databases/upload",
        json={
            "filename": "custom_olca1_pack.zip",
            "content_base64": base64.b64encode(buf.getvalue()).decode("ascii"),
        },
    )
    assert up_res.status_code == 200
    up_info = up_res.json()
    assert up_info["process_count"] == 1
    assert len(pack_store.search_processes(q="Cathode")) == 1
    assert len(pack_store.search_processes(q="urea")) >= 1

    # 3. Catalog endpoint works
    cat_res = client.get("/api/databases/catalog")
    assert cat_res.status_code == 200
    assert any(item["direct_zip"] for item in cat_res.json())

    # 4. Delete custom process cleans up cleanly
    del_res = client.delete(f"/api/databases/processes/{created['db_id']}/{created['process_id']}")
    assert del_res.status_code == 200
    assert len(pack_store.search_processes(q="Adhesive")) == 0


def test_remote_pack_url_fallback_loads_processes(tmp_path: Path, monkeypatch) -> None:
    """Verify ECOLENS_PACK_URL streams & caches a remote gzip pack when no local archive/pack exists."""
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    import threading

    data_dir = _build_synthetic_data_dir(tmp_path)
    base_store = DatabaseStore(data_dir=data_dir)
    gz_pack = build_compact_pack(
        base_store,
        seed_patterns=("urea",),
        target_geos={"IN"},
        method_names=("EF v3.1",),
        max_processes=25,
    )
    serve_dir = tmp_path / "remote"
    serve_dir.mkdir()
    remote_gz = serve_dir / "ecolens_pack.sqlite.gz"
    shutil.copyfile(gz_pack, remote_gz)

    empty_data = tmp_path / "empty_data"
    (empty_data / "databases").mkdir(parents=True)
    (empty_data / "packs").mkdir(parents=True)

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(serve_dir)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        monkeypatch.setenv("ECOLENS_PACK_URL", f"http://127.0.0.1:{port}/ecolens_pack.sqlite.gz")
        # Plain http://127.0.0.1 must be refused by default SSRF guard.
        guarded_store = DatabaseStore(data_dir=empty_data)
        with pytest.raises(ValueError, match="https://"):
            guarded_store.list_databases()
        # Allow the local fixture HTTP server strictly inside this test by replacing the
        # validated transport: the guard above already proved the URL is rejected.
        def _plain_http_stream(url: str, *, timeout: float, max_redirects: int = 3):
            import urllib.request

            return urllib.request.urlopen(url, timeout=timeout), url

        monkeypatch.setattr("ecolens.databases.store.read_public_archive_stream", _plain_http_stream)
        remote_store = DatabaseStore(data_dir=empty_data)
        dbs = remote_store.list_databases()
        procs = remote_store.search_processes(q="urea")
        assert dbs
        assert len(procs) >= 1
    finally:
        server.shutdown()
        server.server_close()


def test_ilcd_archive_parses_and_indexes(tmp_path: Path) -> None:
    """Verify native ILCD XML .zip archives are detected, parsed, and indexed by DatabaseStore."""
    from ecolens.databases.ilcd import iter_ilcd_processes

    data_dir = tmp_path / "data"
    (data_dir / "databases").mkdir(parents=True)
    zip_path = data_dir / "databases" / "sample_ilcd.zip"

    ug_xml = """<?xml version="1.0" encoding="UTF-8"?>
<unitGroupDataSet xmlns="http://lca.jrc.it/ILCD/UnitGroup" xmlns:common="http://lca.jrc.it/ILCD/Common">
  <unitGroupInformation>
    <dataSetInformation><common:UUID>ug-mass</common:UUID></dataSetInformation>
    <quantitativeReference><referenceToReferenceUnit>0</referenceToReferenceUnit></quantitativeReference>
  </unitGroupInformation>
  <units><unit dataSetInternalID="0"><name>kg</name></unit></units>
</unitGroupDataSet>"""
    fp_xml = """<?xml version="1.0" encoding="UTF-8"?>
<flowPropertyDataSet xmlns="http://lca.jrc.it/ILCD/FlowProperty" xmlns:common="http://lca.jrc.it/ILCD/Common">
  <flowPropertiesInformation>
    <dataSetInformation><common:UUID>fp-mass</common:UUID></dataSetInformation>
    <quantitativeReference><referenceToReferenceUnitGroup refObjectId="ug-mass"/></quantitativeReference>
  </flowPropertiesInformation>
</flowPropertyDataSet>"""
    flow_prod_xml = """<?xml version="1.0" encoding="UTF-8"?>
<flowDataSet xmlns="http://lca.jrc.it/ILCD/Flow" xmlns:common="http://lca.jrc.it/ILCD/Common">
  <flowInformation>
    <dataSetInformation><common:UUID>flow-ref</common:UUID></dataSetInformation>
    <quantitativeReference><referenceToReferenceFlowProperty>0</referenceToReferenceFlowProperty></quantitativeReference>
  </flowInformation>
  <modellingAndValidation><LCIMethod><typeOfDataSet>Product flow</typeOfDataSet></LCIMethod></modellingAndValidation>
  <flowProperties><flowProperty dataSetInternalID="0"><referenceToFlowPropertyDataSet refObjectId="fp-mass"/></flowProperty></flowProperties>
</flowDataSet>"""
    flow_elem_xml = """<?xml version="1.0" encoding="UTF-8"?>
<flowDataSet xmlns="http://lca.jrc.it/ILCD/Flow" xmlns:common="http://lca.jrc.it/ILCD/Common">
  <flowInformation>
    <dataSetInformation><common:UUID>flow-co2</common:UUID><classificationInformation><common:elementaryFlowCategorization><common:category>Emissions to air</common:category></common:elementaryFlowCategorization></classificationInformation></dataSetInformation>
    <quantitativeReference><referenceToReferenceFlowProperty>0</referenceToReferenceFlowProperty></quantitativeReference>
  </flowInformation>
  <modellingAndValidation><LCIMethod><typeOfDataSet>Elementary flow</typeOfDataSet></LCIMethod></modellingAndValidation>
  <flowProperties><flowProperty dataSetInternalID="0"><referenceToFlowPropertyDataSet refObjectId="fp-mass"/></flowProperty></flowProperties>
</flowDataSet>"""
    proc_xml = """<?xml version="1.0" encoding="UTF-8"?>
<processDataSet xmlns="http://lca.jrc.it/ILCD/Process" xmlns:common="http://lca.jrc.it/ILCD/Common">
  <processInformation>
    <dataSetInformation>
      <common:UUID>proc-ilcd-1</common:UUID>
      <name><baseName>Solar thermal heat</baseName></name>
      <classificationInformation><common:classification><common:class>Energy</common:class><common:class>Thermal</common:class></common:classification></classificationInformation>
    </dataSetInformation>
    <quantitativeReference><referenceToReferenceFlow>0</referenceToReferenceFlow></quantitativeReference>
    <geography><locationOfOperationSupplyOrProduction location="RER"/></geography>
  </processInformation>
  <exchanges>
    <exchange dataSetInternalID="0">
      <referenceToFlowDataSet refObjectId="flow-ref"><common:shortDescription>Solar thermal heat</common:shortDescription></referenceToFlowDataSet>
      <exchangeDirection>Output</exchangeDirection>
      <resultingAmount>1.0</resultingAmount>
    </exchange>
    <exchange dataSetInternalID="1">
      <referenceToFlowDataSet refObjectId="flow-co2"><common:shortDescription>Carbon dioxide, fossil</common:shortDescription></referenceToFlowDataSet>
      <exchangeDirection>Output</exchangeDirection>
      <resultingAmount>0.042</resultingAmount>
    </exchange>
  </exchanges>
</processDataSet>"""

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("ILCD/unitgroups/ug-mass.xml", ug_xml)
        zf.writestr("ILCD/flowproperties/fp-mass.xml", fp_xml)
        zf.writestr("ILCD/flows/flow-ref.xml", flow_prod_xml)
        zf.writestr("ILCD/flows/flow-co2.xml", flow_elem_xml)
        zf.writestr("ILCD/processes/proc-ilcd-1.xml", proc_xml)

    parsed = list(iter_ilcd_processes(zip_path, db_id="sample_ilcd"))
    assert len(parsed) == 1
    assert parsed[0].name == "Solar thermal heat"
    assert parsed[0].geography == "RER"
    assert parsed[0].unit == "kg"
    assert any(ex.is_elementary and ex.flow_name == "Carbon dioxide, fossil" and ex.amount == pytest.approx(0.042) for ex in parsed[0].exchanges)

    store = DatabaseStore(data_dir=data_dir)
    hits = store.search_processes(q="Solar thermal")
    assert len(hits) == 1
    assert hits[0].db_id == "sample_ilcd"


def test_oekobaudat_csv_converter_produces_valid_jsonld(tmp_path: Path) -> None:
    """Verify ÖKOBAUDAT semicolon CSV converts into a valid openLCA JSON-LD .zip indexed by DatabaseStore."""
    from ecolens.databases.oekobaudat import convert_oekobaudat_csv_to_jsonld_zip

    csv_text = (
        "UUID;Version;Name (de);Name (en);Kategorie (en);Laenderkennung;Referenzjahr;Konformitaet;Declaration owner;"
        "Modul;Bezugsgroesse;Bezugseinheit;Referenzfluss-Name;GWP;GWPfossil (A2);GWPtotal (A2);FW;PENRE\n"
        "11111111-1111-1111-1111-111111111111;00.01;Beton C25/30;Concrete C25/30;Mineral building products/Concrete;"
        "DE;2023;EN 15804+A2;TestLab;A1-A3;1;m3;Concrete C25/30;210.5;208.0;209.0;0.95;950.0\n"
    )
    data_dir = tmp_path / "data"
    (data_dir / "databases").mkdir(parents=True)
    out_zip = data_dir / "databases" / "oekobaudat_test.zip"

    count = convert_oekobaudat_csv_to_jsonld_zip(csv_text.encode("utf-8"), out_zip)
    assert count == 1
    assert out_zip.exists()

    store = DatabaseStore(data_dir=data_dir)
    hits = store.search_processes(q="Concrete C25/30")
    assert len(hits) == 1
    assert hits[0].unit == "m3"
    detail = store.get_process(hits[0].db_id, hits[0].process_id)
    assert any(ex.flow_name == "Carbon dioxide, fossil" and ex.amount == pytest.approx(208.0) for ex in detail.exchanges)


def test_agribalyse_and_carbonfact_converters_index_cleanly(tmp_path: Path) -> None:
    """Verify Agribalyse 4 CSV and Carbonfact CSV archives convert into valid openLCA JSON-LD zips."""
    import io

    from ecolens.databases.agribalyse import convert_agribalyse_csv_to_jsonld_zip
    from ecolens.databases.carbonfact import convert_carbonfact_zip_to_jsonld_zip

    data_dir = tmp_path / "data"
    (data_dir / "databases").mkdir(parents=True)

    agb_csv = (
        "Code AGB,Code CIQUAL,Groupe d'aliment,Sous-groupe d'aliment,Nom du Produit en Français,"
        "LCI Name,DQR,Score unique EF,Changement climatique,Épuisement des ressources eau,"
        "Changement climatique - Fossil,Changement climatique - Land use and Land use change\n"
        "99001,99001,fruits et légumes,légumes,Tomate bio,\"Tomato, organic, greenhouse\",2.4,0.12,1.35,0.42,1.20,0.05\n"
    ).encode("utf-8")
    agb_zip = data_dir / "databases" / "agb_test.zip"
    assert convert_agribalyse_csv_to_jsonld_zip(agb_csv, agb_zip) == 1

    cf_src_buf = io.BytesIO()
    with zipfile.ZipFile(cf_src_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "repo/datasets/spinning/impact-scores.csv",
            "descriptor,Activity,GHG,FRU,WTU,ACD,FWE,LDU\n"
            "MATERIAL_PROCESS_STEP:YARN/SPINNING#COTTON@IN,\"Ring spinning, organic cotton\",2.15,31.0,0.8,0.01,0.001,1.2\n",
        )
    cf_zip = data_dir / "databases" / "cf_test.zip"
    assert convert_carbonfact_zip_to_jsonld_zip(cf_src_buf.getvalue(), cf_zip) == 1

    store = DatabaseStore(data_dir=data_dir)
    agb_hits = store.search_processes(q="Tomato, organic")
    assert len(agb_hits) == 1
    assert agb_hits[0].geography == "FR"
    agb_detail = store.get_process(agb_hits[0].db_id, agb_hits[0].process_id)
    assert any(ex.flow_name == "Carbon dioxide, fossil" and ex.amount == pytest.approx(1.20) for ex in agb_detail.exchanges)

    cf_hits = store.search_processes(q="Ring spinning, organic cotton")
    assert len(cf_hits) == 1
    assert cf_hits[0].geography == "IN"
    cf_detail = store.get_process(cf_hits[0].db_id, cf_hits[0].process_id)
    assert any(ex.flow_name == "Carbon dioxide, fossil" and ex.amount == pytest.approx(2.15) for ex in cf_detail.exchanges)


def test_open_factor_converters_base_carbone_desnz_epa_owid(tmp_path: Path) -> None:
    """Verify Base Carbone, UK DESNZ, US EPA Hub, and OWID grid converters index cleanly."""
    import io

    from ecolens.databases.base_carbone import convert_base_carbone_csv_to_jsonld_zip
    from ecolens.databases.desnz import convert_desnz_xlsx_to_jsonld_zip
    from ecolens.databases.epa_hub import convert_epa_hub_xlsx_to_jsonld_zip
    from ecolens.databases.owid_grid import convert_owid_electricity_csv_to_jsonld_zip

    data_dir = tmp_path / "data"
    (data_dir / "databases").mkdir(parents=True)

    # 1. ADEME Base Carbone CSV
    bc_csv = (
        "Type Ligne;Identifiant de l'élément;Statut de l'élément;Type poste;Nom base français;"
        "Nom base anglais;Nom attribut anglais;Nom frontière anglais;Code de la catégorie;"
        "Unité français;Unité anglais;Source;Localisation géographique;Incertitude;"
        "Total poste non décomposé;CO2f;CH4f;N2O\n"
        "Elément;1001;Valide générique;;Acier;Steel billet;primary;cradle to gate;"
        "Achats de biens > Métaux;kgCO2e/kg;kgCO2e/kg;ADEME;Europe;20;2,10;2,05;0,001;0,0001\n"
    ).encode("cp1252")
    assert convert_base_carbone_csv_to_jsonld_zip(bc_csv, data_dir / "databases" / "bc_test.zip") == 1

    # 2. OWID / Ember Electricity Intensity CSV
    owid_csv = (
        "Entity,Code,Year,Carbon intensity\n"
        "India,IND,2024,705.0\n"
        "India,IND,2025,670.13\n"
    ).encode("utf-8")
    assert convert_owid_electricity_csv_to_jsonld_zip(owid_csv, data_dir / "databases" / "owid_test.zip") == 1

    def _minimal_xlsx(sheet_rows: list[list[str]], second_sheet: bool = False) -> bytes:
        def _col_letter(idx: int) -> str:
            res = ""
            n = idx + 1
            while n > 0:
                n, rem = divmod(n - 1, 26)
                res = chr(65 + rem) + res
            return res

        rows_xml = []
        for r_i, row in enumerate(sheet_rows, start=1):
            cells = []
            for c_i, val in enumerate(row):
                if val == "":
                    continue
                ref = f"{_col_letter(c_i)}{r_i}"
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{val}</t></is></c>')
            rows_xml.append(f'<row r="{r_i}">{"".join(cells)}</row>')
        sheet_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetData>{"".join(rows_xml)}</sheetData></worksheet>'
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "xl/workbook.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                '<sheets><sheet name="Sheet1" sheetId="1"/></sheets></workbook>',
            )
            if second_sheet:
                zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
                zf.writestr("xl/worksheets/sheet2.xml", sheet_xml)
            else:
                zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        return buf.getvalue()

    # 3. UK DESNZ minimal XLSX
    desnz_xlsx = _minimal_xlsx(
        [
            ["ID", "Scope", "Level 1", "Level 2", "Level 3", "Level 4", "Column Text", "UOM", "GHG/Unit", "GHG Conversion Factor 2026"],
            ["1_1_1_1_1", "Scope 3", "Material use", "Plastics", "PET", "", "Primary material production", "tonnes", "kg CO2e", "2150.0"],
        ],
        second_sheet=True,
    )
    assert convert_desnz_xlsx_to_jsonld_zip(desnz_xlsx, data_dir / "databases" / "desnz_test.zip") == 1

    # 4. US EPA Hub minimal XLSX
    epa_xlsx = _minimal_xlsx(
        [
            ["", "Table 9", "Scope 3 Waste"],
            ["", "", "HDPE", "0.21", "0.02", "2.80", "NA", "NA", "NA"],
        ]
    )
    assert convert_epa_hub_xlsx_to_jsonld_zip(epa_xlsx, data_dir / "databases" / "epa_test.zip") == 3

    store = DatabaseStore(data_dir=data_dir)
    assert len(store.search_processes(q="Steel billet")) == 1
    assert len(store.search_processes(q="670.13")) == 0
    owid_hits = store.search_processes(q="Electricity grid carbon intensity - India")
    assert len(owid_hits) == 1
    assert "2025" in owid_hits[0].name
    assert len(store.search_processes(q="PET")) == 1
    assert len(store.search_processes(q="HDPE waste treatment - Combusted")) == 1



