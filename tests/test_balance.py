from __future__ import annotations

from ecolens.data_io import get_template
from ecolens.graph import parse_diagram, validate_diagram


def test_bakery_and_packaging_mass_balances_pass() -> None:
    for template_id in ("bakery", "packaging"):
        diagram = get_template(template_id).diagram
        report = validate_diagram(diagram)
        assert report.valid
        assert not [i for i in report.warnings if i.code == "mass_balance_mismatch"], (
            f"Unexpected mass balance warning in {template_id}: {report.warnings}"
        )


def test_cooling_water_excluded_from_chemical_mass_balance() -> None:
    diagram = get_template("granular_urea_boundaries").diagram
    parsed = parse_diagram(diagram)
    report = validate_diagram(diagram)
    assert report.valid
    ammonia_bal = next(b for b in report.balances if b.node_id == "ammonia_plant")
    assert ammonia_bal.mass_in_kg < 1e10
    assert any("cooling utility" in item for item in ammonia_bal.skipped_flows)
    assert parsed.technosphere_nodes
