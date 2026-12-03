from __future__ import annotations

import pytest

from ecolens.data_io import get_scope, get_template, load_methods
from ecolens.engine import run_lca
from ecolens.graph import apply_boundary_scope, validate_diagram
from ecolens.scenarios import compare_scenarios


def test_urea_cradle_to_grave_scope_1_2_3_and_all_boundary_scopes() -> None:
    tmpl = get_template("urea_cradle_to_grave").diagram
    methods = load_methods()
    gwp = methods["gwp100_ar6"]

    res = run_lca(tmpl, gwp, list(methods.values()))
    sb = res.scope_breakdown
    assert sb is not None
    assert sb.scope_1_impact + sb.scope_2_impact + sb.scope_3_impact == pytest.approx(
        res.solution.total_impact
    )
    assert sb.scope_1_impact == pytest.approx(900.0)
    assert sb.scope_2_impact > 0.0
    assert sb.scope_3_upstream_impact > 0.0
    assert sb.scope_3_downstream_impact > 2600.0
    # Field use phase dominates cradle-to-grave GWP (~70%+).
    assert sb.scope_3_downstream_impact / res.solution.total_impact > 0.65

    # Every lifecycle scope including 'grave' and 'gate_to_grave' works cleanly.
    for scope_id in ("cradle_to_gate", "gate_to_gate", "gate_to_grave", "cradle_to_grave", "grave"):
        scoped = apply_boundary_scope(tmpl, set(get_scope(scope_id).included_stages))
        report = validate_diagram(scoped, method=gwp)
        assert report.valid, f"{scope_id} failed validation: {report.errors}"
        scoped_res = run_lca(scoped, gwp, list(methods.values()))
        assert scoped_res.solution.total_impact > 0.0


def test_granular_urea_scope_1_2_3_classification() -> None:
    tmpl = get_template("granular_urea_boundaries").diagram
    methods = load_methods()
    res = run_lca(tmpl, methods["gwp100_ar6"], list(methods.values()))
    sb = res.scope_breakdown
    assert sb is not None
    assert sb.scope_1_impact + sb.scope_2_impact + sb.scope_3_impact == pytest.approx(
        res.solution.total_impact
    )
    # Scope 1: direct foreground plant (~38.5%), Scope 2: electricity + steam (~42.0%), Scope 3: upstream (~19.5%)
    assert sb.scope_1_share_pct == pytest.approx(38.5, abs=0.5)
    assert sb.scope_2_share_pct == pytest.approx(42.0, abs=0.5)
    assert sb.scope_3_share_pct == pytest.approx(19.5, abs=0.5)


def test_non_climate_method_still_provides_climate_scopes_and_override_works() -> None:
    tmpl = get_template("urea_cradle_to_grave").diagram
    methods = load_methods()
    ap = methods["acidification_cml"]

    res = run_lca(tmpl, ap, list(methods.values()))
    assert res.scope_breakdown is not None
    assert res.scope_breakdown.impact_unit == "kg SO2e"
    assert res.climate_scopes is not None
    assert res.climate_scopes.impact_unit == "kg CO2e"
    assert res.climate_scopes.scope_1_impact == pytest.approx(900.0)

    # Explicit ghg_scope override moves electricity grid to Scope 1 (e.g. captive onsite power)
    overridden = tmpl.model_copy(deep=True)
    grid_node = next(n for n in overridden.nodes if n.id == "grid")
    grid_node.ghg_scope = "scope_1"
    res_ov = run_lca(overridden, methods["gwp100_ar6"], list(methods.values()))
    assert res_ov.scope_breakdown is not None
    assert res_ov.scope_breakdown.scope_2_impact == pytest.approx(0.0)
    assert res_ov.scope_breakdown.scope_1_impact > 900.0


def test_scenario_compare_reports_scope_deltas() -> None:
    base = get_template("urea_cradle_to_grave").diagram
    alt = base.model_copy(deep=True)
    # Cut ammonia direct CO2 by 70% (blue ammonia CCS)
    for edge in alt.edges:
        if edge.source_node == "ammonia_plant" and edge.flow == "co2_fossil":
            edge.amount *= 0.3
    method = load_methods()["gwp100_ar6"]
    cmp = compare_scenarios(base, alt, method)
    s1_delta = next(d for d in cmp.scope_deltas if d.scope == "scope_1")
    s2_delta = next(d for d in cmp.scope_deltas if d.scope == "scope_2")
    assert s1_delta.delta_impact == pytest.approx(-720.0 * 0.7)
    assert s2_delta.delta_impact == pytest.approx(0.0)


def test_empty_scope_produces_clear_validation_error() -> None:
    bakery = get_template("bakery").diagram
    grave_only = apply_boundary_scope(bakery, set(get_scope("grave").included_stages))
    report = validate_diagram(grave_only)
    assert not report.valid
    assert any(issue.code == "no_steps_in_scope" for issue in report.errors)
