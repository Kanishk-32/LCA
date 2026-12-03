from __future__ import annotations

import pytest

from ecolens.engine import SolverError, build_matrices, run_lca, solve_lca
from ecolens.graph import apply_boundary_scope, validate_diagram
from ecolens.models import ImpactMethod, ProjectDiagram


def _gwp_method() -> ImpactMethod:
    return ImpactMethod(
        id="gwp100_ar6",
        name="IPCC AR6 GWP100",
        category="climate_change",
        unit="kg CO2e",
        factors={"co2_fossil": 1.0, "ch4_fossil": 29.8, "n2o": 273.0},
        factor_units={"co2_fossil": "kg", "ch4_fossil": "kg", "n2o": "kg"},
    )


def test_hand_solved_textbook_system() -> None:
    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Textbook 2-step",
                "functional_unit": {"node": "prod", "amount": 2.0, "unit": "t"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "power", "type": "source", "name": "Power"},
                {"id": "proc", "type": "process", "name": "Plant"},
                {"id": "prod", "type": "product", "name": "Product"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "power", "to": "proc", "flow": "electricity_grid", "kind": "energy", "amount": 100, "unit": "kWh"},
                {"from": "power", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 50, "unit": "kg"},
                {"from": "proc", "to": "prod", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "t"},
                {"from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 200, "unit": "kg"},
            ],
        }
    )
    res = run_lca(diagram, _gwp_method())
    assert res.solution.scaling_vector["proc"] == pytest.approx(2.0)
    assert res.solution.scaling_vector["power"] == pytest.approx(2.0)
    assert res.solution.total_impact == pytest.approx(500.0)
    assert res.impact_per_unit == pytest.approx(250.0)
    assert sum(b.impact for b in res.contributions.by_box) == pytest.approx(res.solution.total_impact)


def test_urea_recycle_loop_solves_accurately() -> None:
    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Urea Recycle Loop",
                "functional_unit": {"node": "granular_urea", "amount": 70, "unit": "t"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "reactor", "type": "process", "name": "Reactor"},
                {"id": "stripper", "type": "process", "name": "Stripper"},
                {"id": "condenser", "type": "process", "name": "Carbamate Condenser"},
                {"id": "hp_decomp", "type": "process", "name": "HP Decomposer"},
                {"id": "granular_urea", "type": "product", "name": "Granular Urea"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "reactor", "to": "stripper", "flow": "urea_melt", "kind": "material", "amount": 100, "unit": "t"},
                {"from": "stripper", "to": "hp_decomp", "flow": "urea_melt", "kind": "material", "amount": 70, "unit": "t"},
                {"from": "stripper", "to": "condenser", "flow": "nh3_recycle", "kind": "material", "amount": 30, "unit": "t"},
                {"from": "condenser", "to": "reactor", "flow": "carbamate", "kind": "material", "amount": 30, "unit": "t"},
                {"from": "hp_decomp", "to": "granular_urea", "flow": "urea", "kind": "material", "amount": 70, "unit": "t"},
                {"from": "reactor", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 700, "unit": "kg"},
            ],
        }
    )
    res = run_lca(diagram, _gwp_method())
    assert res.solution.scaling_vector["reactor"] == pytest.approx(1.0)
    assert res.solution.scaling_vector["stripper"] == pytest.approx(1.0)
    assert res.solution.scaling_vector["condenser"] == pytest.approx(1.0)
    assert res.solution.total_impact == pytest.approx(700.0)


def test_mixed_unit_multi_output_source_does_not_crash() -> None:
    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Mixed Utility Source",
                "functional_unit": {"node": "prod", "amount": 1, "unit": "t"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "utils", "type": "source", "name": "Utilities"},
                {"id": "plant", "type": "process", "name": "Plant"},
                {"id": "prod", "type": "product", "name": "Product"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "utils", "to": "plant", "flow": "electricity_grid", "kind": "energy", "amount": 200, "unit": "kWh"},
                {"from": "utils", "to": "plant", "flow": "steam_hp", "kind": "material", "amount": 2, "unit": "t"},
                {"from": "utils", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 400, "unit": "kg"},
                {"from": "plant", "to": "prod", "flow": "urea", "kind": "material", "amount": 1, "unit": "t"},
            ],
        }
    )
    res = run_lca(diagram, _gwp_method())
    assert res.solution.scaling_vector["utils"] == pytest.approx(1.0)
    assert res.solution.total_impact == pytest.approx(400.0)


def test_waste_treatment_and_use_phase_with_utilities_scale_correctly() -> None:
    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Cradle to Grave with Waste Treatment",
                "functional_unit": {"node": "prod", "amount": 100, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "grid", "type": "source", "name": "Grid", "stage": "cradle"},
                {"id": "mfg", "type": "process", "name": "Manufacturing", "stage": "gate"},
                {"id": "wwt", "type": "process", "name": "Wastewater Treatment", "stage": "grave"},
                {"id": "prod", "type": "product", "name": "Product", "stage": "gate"},
                {"id": "use", "type": "process", "name": "Use Phase", "stage": "use"},
                {"id": "grave", "type": "process", "name": "Disposal", "stage": "grave"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "grid", "to": "use", "flow": "electricity_grid", "kind": "energy", "amount": 50, "unit": "kWh"},
                {"from": "grid", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 25, "unit": "kg"},
                {"from": "mfg", "to": "prod", "flow": "urea", "kind": "material", "amount": 100, "unit": "kg"},
                {"from": "mfg", "to": "wwt", "flow": "wastewater", "kind": "material", "amount": 50, "unit": "kg"},
                {"from": "wwt", "to": "env", "flow": "ch4_fossil", "kind": "emission", "amount": 1, "unit": "kg"},
                {"from": "prod", "to": "use", "flow": "urea", "kind": "material", "amount": 100, "unit": "kg"},
                {"from": "use", "to": "grave", "flow": "solid_waste", "kind": "material", "amount": 20, "unit": "kg"},
                {"from": "grave", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 10, "unit": "kg"},
            ],
        }
    )
    res = run_lca(diagram, _gwp_method())
    assert res.solution.scaling_vector["mfg"] == pytest.approx(1.0)
    assert res.solution.scaling_vector["wwt"] == pytest.approx(1.0)
    assert res.solution.scaling_vector["use"] == pytest.approx(1.0)
    assert res.solution.scaling_vector["grave"] == pytest.approx(1.0)
    assert res.solution.scaling_vector["grid"] == pytest.approx(1.0)
    # 25 (grid) + 29.8 (wwt 1 kg CH4) + 10 (grave) = 64.8 kg CO2e
    assert res.solution.total_impact == pytest.approx(64.8)

    # Gate-to-gate scope removes cradle/use/grave cleanly
    gated = apply_boundary_scope(diagram, {"gate"})
    assert validate_diagram(gated).valid
    gated_res = run_lca(gated, _gwp_method())
    assert gated_res.solution.total_impact == pytest.approx(0.0)


def test_background_lci_calculates_automatically_for_source_without_explicit_emissions() -> None:
    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Auto Background Grid Calculation",
                "functional_unit": {"node": "prod", "amount": 1, "unit": "t"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "grid", "type": "source", "name": "Electricity Grid"},
                {"id": "plant", "type": "process", "name": "Plant"},
                {"id": "prod", "type": "product", "name": "Product"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "grid", "to": "plant", "flow": "electricity_grid", "kind": "energy", "amount": 1000, "unit": "kWh"},
                {"from": "plant", "to": "prod", "flow": "urea", "kind": "material", "amount": 1, "unit": "t"},
                {"from": "plant", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 100, "unit": "kg"},
            ],
        }
    )
    res_1x = run_lca(diagram, _gwp_method())
    # Grid has no explicit emission edge -> engine calculates 1 MWh * background LCI factors automatically.
    assert res_1x.solution.total_impact > 100.0
    grid_box_1x = next(b for b in res_1x.contributions.by_box if b.node_id == "grid")
    assert grid_box_1x.impact > 0.0

    # Doubling electricity input doubles the calculated grid impact proportionally.
    diagram_2x = diagram.model_copy(deep=True)
    diagram_2x.edges[0].amount = 2000.0
    res_2x = run_lca(diagram_2x, _gwp_method())
    grid_box_2x = next(b for b in res_2x.contributions.by_box if b.node_id == "grid")
    assert grid_box_2x.impact == pytest.approx(grid_box_1x.impact * 2.0)


def test_singular_cycle_raises_solver_error() -> None:
    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Closed Zero-Exit Cycle",
                "functional_unit": {"node": "prod", "amount": 1, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "a", "type": "process", "name": "A"},
                {"id": "b", "type": "process", "name": "B"},
                {"id": "c", "type": "process", "name": "C"},
                {"id": "prod", "type": "product", "name": "Product"},
            ],
            "edges": [
                {"from": "a", "to": "b", "flow": "x", "kind": "material", "amount": 10, "unit": "kg"},
                {"from": "b", "to": "a", "flow": "y", "kind": "material", "amount": 10, "unit": "kg"},
                {"from": "c", "to": "prod", "flow": "z", "kind": "material", "amount": 1, "unit": "kg"},
            ],
        }
    )
    matrices = build_matrices(diagram, _gwp_method())
    with pytest.raises(SolverError):
        solve_lca(matrices)
