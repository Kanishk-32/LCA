from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from ecolens.agent import (
    AgentSession,
    BoundaryDraft,
    FunctionalUnitDraft,
    PlaybookSpec,
    build_project_metadata,
    qa,
    tools,
)
from ecolens.agent.schemas import SanityBand
from ecolens.agent.flowsheet import _ground_diagram
from ecolens.agent.intent import IntentResult, _extract_functional_unit
from ecolens.agent.resolver import ResolutionOutcome
from ecolens.models import Edge, EdgeUncertainty, FunctionalUnit, Node, ProjectDiagram, ProjectMetadata
from ecolens.quality import DataQualityScore, QualityAssessmentResponse


def _minimal_diagram(*, with_uncertainty: bool = False) -> ProjectDiagram:
    return ProjectDiagram(
        project=ProjectMetadata(
            name="audit-test",
            method="gwp100_ar6",
            scope="cradle_to_gate",
            functional_unit=FunctionalUnit(node="prod", amount=1.0, unit="kg"),
        ),
        nodes=[
            Node(id="src", type="source", name="Source", stage="cradle"),
            Node(id="proc", type="process", name="Process", stage="gate"),
            Node(id="prod", type="product", name="Product", stage="gate"),
            Node(id="env", type="environment", name="Environment", stage="gate"),
        ],
        edges=[
            Edge(
                id="e1",
                **{"from": "src", "to": "proc"},
                flow="electricity_grid",
                kind="energy",
                amount=1.0,
                unit="kWh",
                source="test",
                data_type="estimated",
                uncertainty=EdgeUncertainty(distribution="lognormal", sd_pct=15.0) if with_uncertainty else None,
            ),
            Edge(
                id="e2",
                **{"from": "proc", "to": "prod"},
                flow="finished_product",
                kind="material",
                amount=1.0,
                unit="kg",
                source="test",
                data_type="calculated",
            ),
            Edge(
                id="e3",
                **{"from": "proc", "to": "env"},
                flow="co2_fossil",
                kind="emission",
                amount=2.5,
                unit="kg",
                source="test",
                data_type="calculated",
            ),
        ],
    )


def test_b5_project_pedigree_quality_returns_valid_response() -> None:
    """B5: project_pedigree_quality must return QualityAssessmentResponse even with empty or EdgeUncertainty edges."""
    empty_diag = ProjectDiagram(
        project=ProjectMetadata(
            name="empty",
            method="gwp100_ar6",
            functional_unit=FunctionalUnit(node="prod", amount=1.0, unit="kg"),
        ),
        nodes=[Node(id="prod", type="product", name="Product")],
        edges=[],
    )
    res_empty = tools.project_pedigree_quality(empty_diag)
    assert isinstance(res_empty, QualityAssessmentResponse)
    assert len(res_empty.results) == 1
    assert res_empty.pedigree_table

    res_unc = tools.project_pedigree_quality(_minimal_diagram(with_uncertainty=True))
    assert isinstance(res_unc, QualityAssessmentResponse)
    assert len(res_unc.results) == 1
    assert res_unc.results[0].gsd95 > 1.0


def test_b5_project_pedigree_quality_uses_optional_dqi_attribute() -> None:
    """B5: if an edge uncertainty object carries a DataQualityScore .dqi attribute, it must be assessed."""
    diag = _minimal_diagram(with_uncertainty=False)
    dqi = DataQualityScore(reliability=4, completeness=4, temporal=4, geographical=4, technological=4)
    # Simulate a future/extended EdgeUncertainty carrying a .dqi field
    diag.edges[0].uncertainty = SimpleNamespace(dqi=dqi)  # type: ignore[assignment]
    res = tools.project_pedigree_quality(diag)
    assert len(res.results) == 1
    assert res.results[0].mean_dqi == pytest.approx(4.0)


def test_b5_edge_uncertainty_persists_dqi_through_model_validation() -> None:
    """B5: DQI supplied on an edge's uncertainty survives ProjectDiagram model validation."""
    unc = EdgeUncertainty.model_validate(
        {
            "distribution": "lognormal",
            "sd_pct": 15.0,
            "dqi": {
                "reliability": 4,
                "completeness": 4,
                "temporal": 4,
                "geographical": 4,
                "technological": 4,
            },
        }
    )
    assert isinstance(unc.dqi, DataQualityScore)
    diag = _minimal_diagram(with_uncertainty=False)
    diag.edges[0].uncertainty = unc
    res = tools.project_pedigree_quality(diag)
    assert len(res.results) == 1
    assert res.results[0].mean_dqi == pytest.approx(4.0)


def test_b7_plain_oz_uses_avoirdupois_and_troy_oz_uses_troy() -> None:
    """B7: plain oz must use 28.349523125 g while troy oz (including extra whitespace) uses 31.1034768 g."""
    fu_oz = _extract_functional_unit("1 oz coffee", 1.0, "kg", "coffee")
    assert fu_oz.unit == "g"
    assert fu_oz.amount == pytest.approx(28.3495, abs=1e-4)

    fu_10oz = _extract_functional_unit("10 oz coffee", 1.0, "kg", "coffee")
    assert fu_10oz.unit == "g"
    assert fu_10oz.amount == pytest.approx(283.4952, abs=1e-4)

    fu_troy = _extract_functional_unit("1 troy oz gold", 1.0, "kg", "gold")
    assert fu_troy.unit == "g"
    assert fu_troy.amount == pytest.approx(31.1035, abs=1e-4)

    fu_troy_ws = _extract_functional_unit("1 troy  oz gold", 1.0, "kg", "gold")
    assert fu_troy_ws.unit == "g"
    assert fu_troy_ws.amount == pytest.approx(31.1035, abs=1e-4)


def test_b8_agent_defaults_respect_env_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """B8: builder, flowsheet, and intent fallback defaults must honor config env overrides."""
    monkeypatch.setenv("ECOLENS_DEFAULT_METHOD", "ef31_climate_change")
    monkeypatch.setenv("ECOLENS_DEFAULT_SCOPE", "cradle_to_grave")
    monkeypatch.setenv("ECOLENS_GRID_REGION", "europe")

    intent = IntentResult(prompt="test")
    assert intent.scope == "cradle_to_grave"
    assert intent.grid_region == "europe"

    session = AgentSession(
        session_id="s-b8",
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="kg", product="widget"),
        boundary=BoundaryDraft(method="", scope="", region=""),
    )
    outcome = ResolutionOutcome(boundary_scope="", boundary_region="")
    meta = build_project_metadata(session, outcome, "prod", "Widget")
    assert meta.method == "ef31_climate_change"
    assert meta.scope == "cradle_to_grave"
    assert meta.grid_region == "europe"

    raw_fs = {
        "title": "Demo",
        "nodes": [
            {"id": "src", "type": "source", "name": "Input"},
            {"id": "p1", "type": "process", "name": "Step 1"},
            {"id": "p2", "type": "process", "name": "Step 2"},
            {"id": "product_out", "type": "product", "name": "Output"},
            {"id": "env_sink", "type": "environment", "name": "Env"},
        ],
        "edges": [
            {"from": "src", "to": "p1", "flow": "raw_material", "kind": "material", "amount": 1.0, "unit": "kg"},
            {"from": "p1", "to": "p2", "flow": "intermediate_material", "kind": "material", "amount": 1.0, "unit": "kg"},
            {"from": "p2", "to": "product_out", "flow": "finished_product", "kind": "material", "amount": 1.0, "unit": "kg"},
            {"from": "p1", "to": "env_sink", "flow": "co2_fossil", "kind": "emission", "amount": 1.0, "unit": "kg"},
        ],
    }
    grounded = _ground_diagram(
        raw_fs,
        prompt="widget",
        product_name="widget",
        fu_amount=1.0,
        fu_unit="kg",
        scope="cradle_to_gate",
        grid_region="europe",
        data_mode="no_database",
    )
    assert grounded is not None
    assert grounded[1].project.method == "ef31_climate_change"


def test_b9_qa_sanity_checks_all_bands() -> None:
    """B9: G-SANITY must evaluate every sanity band, not just sanity_bands[0]."""
    diag = _minimal_diagram()
    session = AgentSession(
        session_id="s-b9",
        data_mode="no_database",
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="kg", product="Product"),
    )
    pb = PlaybookSpec(
        id="multi_band_pb",
        title="Multi-band",
        sanity_bands=[
            SanityBand(category="climate_change", unit="kg CO2e/kg", min=0.0, max=100.0, basis="wide net range"),
            SanityBand(category="climate_change", unit="kg CO2e/kg", min=50.0, max=60.0, basis="strict band"),
        ],
    )
    summary = qa.run_qa_gates(session, diag, playbook=pb, run_mc=False)
    sanity = next(g for g in summary.gates if g.id == "G-SANITY")
    assert sanity.status == "warn"
    assert sanity.details["min"] == 50.0
    assert sanity.details["max"] == 60.0
    assert len(sanity.details["bands"]) == 2
    assert sanity.details["bands"][0]["in_band"] is True
    assert sanity.details["bands"][1]["in_band"] is False


def test_b9_qa_sanity_normalizes_functional_unit_units_to_band_basis() -> None:
    """G-SANITY must compare in the band's per-basis unit (g FU vs kg band, etc.)."""
    pb = PlaybookSpec(
        id="unit_basis_pb",
        title="Unit basis",
        sanity_bands=[
            SanityBand(category="climate_change", unit="kg CO2e/kg", min=0.0, max=100.0, basis="kg product basis"),
        ],
    )
    diag_kg = _minimal_diagram()
    session_kg = AgentSession(
        session_id="s-b9-units-kg",
        data_mode="no_database",
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="kg", product="Product"),
    )
    summary_kg = qa.run_qa_gates(session_kg, diag_kg, playbook=pb, run_mc=False)
    sanity_kg = next(g for g in summary_kg.gates if g.id == "G-SANITY")
    assert sanity_kg.status == "pass"

    diag_g = _minimal_diagram()
    diag_g.project.functional_unit = FunctionalUnit(node="prod", amount=1.0, unit="g")
    session_g = AgentSession(
        session_id="s-b9-units-g",
        data_mode="no_database",
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="g", product="Product"),
    )
    summary_g = qa.run_qa_gates(session_g, diag_g, playbook=pb, run_mc=False)
    sanity_g = next(g for g in summary_g.gates if g.id == "G-SANITY")
    assert sanity_g.status == "pass"
    # Same physical footprint expressed per 1 g and per 1 kg must match in kg CO2e/kg.
    assert sanity_g.details["per_unit"] == pytest.approx(sanity_kg.details["per_unit"])


def test_b9_qa_sanity_discloses_unevaluated_bands() -> None:
    diag = _minimal_diagram()
    session = AgentSession(
        session_id="s-b9-skip",
        data_mode="no_database",
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="kg", product="Product"),
    )
    pb = PlaybookSpec(
        id="skip_band_pb",
        title="Skip disclosure",
        sanity_bands=[
            SanityBand(category="climate_change", unit="kg CO2e/kg", min=2.0, max=3.0, basis="valid band"),
            SanityBand(category="unknown_category", unit="kg CO2e/kg", min=0.0, max=1.0, basis="unknown band"),
        ],
    )
    summary = qa.run_qa_gates(session, diag, playbook=pb, run_mc=False)
    sanity = next(g for g in summary.gates if g.id == "G-SANITY")
    assert sanity.status == "warn"
    assert "unknown_category" in sanity.message
    assert len(sanity.details["skipped"]) == 1


def test_b10_qa_uncert_uses_config_iterations_and_deterministic_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    """B10: G-UNCERT must pass config.default_mc_iterations() while preserving deterministic seed=42."""
    monkeypatch.setenv("ECOLENS_MC_ITERATIONS", "37")
    captured: dict[str, int] = {}
    orig = tools.project_uncertainty

    def _spy(diagram, iterations=200, seed=42):
        captured["iterations"] = iterations
        captured["seed"] = seed
        return orig(diagram, iterations=iterations, seed=seed)

    monkeypatch.setattr(tools, "project_uncertainty", _spy)
    diag = _minimal_diagram()
    session = AgentSession(
        session_id="s-b10",
        data_mode="no_database",
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="kg", product="Product"),
    )
    summary = qa.run_qa_gates(session, diag, run_mc=True)
    assert captured == {"iterations": 37, "seed": 42}
    unc = next(g for g in summary.gates if g.id == "G-UNCERT")
    assert unc.status in {"pass", "warn"}


def test_qa_gate_id_count_matches_documented_14() -> None:
    """Verify exact distinct G-* gate IDs emitted by src/ecolens/agent/qa.py (12 core + 2 fertilizer)."""
    source = Path(qa.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    gate_ids: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "QaGateResult":
            for kw in node.keywords:
                if kw.arg == "id" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    gate_ids.add(kw.value.value)
    assert len(gate_ids) == 14
    assert {"G-FERT-HYDROLYSIS", "G-FERT-TRADEOFF"}.issubset(gate_ids)



def test_functional_unit_parses_comma_decimal_amounts() -> None:
    fu = _extract_functional_unit("0,5 kg product", 1.0, "kg", "product")
    assert fu.amount == pytest.approx(0.5)
    assert fu.unit == "kg"

    fu_small = _extract_functional_unit("0,125 kg product", 1.0, "kg", "product")
    assert fu_small.amount == pytest.approx(0.125)


def test_b9_qa_sanity_warns_when_no_band_can_be_evaluated() -> None:
    diag = _minimal_diagram()
    session = AgentSession(
        session_id="s-b9-all-skip",
        data_mode="no_database",
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="kg", product="Product"),
    )
    pb = PlaybookSpec(
        id="all_skipped_pb",
        title="All skipped",
        sanity_bands=[
            SanityBand(category="unknown_category", unit="kg CO2e/kg", min=0.0, max=1.0, basis="unknown band"),
        ],
    )
    summary = qa.run_qa_gates(session, diag, playbook=pb, run_mc=False)
    sanity = next(g for g in summary.gates if g.id == "G-SANITY")
    assert sanity.status == "warn"
    assert "No reference sanity band could be evaluated." in sanity.message
    assert "No documented reference sanity band could be evaluated." in summary.reasons
    assert sanity.details["skipped"][0]["category"] == "unknown_category"


def test_b9_qa_gross_band_uses_matching_climate_method() -> None:
    from ecolens.data_io.library import load_methods
    from ecolens.engine import run_lca

    methods = load_methods()
    climate_method = methods["gwp100_ar6"]
    diag = _minimal_diagram()
    diag.project.method = "ef31_acidification"
    expected_gross = sum(
        b.impact for b in run_lca(diag, climate_method).contributions.by_box if b.impact > 0.0
    )
    session = AgentSession(
        session_id="s-b9-cross-method",
        data_mode="no_database",
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="kg", product="Product"),
    )
    pb = PlaybookSpec(
        id="cross_method_pb",
        title="Cross method gross",
        sanity_bands=[
            SanityBand(
                category="climate_change",
                unit="kg CO2e/kg",
                min=0.0,
                max=1e9,
                basis="gross positive contributions",
            ),
        ],
    )
    summary = qa.run_qa_gates(session, diag, playbook=pb, run_mc=False)
    sanity = next(g for g in summary.gates if g.id == "G-SANITY")
    assert sanity.status == "pass"
    assert sanity.details["per_unit"] == pytest.approx(expected_gross, rel=1e-6)


def test_semantic_stable_hash_matches_blake2b() -> None:
    import hashlib

    import numpy as np

    from ecolens.agent.semantic import _hash_text_vector, _stable_hash

    expected = int.from_bytes(hashlib.blake2b(b"w:steel", digest_size=8).digest(), "big")
    assert _stable_hash("w:steel") == expected
    vec = _hash_text_vector("steel production")
    assert np.array_equal(vec, _hash_text_vector("steel production"))
    assert float(np.linalg.norm(vec)) == pytest.approx(1.0, rel=1e-5)


def test_synthesized_structure_scales_mass_basis_for_tonne_fu() -> None:
    from ecolens.agent.loader import agent_default_value
    from ecolens.agent.schemas import ArchetypeSpec, PipelinePlan, PipelineStage
    from ecolens.agent.structure import _synthesize_from_plan

    arch = ArchetypeSpec(id="manufacturing_product", title="Manufacturing")
    session = AgentSession(
        session_id="s-structure-t",
        data_mode="no_database",
        prompt="",
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="t", product="Widget"),
    )
    plan = PipelinePlan(
        title="Widget",
        product_name="Widget",
        stages=[
            PipelineStage(
                id="pack_src",
                name="Packaging",
                node_type="source",
                stage="gate",
                default_flows=["packaging_input"],
            ),
            PipelineStage(id="core", name="Core", node_type="process", stage="gate"),
        ],
    )
    outcome = ResolutionOutcome(boundary_scope="cradle_to_gate", params={"PRIMARY_MATERIAL_MASS": 1.15})
    diag = _synthesize_from_plan(session, plan, arch, outcome)
    packaging = next(e for e in diag.edges if e.flow == "packaging_input")
    pkg_share = agent_default_value("structure_default", "PACKAGING_SHARE_OF_FEEDSTOCK", 0.05)
    assert packaging.amount == pytest.approx(pkg_share * 1.15 * 1000.0)

    waste_arch = ArchetypeSpec(id="waste_and_combustion", title="Waste")
    waste_session = AgentSession(
        session_id="s-structure-waste-t",
        data_mode="no_database",
        prompt="",
        functional_unit=FunctionalUnitDraft(amount=1.0, unit="t", product="Sludge"),
    )
    waste_plan = PipelinePlan(
        title="Sludge",
        product_name="Sludge",
        stages=[PipelineStage(id="core", name="Core", node_type="process", stage="gate")],
    )
    waste_outcome = ResolutionOutcome(
        boundary_scope="cradle_to_gate", params={"FOSSIL_CARBON_FRACTION": 0.5}
    )
    waste_diag = _synthesize_from_plan(waste_session, waste_plan, waste_arch, waste_outcome)
    co2 = next(e for e in waste_diag.edges if e.flow == "co2_fossil")
    assert co2.amount == pytest.approx(0.5 * (44.01 / 12.011) * 1000.0, rel=1e-6)

    fuel_outcome = ResolutionOutcome(
        boundary_scope="cradle_to_gate",
        params={"FUEL_CO2_PER_MJ": 0.05, "THERMAL_ENERGY_MJ_PER_KG": 4.0},
    )
    fuel_diag = _synthesize_from_plan(waste_session, waste_plan, waste_arch, fuel_outcome)
    fuel_co2 = next(e for e in fuel_diag.edges if e.flow == "co2_fossil")
    assert fuel_co2.amount == pytest.approx(0.05 * 4.0 * 1000.0)
