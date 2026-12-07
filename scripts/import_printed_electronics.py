#!/usr/bin/env python
"""Convert IAPP printed-electronics LCA workbooks into an openLCA JSON-LD zip.

Example
-------
    git clone https://github.com/teu-mei-iapp/LCA-Database.git data/external/LCA-Database
    python scripts/import_printed_electronics.py data/external/LCA-Database \\
        -o data/databases/iapp_printed_electronics.zip

Drop the resulting ``.zip`` into ``data/databases/`` (or pass it to the output
path above) and run ``make db-status``. EcoLens indexes it like any other
openLCA JSON-LD database.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from ecolens.data_io.printed_electronics import (
    WorkbookError,
    read_directory,
    summarize,
    write_jsonld,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "source",
        type=Path,
        help="LCA-Database directory or a single .xlsx workbook",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("data/databases/iapp_printed_electronics.zip"),
        help="Output openLCA JSON-LD .zip (default: data/databases/iapp_printed_electronics.zip)",
    )
    parser.add_argument(
        "--name",
        default="IAPP Printed Electronics LCA Database",
        help="Database name stored in openlca.json",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if not args.source.exists():
        raise SystemExit(f"Source not found: {args.source}")

    try:
        if args.source.is_dir():
            processes = read_directory(args.source)
        else:
            from ecolens.data_io.printed_electronics import read_workbook

            processes = read_workbook(args.source)
    except (OSError, WorkbookError) as exc:
        raise SystemExit(f"Could not read workbooks: {exc}") from exc

    if not processes:
        raise SystemExit("No processes found. Check the workbook layout.")

    summary = summarize(processes)
    try:
        output = write_jsonld(processes, args.output, database_name=args.name)
    except WorkbookError as exc:
        raise SystemExit(str(exc)) from exc

    print(f"Workbooks: {summary['workbooks']}")
    print(f"Processes: {summary['processes']}")
    print(f"Inputs: {summary['inputs']}")
    print(f"Outputs: {summary['outputs']}")
    print(f"Elementary outputs: {summary['elementary_outputs']}")
    print(f"Wrote {output}")
    print("Next: run `make db-status` to index it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
