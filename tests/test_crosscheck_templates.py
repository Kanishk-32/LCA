from __future__ import annotations

import pytest

from scripts.crosscheck_templates import (
    benchmark_random_system,
    run_template_crosschecks,
)


def test_all_shipped_templates_match_brightway() -> None:
    rows = run_template_crosschecks(tol=1e-9)
    assert len(rows) == 6
    failed = [(r.template_id, r.max_rel_diff) for r in rows if not r.passed]
    assert not failed, f"Template Brightway cross-check failed: {failed}"


def test_seeded_random_30_process_system_matches_brightway() -> None:
    row = benchmark_random_system(n_processes=30, seed=3001, tol=1e-9)
    assert row.passed, f"N=30 failed: rel_diff={row.rel_diff}"


@pytest.mark.slow
def test_seeded_random_1000_process_system_matches_brightway() -> None:
    row = benchmark_random_system(n_processes=1000, seed=100001, tol=1e-9)
    assert row.passed, f"N=1000 failed: rel_diff={row.rel_diff}"
