"""Data-integrity guards for the shipped starter library, templates and agent presets.

These tests fail CI when a shipped factor table, template or agent preset drifts
from the published unit anchors or from the data files it claims to use.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.index import app
from ecolens.agent.loader import load_agent_defaults, load_archetypes
from ecolens.api.schemas import MonteCarloRequest
from ecolens.data_io import load_background_lci, load_flows, load_grid_factors, load_methods, load_templates
from ecolens.data_io.exporters import export_diagram_jsonld
from ecolens.graph import apply_boundary_scope, parse_diagram, validate_diagram
from ecolens.models import Edge, FunctionalUnit, Node, ProjectDiagram, ProjectMetadata
from ecolens.units import convert, is_normal_volume

ROOT = Path(__file__).resolve().parents[1]


def _starter_rows(name: str) -> list[dict[str, str]]:
    with (ROOT / "data" / "starter" / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_every_template_and_blueprint_flow_is_defined() -> None:
    flow_ids = {f.id for f in load_flows()}
    for folder in ("data/templates", "data/starter/blueprints"):
        for path in sorted((ROOT / folder).glob("*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            for edge in payload.get("edges", []):
                assert edge["flow"] in flow_ids, f"{path.name}: unknown flow '{edge['flow']}'"


def test_every_shipped_template_passes_validation_without_mass_or_energy_warnings() -> None:
    methods = load_methods()
    for path in sorted((ROOT / "data" / "templates").glob("*.json")):
        diagram = ProjectDiagram.model_validate_json(path.read_text(encoding="utf-8"))
        report = validate_diagram(diagram, method=methods.get(diagram.project.method))
        blocking = [i for i in report.issues if i.severity in {"error", "warning"}]
        assert report.valid, f"{path.name}: {blocking}"
        assert not blocking, f"{path.name}: {[i.message for i in blocking]}"
        assert all(b.within_tolerance for b in report.balances), f"{path.name}: mass balance"
        assert all(e.within_tolerance for e in report.energy_balances), f"{path.name}: energy balance"


def test_method_reference_flow_anchor_is_one() -> None:
    methods = load_methods()
    # The reference flow of a kg <substance>e indicator must carry factor 1.0.
    anchors = {
        "acidification_cml": ("sox", 1.0),
        "eutrophication_cml": ("phosphate_water", 1.0),
        "recipe2016_acidification": ("sox", 1.0),
        "recipe2016_climate_change": ("co2_fossil", 1.0),
        "recipe2016_eutrophication_freshwater": ("phosphorus_water", 1.0),
        "pm_formation_recipe": ("pm", 1.0),
    }
    for method_id, (flow_id, expected) in anchors.items():
        assert methods[method_id].factors[flow_id] == pytest.approx(expected), method_id
    # IPCC AR6 WG1 GWP100 anchors.
    gwp = methods["gwp100_ar6"].factors
    assert gwp["co2_fossil"] == pytest.approx(1.0)
    assert gwp["ch4_fossil"] == pytest.approx(29.8)
    assert gwp["n2o"] == pytest.approx(273.0)
    # EF v3.1 climate uses the same AR6 values.
    ef = methods["ef31_climate_change"].factors
    assert ef["co2_fossil"] == pytest.approx(1.0)
    assert ef["ch4_fossil"] == pytest.approx(29.8)
    assert ef["n2o"] == pytest.approx(273.0)


def test_method_factor_units_match_flow_mass_units() -> None:
    for method in load_methods().values():
        for flow_id, unit in method.factor_units.items():
            assert unit == "kg", f"{method.id}/{flow_id} factor unit '{unit}'"


def test_grid_factors_declare_boundary_and_units_are_consistent() -> None:
    factors = load_grid_factors()
    assert factors["india"].boundary == "generation_direct"
    assert factors["switzerland"].boundary == "generation_direct"
    assert factors["renewable"].boundary == "lifecycle_ppa"
    assert not any(r.endswith("_bafu") for r in factors)
    for factor in factors.values():
        assert factor.boundary in {"generation_direct", "lifecycle_mv", "lifecycle_ppa"}
        assert factor.co2_per_kwh == pytest.approx(factor.co2_per_mwh / 1000.0)

    client = TestClient(app)
    resp = client.get("/api/library/grid_regions")
    assert resp.status_code == 200
    by_region = {row["region"]: row for row in resp.json()}
    assert by_region["india"]["boundary"] == "generation_direct"
    assert by_region["switzerland"]["boundary"] == "generation_direct"
    assert not any(r.endswith("_bafu") for r in by_region)


def test_flow_densities_match_the_physical_state() -> None:
    rows = {r["id"]: r for r in _starter_rows("flows.csv")}
    # 682 kg/m3 is liquid ammonia at its boiling point; 0.77 is the gas.
    assert float(rows["ammonia"]["density_kg_per_m3"]) == pytest.approx(682.0)
    assert float(rows["ammonia_gas"]["density_kg_per_m3"]) == pytest.approx(0.77)
    assert "normal m3" in rows["compressed_air"]["name"].lower()
    # Area-based product mass is declared separately from volume density.
    assert float(rows["finished_product"]["areal_density_kg_per_m2"]) == pytest.approx(12.5)


def test_normal_volume_and_short_ton_are_explicit_units() -> None:
    assert is_normal_volume("Nm3") and is_normal_volume("normal m3")
    assert convert(1.0, "sh tn", "kg") == pytest.approx(907.18474, rel=1e-9)
    assert convert(1.0, "t", "kg") == pytest.approx(1000.0)


def test_agent_defaults_cover_every_treatment_choice() -> None:
    defaults = load_agent_defaults()
    archetype = load_archetypes()["waste_and_combustion"]
    question = next(q for q in archetype.questions if q.id == "treatment_method")
    for choice in question.choices or []:
        rows = defaults.get(("treatment_method", choice.id)) or []
        assert rows, f"no agent_defaults.csv rows for treatment_method={choice.id}"
        params = {row["param"] for row in rows}
        assert {"FOSSIL_CARBON_FRACTION", "ENERGY_RECOVERY"} <= params


def test_biomass_combustion_books_co2_biogenic() -> None:
    rows = load_agent_defaults()[("energy_carrier", "biomass")]
    flow = next(row["flow"] for row in rows if row["param"] == "FUEL_CO2_PER_MJ")
    assert flow == "co2_biogenic"
    assert "co2_biogenic" in {f.id for f in load_flows()}


def test_monte_carlo_schema_honours_env_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    diagram = load_templates()[0].diagram
    monkeypatch.setenv("ECOLENS_MC_MAX_ITERATIONS", "5000")
    req = MonteCarloRequest.model_validate(
        {"diagram": diagram.model_dump(by_alias=True), "iterations": 4000}
    )
    assert req.iterations == 4000
    with pytest.raises(ValueError):
        MonteCarloRequest.model_validate(
            {"diagram": diagram.model_dump(by_alias=True), "iterations": 5001}
        )
    monkeypatch.setenv("ECOLENS_MC_MAX_ITERATIONS", "2000")
    with pytest.raises(ValueError):
        MonteCarloRequest.model_validate(
            {"diagram": diagram.model_dump(by_alias=True), "iterations": 2001}
        )


def test_exported_jsonld_marks_avoided_products_and_uses_https_context() -> None:
    diagram = ProjectDiagram(
        project=ProjectMetadata(
            name="Avoided Export", functional_unit=FunctionalUnit(node="prod", amount=1.0, unit="kg"),
            method="gwp100_ar6", scope="cradle_to_gate",
        ),
        nodes=[
            Node(id="credit", type="source", name="Credit", stage="cradle"),
            Node(id="proc", type="process", name="Step", stage="gate"),
            Node(id="prod", type="product", name="Product", stage="gate"),
        ],
        edges=[
            Edge(**{"from": "credit", "to": "proc"}, flow="recycled_material", kind="material",
                 amount=1.0, unit="kg", avoided=True),
            Edge(**{"from": "proc", "to": "prod"}, flow="finished_product", kind="material",
                 amount=1.0, unit="kg"),
        ],
    )
    doc = export_diagram_jsonld(diagram)
    assert doc["@context"].startswith("https://")
    proc = next(p for p in doc["processes"] if p["name"] == "Step")
    avoided = [e for e in proc["exchanges"] if e["isInput"] and e.get("isAvoidedProduct")]
    assert avoided and avoided[0]["amount"] == 1.0
    assert doc["productSystem"].get("processLinks"), "product system must carry processLinks"


def test_cradle_to_cradle_keeps_recovery_and_drops_disposal() -> None:
    diagram = ProjectDiagram(
        project=ProjectMetadata(
            name="Cradle to Cradle", functional_unit=FunctionalUnit(node="prod", amount=1.0, unit="kg"),
            method="gwp100_ar6", scope="cradle_to_cradle",
        ),
        nodes=[
            Node(id="mat", type="source", name="Material", stage="cradle"),
            Node(id="proc", type="process", name="Make", stage="gate"),
            Node(id="prod", type="product", name="Product", stage="gate"),
            Node(id="rec", type="process", name="Recovery", stage="grave"),
            Node(id="sink", type="waste", name="Disposal", stage="grave"),
        ],
        edges=[
            Edge(**{"from": "mat", "to": "proc"}, flow="raw_material", kind="material", amount=1.0, unit="kg"),
            Edge(**{"from": "proc", "to": "prod"}, flow="finished_product", kind="material", amount=1.0, unit="kg"),
            Edge(**{"from": "rec", "to": "proc"}, flow="recycled_material", kind="material", amount=0.5, unit="kg"),
            Edge(**{"from": "prod", "to": "sink"}, flow="solid_waste", kind="material", amount=0.2, unit="kg"),
        ],
    )
    kept_open = {n.id for n in apply_boundary_scope(diagram, {"cradle", "gate"}, loop_closure="open").nodes}
    kept_closed = {n.id for n in apply_boundary_scope(diagram, {"cradle", "gate"}, loop_closure="closed").nodes}
    assert "rec" not in kept_open and "sink" not in kept_open
    assert "rec" in kept_closed and "sink" not in kept_closed
    assert "rec" in {n.id for n in parse_diagram(diagram).technosphere_nodes}


def test_docs_have_no_absolute_local_links_or_stale_region_names() -> None:
    docs = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    for path in docs:
        text = path.read_text(encoding="utf-8")
        assert "file:///Users/" not in text, f"absolute local link in {path.name}"
        assert "global_fossil" not in text, f"stale region name in {path.name}"
