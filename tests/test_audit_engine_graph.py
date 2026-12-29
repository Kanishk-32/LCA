from __future__ import annotations

import pytest

from ecolens.engine import build_matrices, run_lca, run_montecarlo, run_sensitivity, solve_lca
from ecolens.graph.parser import parse_diagram
from ecolens.graph.validation import _find_cycles, validate_diagram
from ecolens.models import EdgeUncertainty, ImpactMethod, ProjectDiagram


def _gwp_method() -> ImpactMethod:
    return ImpactMethod(
        id="gwp100_ar6",
        name="IPCC AR6 GWP100",
        category="climate_change",
        unit="kg CO2e",
        factors={"co2_fossil": 1.0, "ch4_fossil": 29.8, "n2o": 273.0},
        factor_units={"co2_fossil": "kg", "ch4_fossil": "kg", "n2o": "kg"},
    )


def test_b1_downstream_diamond_accumulates_all_paths() -> None:
    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Diamond Downstream",
                "functional_unit": {"node": "prod", "amount": 100.0, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "mfg", "type": "process", "name": "Mfg", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Product", "stage": "gate"},
                {"id": "use_a", "type": "process", "name": "Use A", "stage": "use"},
                {"id": "use_b", "type": "process", "name": "Use B", "stage": "use"},
                {"id": "disp", "type": "process", "name": "Disposal", "stage": "use"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "mfg", "to": "prod", "flow": "item", "kind": "material", "amount": 100.0, "unit": "kg"},
                {"from": "prod", "to": "use_a", "flow": "item", "kind": "material", "amount": 60.0, "unit": "kg"},
                {"from": "prod", "to": "use_b", "flow": "item", "kind": "material", "amount": 40.0, "unit": "kg"},
                {"from": "use_a", "to": "disp", "flow": "used_item", "kind": "material", "amount": 60.0, "unit": "kg"},
                {"from": "use_b", "to": "disp", "flow": "used_item", "kind": "material", "amount": 40.0, "unit": "kg"},
                {"from": "disp", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 100.0, "unit": "kg"},
            ],
        }
    )
    mats = build_matrices(diagram, _gwp_method())
    sol = solve_lca(mats)
    f_map = dict(zip(mats.process_ids, mats.f.tolist()))
    assert f_map["disp"] == pytest.approx(100.0)
    assert sol.scaling_vector["use_a"] == pytest.approx(1.0)
    assert sol.scaling_vector["use_b"] == pytest.approx(1.0)
    assert sol.scaling_vector["disp"] == pytest.approx(1.0)
    assert sol.total_impact == pytest.approx(100.0)


def test_b1_downstream_asymmetric_diamond_and_forward_edge() -> None:
    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Asymmetric Diamond",
                "functional_unit": {"node": "prod", "amount": 100.0, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "mfg", "type": "process", "name": "Mfg", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Product", "stage": "gate"},
                {"id": "a", "type": "process", "name": "A", "stage": "use"},
                {"id": "x", "type": "process", "name": "X", "stage": "use"},
                {"id": "b", "type": "process", "name": "B", "stage": "use"},
                {"id": "d", "type": "process", "name": "D", "stage": "use"},
                {"id": "e", "type": "process", "name": "E", "stage": "use"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "mfg", "to": "prod", "flow": "item", "kind": "material", "amount": 100.0, "unit": "kg"},
                {"from": "prod", "to": "a", "flow": "item", "kind": "material", "amount": 60.0, "unit": "kg"},
                {"from": "prod", "to": "x", "flow": "item", "kind": "material", "amount": 40.0, "unit": "kg"},
                {"from": "x", "to": "b", "flow": "item", "kind": "material", "amount": 40.0, "unit": "kg"},
                {"from": "a", "to": "d", "flow": "item", "kind": "material", "amount": 60.0, "unit": "kg"},
                {"from": "b", "to": "d", "flow": "item", "kind": "material", "amount": 40.0, "unit": "kg"},
                {"from": "d", "to": "e", "flow": "item", "kind": "material", "amount": 100.0, "unit": "kg"},
                {"from": "e", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 50.0, "unit": "kg"},
            ],
        }
    )
    mats = build_matrices(diagram, _gwp_method())
    f_map = dict(zip(mats.process_ids, mats.f.tolist()))
    assert f_map["e"] == pytest.approx(100.0)
    sol = solve_lca(mats)
    assert sol.total_impact == pytest.approx(50.0)


def test_b1_downstream_cycle_terminates_cleanly() -> None:
    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Downstream Cycle",
                "functional_unit": {"node": "prod", "amount": 100.0, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "mfg", "type": "process", "name": "Mfg", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Product", "stage": "gate"},
                {"id": "a", "type": "process", "name": "A", "stage": "use"},
                {"id": "b", "type": "process", "name": "B", "stage": "use"},
                {"id": "d", "type": "process", "name": "D", "stage": "use"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "mfg", "to": "prod", "flow": "item", "kind": "material", "amount": 100.0, "unit": "kg"},
                {"from": "prod", "to": "a", "flow": "item", "kind": "material", "amount": 100.0, "unit": "kg"},
                {"from": "a", "to": "b", "flow": "item", "kind": "material", "amount": 80.0, "unit": "kg"},
                {"from": "b", "to": "a", "flow": "item", "kind": "material", "amount": 80.0, "unit": "kg"},
                {"from": "a", "to": "d", "flow": "item", "kind": "material", "amount": 20.0, "unit": "kg"},
                {"from": "d", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 20.0, "unit": "kg"},
            ],
        }
    )
    mats = build_matrices(diagram, _gwp_method())
    f_map = dict(zip(mats.process_ids, mats.f.tolist()))
    # Steady-state recycle balance: a sends 80% to b, b returns it to a, so the
    # 100 kg functional-unit demand circulates until it exits through d.
    assert f_map["d"] == pytest.approx(100.0)
    sol = solve_lca(mats)
    assert sol.scaling_vector["a"] == pytest.approx(5.0)
    assert sol.scaling_vector["b"] == pytest.approx(5.0)
    assert sol.scaling_vector["d"] == pytest.approx(5.0)
    assert sol.total_impact == pytest.approx(100.0)


def test_b2_montecarlo_default_sd_applies_per_edge() -> None:
    diag = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "MC Mixed",
                "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": [
                {"id": "plant", "type": "process", "name": "Plant"},
                {"id": "prod", "type": "product", "name": "Product"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "plant", "to": "prod", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "kg"},
                {
                    "from": "plant",
                    "to": "env",
                    "flow": "co2_fossil",
                    "kind": "emission",
                    "amount": 10.0,
                    "unit": "kg",
                    "uncertainty": {"distribution": "normal", "sd_pct": 0.0},
                },
                {"from": "plant", "to": "env", "flow": "ch4_fossil", "kind": "emission", "amount": 5.0, "unit": "kg"},
            ],
        }
    )
    # Explicit sd_pct=0 on co2_fossil must not disable default_sd_pct on ch4_fossil or urea.
    mc = run_montecarlo(diag, _gwp_method(), iterations=80, default_sd_pct=20.0, seed=42)
    assert mc.uncertain_edges == 3
    assert mc.std > 1.0

    # default_sd_pct=0.0 restricts sampling to edges with explicit uncertainty.
    diag.edges[1].uncertainty = EdgeUncertainty(distribution="normal", sd_pct=15.0)
    mc_zero_default = run_montecarlo(diag, _gwp_method(), iterations=80, default_sd_pct=0.0, seed=42)
    assert mc_zero_default.uncertain_edges == 1
    assert mc_zero_default.std > 0.5


def test_b3_find_cycles_iterative_handles_deep_chain_and_cycles() -> None:
    n = 3500
    nodes = [{"id": f"n{i}", "type": "process", "name": f"N{i}"} for i in range(n)] + [
        {"id": "prod", "type": "product", "name": "P"}
    ]
    edges = [
        {"from": f"n{i}", "to": f"n{i+1}", "flow": "x", "kind": "material", "amount": 1.0, "unit": "kg"}
        for i in range(n - 1)
    ]
    edges.append({"from": f"n{n-1}", "to": "prod", "flow": "x", "kind": "material", "amount": 1.0, "unit": "kg"})
    chain = ProjectDiagram.model_validate(
        {
            "project": {"name": "Deep Chain", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": "gwp100_ar6"},
            "nodes": nodes,
            "edges": edges,
        }
    )
    assert _find_cycles(parse_diagram(chain)) == []

    # Add a back-edge near the bottom to verify cycle detection still works on deep graphs.
    edges.append({"from": f"n{n-1}", "to": f"n{n-4}", "flow": "x", "kind": "material", "amount": 0.1, "unit": "kg"})
    cyclic = ProjectDiagram.model_validate(
        {
            "project": {"name": "Deep Cycle", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": "gwp100_ar6"},
            "nodes": nodes,
            "edges": edges,
        }
    )
    cycles = _find_cycles(parse_diagram(cyclic))
    assert len(cycles) == 1
    assert cycles[0] == [f"n{n-4}", f"n{n-3}", f"n{n-2}", f"n{n-1}", f"n{n-4}"]

    # Validate report emits cycle_detected info issue on a small cyclic diagram.
    small = ProjectDiagram.model_validate(
        {
            "project": {"name": "Small Cycle", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": "gwp100_ar6"},
            "nodes": [
                {"id": "a", "type": "process", "name": "A"},
                {"id": "b", "type": "process", "name": "B"},
                {"id": "prod", "type": "product", "name": "P"},
            ],
            "edges": [
                {"from": "a", "to": "b", "flow": "x", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "b", "to": "a", "flow": "x", "kind": "material", "amount": 0.5, "unit": "kg"},
                {"from": "b", "to": "prod", "flow": "x", "kind": "material", "amount": 1.0, "unit": "kg"},
            ],
        }
    )
    report = validate_diagram(small)
    assert any(issue.code == "cycle_detected" for issue in report.issues)


def test_b4_run_sensitivity_respects_max_sensitivity_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ECOLENS_SENSITIVITY_MAX_STEPS", "6")
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Sens", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": "gwp100_ar6"},
            "parameters": [{"name": "k", "value": 10.0, "min_value": 5.0, "max_value": 15.0}],
            "nodes": [
                {"id": "p", "type": "process", "name": "P"},
                {"id": "prod", "type": "product", "name": "Prod"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "p", "to": "prod", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "p", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 10.0, "unit": "kg", "formula": "k"},
            ],
        }
    )
    res = run_sensitivity(diag, _gwp_method(), steps=20)
    assert len(res.parameters[0].sweep) == 6


def test_climate_scopes_ignores_non_climate_default_method_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ECOLENS_DEFAULT_METHOD", "acid_test")
    acid = ImpactMethod(
        id="acid_test",
        name="Acidification Test",
        category="acidification",
        unit="mol H+ eq",
        factors={"so2": 1.0},
        factor_units={"so2": "kg"},
    )
    gwp = _gwp_method()
    diag = ProjectDiagram.model_validate(
        {
            "project": {"name": "Scopes", "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"}, "method": "acid_test"},
            "nodes": [
                {"id": "p", "type": "process", "name": "P"},
                {"id": "prod", "type": "product", "name": "Prod"},
                {"id": "env", "type": "environment", "name": "Env"},
            ],
            "edges": [
                {"from": "p", "to": "prod", "flow": "urea", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "p", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 10.0, "unit": "kg"},
                {"from": "p", "to": "env", "flow": "so2", "kind": "emission", "amount": 2.0, "unit": "kg"},
            ],
        }
    )
    res = run_lca(diag, acid, all_methods=[acid, gwp])
    assert res.climate_scopes is not None
    assert res.climate_scopes.method_id == "gwp100_ar6"
    assert res.climate_scopes.total_impact == pytest.approx(10.0)
