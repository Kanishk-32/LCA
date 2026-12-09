#!/usr/bin/env python
"""Convert a One Click LCA export into EcoLens-friendly CSV catalogues.

Examples
--------
    python scripts/import_oneclicklca.py OneClickLCA_Export.csv -o data/external/oneclicklca

Writes ``processes.csv``, ``flows.csv``, and ``links.csv`` and prints a summary.
The export is a link catalogue (every amount is 1.0), so it is intended for
matching process/flow names and UUIDs against EcoLens databases, not for
quantitative calculation.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from ecolens.data_io.oneclicklca import (
    read_oneclicklca_export,
    summarize,
    write_catalogues,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("export", type=Path, help="One Click LCA semicolon CSV export")
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        help="Directory for processes.csv, flows.csv, links.csv (default: alongside the export)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if not args.export.exists():
        raise SystemExit(f"Export not found: {args.export}")

    rows = read_oneclicklca_export(args.export)
    if not rows:
        raise SystemExit(f"No rows parsed from {args.export}")

    summary = summarize(rows)
    output_dir = args.output_dir or args.export.with_suffix("").with_name(
        f"{args.export.stem}_catalogues"
    )
    paths = write_catalogues(rows, output_dir)

    print(f"Rows: {summary.rows}")
    print(f"Technosphere links: {summary.technosphere_links}")
    print(f"Elementary flows: {summary.elementary_flows}")
    print(f"Unique processes: {summary.unique_processes}")
    print(f"Unique flows: {summary.unique_flows}")
    for name, path in paths.items():
        print(f"Wrote {name}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
