"""Parse One Click LCA process/link exports into EcoLens-friendly catalogues.

The export is a headerless, semicolon-delimited table with 23 columns. The
meaningful columns are:

0. exchange UUID
1. technosphere reference ``<process_uuid>_<flow_uuid>`` or an elementary label
2. amount (usually ``1.0``)
3. name (technosphere rows start with ``Process:``)
4. category path (elementary flows only)
5. geography (technosphere rows only)

It is a catalogue of links, not a quantitative inventory: every amount is
``1.0``. The converter extracts unique processes, unique elementary flows, and
the full link table so they can be matched against EcoLens databases.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional

from pydantic import BaseModel


class OneClickLcaRow(BaseModel):
    """One parsed link row from a One Click LCA export."""

    exchange_uuid: str
    kind: str  # "technosphere" | "elementary"
    amount: float = 1.0
    name: str
    process_uuid: Optional[str] = None
    process_name: Optional[str] = None
    flow_uuid: Optional[str] = None
    flow_name: Optional[str] = None
    category: Optional[str] = None
    geography: Optional[str] = None
    label: Optional[str] = None


class OneClickLcaSummary(BaseModel):
    """Counts for the three generated catalogues."""

    rows: int
    technosphere_links: int
    elementary_flows: int
    unique_processes: int
    unique_flows: int


def _parse_amount(raw: str) -> float:
    text = (raw or "").strip()
    if not text:
        return 1.0
    try:
        return float(text)
    except ValueError:
        return 1.0


def _split_technosphere_name(name: str) -> tuple[str, Optional[str]]:
    body = name
    if body.lower().startswith("process:"):
        body = body[len("process:") :].strip()
    parts = [part.strip() for part in body.split(" | ")]
    process_name = parts[0] if parts else body
    flow_name = parts[1] if len(parts) > 1 else None
    return process_name, flow_name


def _split_technosphere_ref(ref: str) -> tuple[Optional[str], Optional[str]]:
    if "_" not in ref:
        return None, None
    process_uuid, flow_uuid = ref.split("_", 1)
    return process_uuid or None, flow_uuid or None


def read_oneclicklca_export(path: Path) -> list[OneClickLcaRow]:
    """Read a One Click LCA CSV export into structured rows."""
    rows: list[OneClickLcaRow] = []
    with path.open("r", encoding="utf-8-sig", newline="", errors="replace") as handle:
        reader = csv.reader(handle, delimiter=";")
        for idx, raw in enumerate(reader, start=1):
            if not raw or not any(cell.strip() for cell in raw):
                continue
            # Skip an optional header row.
            if idx == 1 and raw[0].strip().lower() in {"uuid", "exchange_uuid", "id"}:
                continue
            if len(raw) < 4:
                continue

            exchange_uuid = raw[0].strip()
            ref = raw[1].strip()
            amount = _parse_amount(raw[2])
            name = raw[3].strip()
            category = raw[4].strip() if len(raw) > 4 else ""
            geography = raw[5].strip() if len(raw) > 5 else ""

            if category:
                rows.append(
                    OneClickLcaRow(
                        exchange_uuid=exchange_uuid,
                        kind="elementary",
                        amount=amount,
                        name=name,
                        flow_name=name,
                        category=category,
                        label=ref,
                    )
                )
                continue

            if name.lower().startswith("process:") or "_" in ref:
                process_uuid, flow_uuid = _split_technosphere_ref(ref)
                process_name, flow_name = _split_technosphere_name(name)
                rows.append(
                    OneClickLcaRow(
                        exchange_uuid=exchange_uuid,
                        kind="technosphere",
                        amount=amount,
                        name=name,
                        process_uuid=process_uuid,
                        process_name=process_name,
                        flow_uuid=flow_uuid,
                        flow_name=flow_name,
                        geography=geography or None,
                    )
                )
    return rows


def summarize(rows: list[OneClickLcaRow]) -> OneClickLcaSummary:
    tech = [r for r in rows if r.kind == "technosphere"]
    elem = [r for r in rows if r.kind == "elementary"]
    processes = {(r.process_uuid, r.process_name, r.geography) for r in tech if r.process_uuid}
    flows = {(r.flow_uuid, r.flow_name, r.category) for r in rows if r.flow_name}
    return OneClickLcaSummary(
        rows=len(rows),
        technosphere_links=len(tech),
        elementary_flows=len(elem),
        unique_processes=len(processes),
        unique_flows=len(flows),
    )


def write_catalogues(rows: list[OneClickLcaRow], output_dir: Path) -> dict[str, Path]:
    """Write ``processes.csv``, ``flows.csv``, and ``links.csv``; return their paths."""
    output_dir.mkdir(parents=True, exist_ok=True)

    processes_path = output_dir / "processes.csv"
    process_counts: dict[tuple[str, str, str], int] = {}
    for row in rows:
        if row.kind != "technosphere" or not row.process_uuid:
            continue
        key = (row.process_uuid, row.process_name or "", row.geography or "")
        process_counts[key] = process_counts.get(key, 0) + 1
    with processes_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["process_uuid", "process_name", "geography", "link_count"])
        for (uuid, name, geo), count in sorted(process_counts.items()):
            writer.writerow([uuid, name, geo, count])

    flows_path = output_dir / "flows.csv"
    flow_rows: dict[tuple[str, str, str], None] = {}
    for row in rows:
        if not row.flow_name:
            continue
        key = (row.flow_uuid or "", row.flow_name, row.category or "")
        flow_rows[key] = None
    with flows_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["flow_uuid", "flow_name", "category"])
        for (uuid, name, category) in sorted(flow_rows):
            writer.writerow([uuid, name, category])

    links_path = output_dir / "links.csv"
    with links_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "exchange_uuid",
                "kind",
                "process_uuid",
                "process_name",
                "flow_uuid",
                "flow_name",
                "category",
                "geography",
                "amount",
                "label",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    row.exchange_uuid,
                    row.kind,
                    row.process_uuid or "",
                    row.process_name or "",
                    row.flow_uuid or "",
                    row.flow_name or "",
                    row.category or "",
                    row.geography or "",
                    row.amount,
                    row.label or "",
                ]
            )

    return {
        "processes": processes_path,
        "flows": flows_path,
        "links": links_path,
    }
