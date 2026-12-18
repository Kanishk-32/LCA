"""Compare user-filled openLCA 2.x results CSV against EcoLens & closed-form values.

Reads a CSV matching the schema written by `scripts/export_for_openlca.py`
(`expected_results.csv`), validates each non-blank `openlca_value` against both
`closed_form_value` and `ecolens_value` within `tolerance`, and reports `PENDING`
without failing when `openlca_value` cells have not yet been populated (unless
`--strict` is passed).

Usage:
    python scripts/compare_openlca_results.py [--csv paper/openlca_exports/expected_results.csv] [--strict]
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class OpenLcaComparisonRow:
    case_id: str
    case: str
    ecolens_value: float
    closed_form_value: float
    brightway_value: Optional[float]
    openlca_value: Optional[float]
    rel_diff: Optional[float]
    tolerance: float
    status: str  # "PASS" | "FAIL" | "PENDING"


def compare_openlca_csv(csv_path: Path) -> list[OpenLcaComparisonRow]:
    """Load an expected/filled openLCA benchmark CSV and evaluate pass/fail status per case."""
    results: list[OpenLcaComparisonRow] = []
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for raw in reader:
            case_id = (raw.get("case_id") or "").strip()
            case_name = (raw.get("case") or case_id).strip()
            eco = float(raw["ecolens_value"])
            ref = float(raw["closed_form_value"])
            bw_raw = (raw.get("brightway_value") or "").strip()
            bw = float(bw_raw) if bw_raw else None
            tol = float(raw.get("tolerance") or 1e-6)
            olca_raw = (raw.get("openlca_value") or "").strip()

            if not olca_raw:
                results.append(
                    OpenLcaComparisonRow(
                        case_id=case_id,
                        case=case_name,
                        ecolens_value=eco,
                        closed_form_value=ref,
                        brightway_value=bw,
                        openlca_value=None,
                        rel_diff=None,
                        tolerance=tol,
                        status="PENDING",
                    )
                )
                continue

            olca = float(olca_raw)
            rel_ref = abs(olca - ref) / max(abs(ref), 1e-12)
            rel_eco = abs(olca - eco) / max(abs(eco), 1e-12)
            rel = max(rel_ref, rel_eco)
            status = "PASS" if rel <= tol else "FAIL"
            results.append(
                OpenLcaComparisonRow(
                    case_id=case_id,
                    case=case_name,
                    ecolens_value=eco,
                    closed_form_value=ref,
                    brightway_value=bw,
                    openlca_value=olca,
                    rel_diff=rel,
                    tolerance=tol,
                    status=status,
                )
            )
    return results


def format_comparison_table(rows: list[OpenLcaComparisonRow]) -> str:
    """Format openLCA comparison results as a Markdown table."""
    lines = [
        "| Case | EcoLens | Closed Form | Brightway | openLCA | RelDiff | Tolerance | Status |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        bw_s = f"{r.brightway_value:.6g}" if r.brightway_value is not None else ""
        olca_s = f"{r.openlca_value:.6g}" if r.openlca_value is not None else ""
        rel_s = f"{r.rel_diff:.2e}" if r.rel_diff is not None else ""
        lines.append(
            f"| {r.case} | {r.ecolens_value:.6g} | {r.closed_form_value:.6g} | {bw_s} | {olca_s} | {rel_s} | {r.tolerance:.1e} | {r.status} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Compare openLCA 2.x benchmark results against EcoLens.")
    parser.add_argument(
        "--csv",
        type=Path,
        default=_ROOT / "paper" / "openlca_exports" / "expected_results.csv",
        help="Path to expected_results.csv with filled openlca_value column",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail if any openlca_value row is still PENDING (blank)",
    )
    args = parser.parse_args(argv)
    rows = compare_openlca_csv(args.csv)
    print(format_comparison_table(rows), end="")

    has_fail = any(r.status == "FAIL" for r in rows)
    has_pending = any(r.status == "PENDING" for r in rows)
    if has_fail or (args.strict and has_pending):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
