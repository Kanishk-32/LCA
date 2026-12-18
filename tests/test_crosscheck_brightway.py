from __future__ import annotations

from scripts.crosscheck_brightway import run_crosscheck_suite


def test_crosscheck_brightway_and_reference_suite() -> None:
    rows = run_crosscheck_suite()
    assert len(rows) >= 8
    failed = [row.case for row in rows if not row.passed]
    assert not failed, f"Cross-check tolerance failed for: {failed}"
