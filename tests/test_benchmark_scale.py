"""R4-8: the scale benchmark harness itself agrees with the reference solvers.

The benchmark's numbers are only useful if its systems are correct, so these
tests check the system builder and the agreement at a size that runs in seconds.
The 5,000-process case is marked slow: it is the size the published table uses.
"""

from __future__ import annotations

import numpy as np
import pytest

from scripts.benchmark_scale import (
    build_seeded_system,
    benchmark_system,
    render_markdown,
    system_to_diagram,
)


def test_seeded_system_is_deterministic_and_well_formed() -> None:
    first = build_seeded_system(120, seed=7)
    second = build_seeded_system(120, seed=7)
    assert first["t_data"] == second["t_data"]
    assert first["t_rows"] == second["t_rows"]

    different = build_seeded_system(120, seed=8)
    assert different["t_data"] != first["t_data"]

    assert len(first["t_rows"]) == len(first["t_cols"]) == len(first["t_data"])
    # Every process has a +1 diagonal and at least the first has no upstream link.
    diagonal = {(r, c) for r, c, v in zip(first["t_rows"], first["t_cols"], first["t_data"]) if r == c}
    assert len(diagonal) == 120
    assert 0 < len(first["b_data"]) < 3 * 120
    assert first["f"][-1] == 1.0 and float(np.sum(first["f"])) == 1.0


def test_system_to_diagram_round_trips_the_structure() -> None:
    system = build_seeded_system(60, seed=11)
    diagram = system_to_diagram(system)
    process_nodes = [n for n in diagram.nodes if n.id.startswith("p_")]
    assert len(process_nodes) == 60
    assert {n.id for n in diagram.nodes} >= {"final_prod", "env"}
    assert diagram.edges, "the diagram must carry the technosphere and emission edges"
    assert diagram.project.functional_unit.node == "final_prod"


def test_benchmark_agrees_with_every_engine_at_a_small_size() -> None:
    row = benchmark_system(200, seed=2001)
    assert row.ecolens_value is not None
    assert row.numpy_value is not None
    assert row.max_rel_diff <= 1e-9, row.max_rel_diff
    assert row.passed
    assert row.ecolens_s is not None and row.ecolens_s >= 0.0


def test_rendered_table_names_every_size() -> None:
    rows = [benchmark_system(80, seed=81), benchmark_system(160, seed=161)]
    table = render_markdown(rows, max_dense=5000)
    assert "| 80 |" in table
    assert "| 160 |" in table
    assert "all engines agree" in table


@pytest.mark.slow
def test_benchmark_matches_the_reference_at_five_thousand_processes() -> None:
    row = benchmark_system(5_000, seed=500001, max_dense=5_000)
    assert row.passed, row.note
    assert row.max_rel_diff <= 1e-8
    assert row.ecolens_value is not None and row.ecolens_value > 0
