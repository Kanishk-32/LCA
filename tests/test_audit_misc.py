from __future__ import annotations

import pytest
from pydantic import ValidationError

from ecolens.data_io.library import load_methods
from ecolens.engine import run_lca
from ecolens.explain import explain_diagram, report_missing_factors
from ecolens.models import EdgeUncertainty, ParameterDef, ProjectDiagram
from ecolens.scenarios import compare_scenarios
from ecolens.units import IncompatibleUnitsError, convert_gas_volume


def test_convert_gas_volume_converts_to_target_unit() -> None:
    expected_m3 = 293.15 / 273.15
    assert convert_gas_volume(1.0, "Nm3", "m3", temperature_c=20.0) == pytest.approx(expected_m3)
    assert convert_gas_volume(1.0, "Nm3", "L", temperature_c=20.0) == pytest.approx(
        expected_m3 * 1000.0
    )
    assert convert_gas_volume(1.0, "m3", "L", temperature_c=20.0) == pytest.approx(1000.0)
    assert convert_gas_volume(1.0, "Nm3", "ft3", temperature_c=20.0) == pytest.approx(
        expected_m3 * 35.31466672148859, rel=1e-6
    )
    assert convert_gas_volume(1.0, "Nm3", "Nm3", temperature_c=50.0) == pytest.approx(1.0)
    assert convert_gas_volume(1.0, "Nm3", "scm", temperature_c=50.0) == pytest.approx(1.0)

    actual_l = convert_gas_volume(
        2.5, "Nm3", "L", temperature_c=25.0, pressure_pa=200000.0
    )
    assert convert_gas_volume(
        actual_l, "L", "Nm3", temperature_c=25.0, pressure_pa=200000.0
    ) == pytest.approx(2.5)

    with pytest.raises(IncompatibleUnitsError):
        convert_gas_volume(1.0, "Nm3", "kg", temperature_c=20.0)


def test_explain_diagram_expands_sub_diagrams_before_resolving_parameters() -> None:
    diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Sub-diagram parameter trace",
                "method": "gwp100_ar6",
                "functional_unit": {"node": "main", "amount": 1.0, "unit": "item"},
            },
            "nodes": [
                {
                    "id": "upstream",
                    "type": "source",
                    "name": "Upstream",
                    "stage": "cradle",
                    "sub_diagram": {
                        "parameters": [{"name": "sub_co2", "value": 2.5}],
                        "nodes": [
                            {"id": "s1", "type": "process", "name": "Sub Step"},
                            {"id": "env", "type": "environment", "name": "Env"},
                        ],
                        "edges": [
                            {
                                "from": "s1",
                                "to": "env",
                                "flow": "co2_fossil",
                                "kind": "emission",
                                "amount": 1.0,
                                "formula": "sub_co2",
                                "unit": "kg",
                            }
                        ],
                    },
                },
                {"id": "main", "type": "process", "name": "Main", "stage": "gate"},
                {"id": "env", "type": "environment", "name": "Env", "stage": "gate"},
            ],
            "edges": [
                {
                    "from": "upstream",
                    "to": "main",
                    "flow": "part",
                    "kind": "material",
                    "amount": 1.0,
                    "unit": "item",
                },
                {
                    "from": "main",
                    "to": "env",
                    "flow": "co2_fossil",
                    "kind": "emission",
                    "amount": 1.0,
                    "formula": "sub_co2 * 2",
                    "unit": "kg",
                },
            ],
        }
    )
    method = load_methods()["gwp100_ar6"]

    lca_res = run_lca(diagram, method)
    explain_res = explain_diagram(diagram, method)
    missing_res = report_missing_factors(diagram, method)

    assert explain_res.total_impact == pytest.approx(lca_res.solution.total_impact)
    assert explain_res.total_impact == pytest.approx(7.5)
    assert missing_res.missing_count == 0


def _minimal_diagram(edges: list[dict]) -> ProjectDiagram:
    return ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Compare test",
                "method": "gwp100_ar6",
                "functional_unit": {"node": "proc", "amount": 1.0, "unit": "item"},
            },
            "nodes": [
                {
                    "id": "proc",
                    "type": "process",
                    "name": "Process",
                    "stage": "gate",
                    "reference_amount": 1.0,
                    "reference_unit": "item",
                },
                {"id": "env", "type": "environment", "name": "Env", "stage": "gate"},
            ],
            "edges": edges,
        }
    )


def test_compare_scenarios_change_summary_parallel_and_added_removed_edges() -> None:
    method = load_methods()["gwp100_ar6"]
    base = _minimal_diagram(
        [
            {"from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 10.0, "unit": "kg"},
            {"from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 5.0, "unit": "kg"},
            {"from": "proc", "to": "env", "flow": "ch4_fossil", "kind": "emission", "amount": 2.0, "unit": "kg"},
        ]
    )
    alt = _minimal_diagram(
        [
            {"from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 20.0, "unit": "kg"},
            {"from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 5.0, "unit": "kg"},
            {"from": "proc", "to": "env", "flow": "n2o", "kind": "emission", "amount": 0.5, "unit": "kg"},
        ]
    )
    summary = compare_scenarios(base, alt, method).change_summary
    assert "Flow 'co2_fossil': 10 kg -> 20 kg" in summary
    assert "Flow added: 'n2o' (0.5 kg)" in summary
    assert "Flow removed: 'ch4_fossil' (2 kg)" in summary


def test_compare_scenarios_change_summary_reordered_parallel_edges_with_ids() -> None:
    method = load_methods()["gwp100_ar6"]
    base = _minimal_diagram(
        [
            {"id": "e1", "from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 10.0, "unit": "kg"},
            {"id": "e2", "from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 5.0, "unit": "kg"},
        ]
    )
    alt = _minimal_diagram(
        [
            {"id": "e2", "from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 5.0, "unit": "kg"},
            {"id": "e1", "from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 12.0, "unit": "kg"},
        ]
    )
    summary = compare_scenarios(base, alt, method).change_summary
    assert summary == ["Flow 'co2_fossil': 10 kg -> 12 kg"]


def test_compare_scenarios_distinct_explicit_ids_report_removed_and_added() -> None:
    method = load_methods()["gwp100_ar6"]
    base = _minimal_diagram(
        [{"id": "old", "from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 10.0, "unit": "kg"}]
    )
    alt = _minimal_diagram(
        [{"id": "new", "from": "proc", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 10.0, "unit": "kg"}]
    )
    summary = compare_scenarios(base, alt, method).change_summary
    assert "Flow removed: 'co2_fossil' (10 kg)" in summary
    assert "Flow added: 'co2_fossil' (10 kg)" in summary


def test_parameter_and_uncertainty_bound_validators() -> None:
    with pytest.raises(ValidationError, match="min_value"):
        ParameterDef(name="x", value=5.0, min_value=10.0, max_value=1.0)

    # Out-of-range value stays allowed (importers warn rather than fail).
    out_of_range = ParameterDef(name="x", value=99.0, min_value=0.0, max_value=10.0)
    assert out_of_range.value == 99.0

    # Equal bounds stay allowed.
    equal_param = ParameterDef(name="x", value=5.0, min_value=5.0, max_value=5.0)
    assert equal_param.min_value == equal_param.max_value == 5.0

    with pytest.raises(ValidationError, match="min_amount"):
        EdgeUncertainty(distribution="uniform", min_amount=10.0, max_amount=1.0)

    equal_unc = EdgeUncertainty(distribution="triangular", min_amount=2.0, max_amount=2.0)
    assert equal_unc.min_amount == equal_unc.max_amount == 2.0

    one_sided = EdgeUncertainty(distribution="lognormal", min_amount=1.0, max_amount=None)
    assert one_sided.min_amount == 1.0
