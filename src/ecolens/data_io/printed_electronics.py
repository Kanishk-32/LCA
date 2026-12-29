"""Read the open IAPP printed-electronics LCA workbooks and export openLCA JSON-LD.

The upstream repository (``teu-mei-iapp/LCA-Database``) stores one process per
worksheet with a simple layout:

    General Information        Sources
    <process title>
    <description / reference flow>
    Inputs
    Flow | Amount | Unit | Information
    ...
    Outputs
    Flow | Amount | Unit | Information
    ...

Each workbook groups related processes (materials, machines, substrates, or
fabrication systems). This module parses that layout and writes a minimal
openLCA JSON-LD ``.zip`` that EcoLens can index with ``DatabaseStore``.

The upstream data is not redistributed here: point the CLI at a local clone.
"""

from __future__ import annotations

import json
import math
import re
import uuid
import zipfile
from pathlib import Path
from typing import Iterable, Optional

from pydantic import BaseModel, Field

from ecolens.data_io.importers import parse_locale_float, safe_read_zip_xml

_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_JSONLD_CONTEXT = "https://greendelta.github.io/olca-schema/json-ld/context.jsonld"
_NAMESPACE = uuid.UUID("6f1f0f9a-6f6a-5b1e-9a5e-2f0b7c9d4a11")

_ELEMENTARY_HINTS = (
    "carbon dioxide",
    "co2",
    "methane",
    "nitrous",
    "nitrogen oxides",
    "sulfur dioxide",
    "sulphur dioxide",
    "carbon monoxide",
    "particulate",
    "emission",
    "waste heat",
    "voc",
)


class InventoryFlow(BaseModel):
    """One input or output flow read from a worksheet."""

    name: str
    amount: float
    unit: str
    information: str = ""


class InventoryProcess(BaseModel):
    """One process (worksheet) from an IAPP workbook."""

    name: str
    category: str
    description: str = ""
    sources: list[str] = Field(default_factory=list)
    inputs: list[InventoryFlow] = Field(default_factory=list)
    outputs: list[InventoryFlow] = Field(default_factory=list)
    workbook: str = ""
    sheet: str = ""


class WorkbookError(ValueError):
    """Raised when a workbook does not follow the expected layout."""


def _column_index(reference: str) -> int:
    match = re.match(r"([A-Z]+)", reference or "A1")
    index = 0
    for char in (match.group(1) if match else "A"):
        index = index * 26 + (ord(char) - 64)
    return index - 1


def _shared_strings(archive: zipfile.ZipFile, budget: list[int]) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = safe_read_zip_xml(archive, "xl/sharedStrings.xml", budget=budget)
    return [
        "".join(node.text or "" for node in item.iter() if node.tag.endswith("}t") or node.tag == "t")
        for item in root
    ]


def _sheet_paths(archive: zipfile.ZipFile, budget: list[int]) -> list[tuple[str, str]]:
    wb_root = safe_read_zip_xml(archive, "xl/workbook.xml", budget=budget)
    rel_root = safe_read_zip_xml(archive, "xl/_rels/workbook.xml.rels", budget=budget)
    targets = {
        rel.attrib["Id"]: rel.attrib["Target"]
        for rel in rel_root
        if "Id" in rel.attrib and "Target" in rel.attrib
    }
    sheets: list[tuple[str, str]] = []
    for elem in wb_root.iter():
        if not (elem.tag.endswith("}sheet") or elem.tag == "sheet"):
            continue
        name = elem.attrib.get("name", "")
        rid = ""
        for key, val in elem.attrib.items():
            if key == "r:id" or key.endswith("}id"):
                rid = val
                break
        if not name or not rid:
            continue
        target = targets.get(rid, "")
        if target.startswith("/"):
            path = target.lstrip("/")
        elif target.startswith("xl/"):
            path = target
        else:
            path = f"xl/{target}"
        if path in archive.namelist():
            sheets.append((name, path))
    return sheets


def _rows(archive: zipfile.ZipFile, path: str, shared: list[str], budget: list[int]) -> list[dict[int, str]]:
    root = safe_read_zip_xml(archive, path, budget=budget)
    rows: list[dict[int, str]] = []
    for row in root.iter():
        if not (row.tag.endswith("}row") or row.tag == "row"):
            continue
        values: dict[int, str] = {}
        seq_idx = 0
        for cell in row:
            if not (cell.tag.endswith("}c") or cell.tag == "c"):
                continue
            ref = cell.attrib.get("r", "")
            index = _column_index(ref) if ref else seq_idx
            if index < 0:
                index = seq_idx
            seq_idx = index + 1
            kind = cell.attrib.get("t")
            value = next((ch for ch in cell if ch.tag.endswith("}v") or ch.tag == "v"), None)
            inline = next((ch for ch in cell if ch.tag.endswith("}is") or ch.tag == "is"), None)
            if kind == "s" and value is not None:
                raw_v = (value.text or "").strip()
                if raw_v and raw_v.isdigit():
                    si = int(raw_v)
                    text = shared[si] if 0 <= si < len(shared) else raw_v
                else:
                    text = ""
            elif inline is not None:
                text = "".join(node.text or "" for node in inline.iter() if node.tag.endswith("}t") or node.tag == "t")
            elif value is not None:
                text = value.text or ""
            else:
                text = ""
            text = text.strip()
            if text:
                values[index] = text
        rows.append(values)
    return rows


def _parse_amount(raw: str) -> Optional[float]:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        value = parse_locale_float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _flow_from_row(row: dict[int, str]) -> Optional[InventoryFlow]:
    name = (row.get(0) or "").strip().lstrip("*").strip()
    if not name or name.lower() == "flow":
        return None
    amount = _parse_amount(row.get(1) or "")
    unit = (row.get(2) or "").strip()
    if amount is None or not unit:
        return None
    return InventoryFlow(
        name=name,
        amount=amount,
        unit=unit,
        information=(row.get(3) or "").strip(),
    )


def _split_sections(rows: list[dict[int, str]]) -> tuple[list[InventoryFlow], list[InventoryFlow]]:
    inputs: list[InventoryFlow] = []
    outputs: list[InventoryFlow] = []
    section: Optional[str] = None
    for row in rows:
        label = (row.get(0) or "").strip().lower()
        if label in {"inputs", "input"}:
            section = "inputs"
            continue
        if label in {"outputs", "output"}:
            section = "outputs"
            continue
        if label in {"general information", "flow"} or not label:
            continue
        if section is None:
            continue
        flow = _flow_from_row(row)
        if flow is None:
            continue
        (inputs if section == "inputs" else outputs).append(flow)
    return inputs, outputs


def _process_from_sheet(
    sheet_name: str,
    rows: list[dict[int, str]],
    workbook_name: str,
    category: str,
) -> Optional[InventoryProcess]:
    inputs, outputs = _split_sections(rows)
    if not inputs and not outputs:
        return None

    title = ""
    description_parts: list[str] = []
    sources: list[str] = []
    for row in rows:
        label = (row.get(0) or "").strip()
        if label.lower() == "general information":
            continue
        if label.lower() in {"inputs", "input", "outputs", "output", "flow"}:
            break
        if label:
            if not title:
                title = label
            elif label not in description_parts:
                description_parts.append(label)
        for column in sorted(row):
            if column >= 3 and (row[column] or "").startswith("http"):
                if row[column] not in sources:
                    sources.append(row[column])

    return InventoryProcess(
        name=title or sheet_name.strip(),
        category=category,
        description=" ".join(description_parts),
        sources=sources,
        inputs=inputs,
        outputs=outputs,
        workbook=workbook_name,
        sheet=sheet_name.strip(),
    )


def read_workbook(path: Path) -> list[InventoryProcess]:
    """Read every process worksheet in one IAPP ``.xlsx`` workbook."""
    path = Path(path)
    if path.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise WorkbookError(f"Unsupported workbook '{path.name}'. Use .xlsx or .xlsm.")
    category = path.stem.replace("_", " ")
    budget = [0]
    with zipfile.ZipFile(path) as archive:
        shared = _shared_strings(archive, budget)
        processes: list[InventoryProcess] = []
        for sheet_name, sheet_path in _sheet_paths(archive, budget):
            process = _process_from_sheet(
                sheet_name,
                _rows(archive, sheet_path, shared, budget),
                workbook_name=path.name,
                category=category,
            )
            if process is not None:
                processes.append(process)
    return processes


def read_directory(root: Path) -> list[InventoryProcess]:
    """Read every ``.xlsx``/``.xlsm`` workbook under ``root`` (recursively)."""
    root = Path(root)
    processes: list[InventoryProcess] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name.startswith("~$"):
            continue
        if path.suffix.lower() not in {".xlsx", ".xlsm"}:
            continue
        processes.extend(read_workbook(path))
    return processes


def _flow_type(flow: InventoryFlow, is_output: bool) -> str:
    if not is_output:
        return "PRODUCT_FLOW"
    low = flow.name.lower()
    return "ELEMENTARY_FLOW" if any(hint in low for hint in _ELEMENTARY_HINTS) else "PRODUCT_FLOW"


def _flow_id(flow: InventoryFlow, flow_type: str) -> str:
    key = f"ecolens:iapp-flow:{flow_type}:{flow.name.lower()}"
    return str(uuid.uuid5(_NAMESPACE, key))


def _process_id(process: InventoryProcess) -> str:
    key = f"ecolens:iapp-process:{process.workbook}:{process.sheet}:{process.name}"
    return str(uuid.uuid5(_NAMESPACE, key))


def _reference_output(process: InventoryProcess) -> Optional[InventoryFlow]:
    for flow in process.outputs:
        if _flow_type(flow, is_output=True) == "PRODUCT_FLOW":
            return flow
    return None


def _jsonld_flow(flow: InventoryFlow, flow_type: str) -> dict:
    return {
        "@id": _flow_id(flow, flow_type),
        "@type": "Flow",
        "name": flow.name,
        "category": "Elementary flows" if flow_type == "ELEMENTARY_FLOW" else "Technosphere flows",
        "flowType": flow_type,
        "refUnit": flow.unit,
        "isInfrastructureFlow": False,
    }


def _jsonld_process(process: InventoryProcess) -> dict:
    reference = _reference_output(process)
    exchanges: list[dict] = []
    for flow in process.inputs:
        flow_type = _flow_type(flow, is_output=False)
        exchanges.append(
            {
                "isInput": True,
                "amount": flow.amount,
                "unit": {"name": flow.unit},
                "flow": {
                    "@id": _flow_id(flow, flow_type),
                    "name": flow.name,
                    "flowType": flow_type,
                    "refUnit": flow.unit,
                },
            }
        )
    for flow in process.outputs:
        flow_type = _flow_type(flow, is_output=True)
        is_reference = reference is flow
        exchanges.append(
            {
                "isInput": False,
                "isQuantitativeReference": is_reference,
                "amount": flow.amount,
                "unit": {"name": flow.unit},
                "flow": {
                    "@id": _flow_id(flow, flow_type),
                    "name": flow.name,
                    "flowType": flow_type,
                    "refUnit": flow.unit,
                },
            }
        )

    return {
        "@id": _process_id(process),
        "@type": "Process",
        "name": process.name,
        "category": process.category,
        "description": process.description,
        "location": {"@id": "", "name": "GLO"},
        "exchanges": exchanges,
    }


def _unique_flows(processes: Iterable[InventoryProcess]) -> dict[str, dict]:
    flows: dict[str, dict] = {}
    for process in processes:
        for flow, is_output in [(f, False) for f in process.inputs] + [(f, True) for f in process.outputs]:
            flow_type = _flow_type(flow, is_output=is_output)
            flows[_flow_id(flow, flow_type)] = _jsonld_flow(flow, flow_type)
    return flows


def write_jsonld(
    processes: list[InventoryProcess],
    output_zip: Path,
    database_name: str = "IAPP Printed Electronics LCA Database",
) -> Path:
    """Write processes as an openLCA JSON-LD ``.zip`` for EcoLens indexing."""
    if not processes:
        raise WorkbookError("No processes to export.")
    output_zip = Path(output_zip)
    output_zip.parent.mkdir(parents=True, exist_ok=True)

    flows = _unique_flows(processes)
    units = sorted({flow.unit for p in processes for flow in [*p.inputs, *p.outputs]})

    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "openlca.json",
            json.dumps(
                {
                    "@context": _JSONLD_CONTEXT,
                    "@type": "Database",
                    "version": "2.0.0",
                    "name": database_name,
                    "description": "Converted from the IAPP printed-electronics LCA workbooks.",
                },
                indent=2,
            ),
        )
        archive.writestr(
            "unit_groups/units.json",
            json.dumps(
                {
                    "@type": "UnitGroup",
                    "name": "Units of measurement",
                    "units": [{"name": unit} for unit in units],
                },
                indent=2,
            ),
        )
        for flow_id, payload in flows.items():
            archive.writestr(f"flows/{flow_id}.json", json.dumps(payload, indent=2))
        for process in processes:
            archive.writestr(
                f"processes/{_process_id(process)}.json",
                json.dumps(_jsonld_process(process), indent=2),
            )
    return output_zip


def summarize(processes: list[InventoryProcess]) -> dict[str, int]:
    """Return counts useful for a CLI report."""
    return {
        "processes": len(processes),
        "inputs": sum(len(p.inputs) for p in processes),
        "outputs": sum(len(p.outputs) for p in processes),
        "elementary_outputs": sum(
            1
            for p in processes
            for flow in p.outputs
            if _flow_type(flow, is_output=True) == "ELEMENTARY_FLOW"
        ),
        "workbooks": len({p.workbook for p in processes}),
    }
