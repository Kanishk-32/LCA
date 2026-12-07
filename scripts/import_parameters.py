#!/usr/bin/env python
"""Apply parameter values from a CSV/XLSX file to an EcoLens project JSON.

Examples
--------
Update parameters and write a new project file::

    python scripts/import_parameters.py params.csv project.json

Update in place and recalculate::

    python scripts/import_parameters.py params.xlsx project.json --in-place --calculate

The accepted columns are ``PARAMETER_NAME``/``NAME`` and ``VALUE`` plus optional
``UNIT``, ``MIN_VALUE``, ``MAX_VALUE``, and ``DESCRIPTION``. openLCA-style UUID
and scope columns are ignored, so the openLCA parameter workbook can be reused
with minimal editing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from ecolens.data_io.parameters import (
    ParameterImportError,
    apply_parameter_rows,
    read_parameter_rows,
)
from ecolens.data_io.project_schema import load_project_json, save_project_json


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parameter_file", type=Path, help="CSV, TSV, or XLSX parameter file")
    parser.add_argument("project", type=Path, help="EcoLens project JSON")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output project JSON (default: <project>.with-parameters.json)",
    )
    parser.add_argument("--in-place", action="store_true", help="Overwrite the input project JSON")
    parser.add_argument("--calculate", action="store_true", help="Run the LCA after applying parameters")
    parser.add_argument("--method", help="Override the project's LCIA method id")
    parser.add_argument("--grid-region", help="Override the project's grid region")
    parser.add_argument(
        "--results-json",
        type=Path,
        help="Write calculation results to this JSON file (implies --calculate)",
    )
    return parser


def _resolve_output(args: argparse.Namespace) -> Path:
    if args.in_place and args.output:
        raise SystemExit("Use either --in-place or --output, not both.")
    if args.in_place:
        return args.project
    if args.output:
        return args.output
    return args.project.with_name(f"{args.project.stem}.with-parameters.json")


def _calculate(diagram, method_override: str | None, grid_region_override: str | None):
    from ecolens.data_io import get_scope, load_grid_factors, load_methods
    from ecolens.data_io.grid import get_grid_region
    from ecolens.engine import MatrixBuildError, SolverError, run_lca
    from ecolens.graph import apply_boundary_scope, validate_diagram
    from ecolens.provenance import stamp_calculation

    scoped = diagram
    if diagram.project.scope:
        scope = get_scope(diagram.project.scope)
        scoped = apply_boundary_scope(diagram, set(scope.included_stages))

    methods = load_methods()
    method_id = method_override or scoped.project.method
    if method_id not in methods:
        available = ", ".join(sorted(methods)) or "none"
        raise SystemExit(f"Unknown method '{method_id}'. Available methods: {available}.")
    method = methods[method_id]

    report = validate_diagram(scoped, method=method)
    if not report.valid:
        print("Validation failed:", file=sys.stderr)
        for issue in report.issues:
            print(f"  [{issue.severity}] {issue.code}: {issue.message}", file=sys.stderr)
        raise SystemExit(1)

    region = grid_region_override or scoped.project.grid_region or get_grid_region()
    try:
        result = run_lca(scoped, method, all_methods=list(methods.values()), region=region)
    except (MatrixBuildError, SolverError) as exc:
        raise SystemExit(f"Calculation failed: {exc}") from exc

    grid_map = load_grid_factors()
    stamp = stamp_calculation(
        scoped,
        method,
        grid_region=region,
        grid_source=grid_map[region].source if region in grid_map else None,
    )
    return report, result, stamp


def _print_summary(result, stamp) -> None:
    print(f"Method: {result.solution.method_name} ({result.solution.method_id})")
    print(f"Total impact: {result.solution.total_impact:.6g} {result.solution.impact_unit}")
    print(f"Impact per unit: {result.impact_per_unit:.6g} {result.solution.impact_unit}/{result.functional_unit_unit}")
    print(f"Data version: {stamp.data_version}")
    print(f"Project hash: {stamp.project_hash[:12]}")

    if result.category_impacts:
        print("\nCategory impacts:")
        for category in result.category_impacts:
            print(
                f"  {category.category}: {category.total_impact:.6g} {category.impact_unit}"
            )

    if result.contributions.by_box:
        print("\nTop hotspots:")
        for box in sorted(result.contributions.by_box, key=lambda item: item.impact, reverse=True)[:10]:
            print(
                f"  {box.node_name}: {box.impact:.6g} "
                f"{result.solution.impact_unit} ({box.share_pct:.1f}%)"
            )


def _results_payload(result, stamp) -> dict:
    return {
        "stamp": stamp.model_dump(),
        "total_impact": result.solution.total_impact,
        "impact_unit": result.solution.impact_unit,
        "impact_per_unit": result.impact_per_unit,
        "functional_unit_amount": result.functional_unit_amount,
        "functional_unit_unit": result.functional_unit_unit,
        "category_impacts": [c.model_dump() for c in result.category_impacts],
        "inventory": result.solution.inventory,
        "inventory_units": result.solution.inventory_units,
        "hotspots": [b.model_dump() for b in result.contributions.by_box],
        "scaled_flows": [f.model_dump() for f in result.contributions.by_flow],
        "scopes": result.scope_breakdown.model_dump() if result.scope_breakdown else None,
    }


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        rows = read_parameter_rows(args.parameter_file)
    except (OSError, ParameterImportError) as exc:
        raise SystemExit(f"Could not read parameters: {exc}") from exc

    try:
        diagram = load_project_json(args.project)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Could not load project: {exc}") from exc

    existing = {p.name for p in diagram.parameters}
    updated = len(existing & {row.name for row in rows})
    added = len({row.name for row in rows} - existing)

    try:
        diagram, warnings = apply_parameter_rows(diagram, rows)
    except (ParameterImportError, ValueError) as exc:
        raise SystemExit(f"Could not apply parameters: {exc}") from exc

    output = _resolve_output(args)
    save_project_json(diagram, output)

    print(f"Read {len(rows)} parameter row(s): {updated} updated, {added} added.")
    for warning in warnings:
        print(f"Warning: {warning}", file=sys.stderr)
    print(f"Wrote {output}")

    if args.calculate or args.results_json:
        _, result, stamp = _calculate(diagram, args.method, args.grid_region)
        _print_summary(result, stamp)
        if args.results_json:
            args.results_json.write_text(
                json.dumps(_results_payload(result, stamp), indent=2) + "\n",
                encoding="utf-8",
            )
            print(f"Wrote results to {args.results_json}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
