from __future__ import annotations

import csv
import io
import math
from pathlib import Path
import re
from typing import IO, Iterator, NoReturn, Optional
import xml.etree.ElementTree as ET
import xml.parsers.expat as expat
import zipfile

from pydantic import BaseModel, Field

from ecolens.config import default_method_id, default_scope_id, default_unit
from ecolens.models import Edge, Node, ProjectDiagram

MAX_XML_BYTES = 64 * 1024 * 1024  # 64 MiB per DOM-parsed XML document
MAX_ZIP_MEMBER_BYTES = 256 * 1024 * 1024  # 256 MiB per individual archive member
MAX_ZIP_TOTAL_BYTES = 1024 * 1024 * 1024  # 1 GiB cumulative uncompressed bytes read per archive
_ZIP_CHUNK_BYTES = 64 * 1024


def parse_locale_float(raw: str, *, decimal_comma: Optional[bool] = None) -> float:
    """Parse a numeric string supporting US (1,234.56) and EU (1.234,56) formats.

    When both ``,`` and ``.`` are present, the *last* separator is treated as
    the decimal mark and earlier occurrences of the other separator are stripped
    as thousands grouping. For single-comma values with exactly three trailing
    digits, ``decimal_comma`` disambiguates ``1,125`` as ``1.125`` (EU) versus
    ``1125`` (US); when omitted, a leading zero is treated as a decimal mark and
    all other values as thousands grouping.
    """
    text = raw.strip()
    if not text:
        raise ValueError("empty_number")

    if decimal_comma is True:
        if "," in text and "." in text:
            if text.rfind(",") > text.rfind("."):
                normalized = text.replace(".", "").replace(",", ".")
            else:
                normalized = text.replace(",", "")
        elif "," in text:
            if text.count(",") > 1 and re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+", text):
                normalized = text.replace(",", "")
            else:
                normalized = text.replace(",", ".")
        elif "." in text:
            if (
                int(text.split(".", 1)[0]) != 0
                and re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+", text)
            ):
                normalized = text.replace(".", "")
            else:
                normalized = text
        else:
            normalized = text
        return float(normalized)

    try:
        return float(text)
    except ValueError:
        pass
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            normalized = text.replace(".", "").replace(",", ".")
        else:
            normalized = text.replace(",", "")
    elif re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+", text):
        if decimal_comma is True and text.count(",") == 1:
            normalized = text.replace(",", ".")
        elif decimal_comma is True:
            normalized = text.replace(",", "")
        elif int(text.split(",", 1)[0]) == 0:
            # "0,125" / "-0,005" are decimal commas: a leading zero cannot be a thousands group.
            normalized = text.replace(",", ".", 1).replace(",", "")
        else:
            normalized = text.replace(",", "")
    elif re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+", text):
        normalized = text.replace(".", "")
    else:
        normalized = text.replace(",", ".")
    return float(normalized)


def _fix_expat_name(name: str) -> str:
    """Convert Expat ``uri}local`` names to ElementTree ``{uri}local`` format."""
    if "}" in name and not name.startswith("{"):
        return "{" + name
    return name


def _forbid_xml_dtd(*_args: object) -> NoReturn:
    raise ValueError("XML DTD/entity declarations are not allowed.")


def _new_safe_expat_parser() -> expat.XMLParserType:
    parser = expat.ParserCreate(None, "}")
    parser.buffer_text = True
    if hasattr(parser, "SetParamEntityParsing"):
        parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.StartDoctypeDeclHandler = _forbid_xml_dtd
    parser.EntityDeclHandler = _forbid_xml_dtd
    parser.NotationDeclHandler = _forbid_xml_dtd
    parser.ExternalEntityRefHandler = _forbid_xml_dtd
    return parser


def _track_read_bytes(
    nbytes: int,
    member_total: int,
    *,
    member_name: str,
    max_member_bytes: int,
    budget: Optional[list[int]],
    max_total_bytes: int,
) -> int:
    member_total += nbytes
    if member_total > max_member_bytes:
        raise ValueError(
            f"Archive member '{member_name}' exceeds the {max_member_bytes // (1024 * 1024)} MB uncompressed size limit."
        )
    if budget is not None:
        budget[0] += nbytes
        if budget[0] > max_total_bytes:
            raise ValueError(
                f"Archive exceeds the {max_total_bytes // (1024 * 1024)} MB total uncompressed size limit."
            )
    return member_total


def read_zip_member_bounded(
    archive: zipfile.ZipFile,
    name: str,
    *,
    max_member_bytes: int = MAX_ZIP_MEMBER_BYTES,
    budget: Optional[list[int]] = None,
    max_total_bytes: int = MAX_ZIP_TOTAL_BYTES,
) -> bytes:
    """Read one ZIP member with hard uncompressed-size caps (ignoring spoofed headers)."""
    info = archive.getinfo(name)
    if info.file_size > max_member_bytes:
        raise ValueError(
            f"Archive member '{name}' exceeds the {max_member_bytes // (1024 * 1024)} MB uncompressed size limit."
        )
    chunks: list[bytes] = []
    member_total = 0
    with archive.open(info, "r") as handle:
        while True:
            chunk = handle.read(_ZIP_CHUNK_BYTES)
            if not chunk:
                break
            member_total = _track_read_bytes(
                len(chunk),
                member_total,
                member_name=name,
                max_member_bytes=max_member_bytes,
                budget=budget,
                max_total_bytes=max_total_bytes,
            )
            chunks.append(chunk)
    return b"".join(chunks)


def safe_xml_fromstring(
    raw_xml: bytes,
    *,
    max_bytes: int = MAX_XML_BYTES,
) -> ET.Element:
    """Parse XML bytes into an ElementTree element without allowing DTD/entity expansion."""
    if len(raw_xml) > max_bytes:
        raise ValueError(
            f"XML payload exceeds the {max_bytes // (1024 * 1024)} MB size limit."
        )
    builder = ET.TreeBuilder()
    parser = _new_safe_expat_parser()

    def _start(tag: str, attrs: dict[str, str]) -> None:
        fixed_attrs = {_fix_expat_name(k): v for k, v in attrs.items()} if attrs else {}
        builder.start(_fix_expat_name(tag), fixed_attrs)

    def _end(tag: str) -> None:
        builder.end(_fix_expat_name(tag))

    parser.StartElementHandler = _start
    parser.EndElementHandler = _end
    parser.CharacterDataHandler = builder.data
    try:
        parser.Parse(raw_xml, True)
    except expat.ExpatError as exc:
        raise ET.ParseError(str(exc)) from exc
    return builder.close()


def safe_read_zip_xml(
    archive: zipfile.ZipFile,
    name: str,
    *,
    max_bytes: int = MAX_XML_BYTES,
    budget: Optional[list[int]] = None,
    max_total_bytes: int = MAX_ZIP_TOTAL_BYTES,
) -> ET.Element:
    """Read and safely parse one XML member inside a ZIP archive."""
    raw = read_zip_member_bounded(
        archive,
        name,
        max_member_bytes=max_bytes,
        budget=budget,
        max_total_bytes=max_total_bytes,
    )
    return safe_xml_fromstring(raw, max_bytes=max_bytes)


def safe_iter_xml_elements(
    stream: IO[bytes],
    target_local_tags: set[str] | frozenset[str],
    *,
    member_name: str = "xml_stream",
    max_bytes: int = MAX_ZIP_MEMBER_BYTES,
    budget: Optional[list[int]] = None,
    max_total_bytes: int = MAX_ZIP_TOTAL_BYTES,
) -> Iterator[ET.Element]:
    """Stream completed elements matching ``target_local_tags`` with DTD/size guards."""
    parser = _new_safe_expat_parser()
    # Stack entries: (element_or_none, local_tag, keep_subtree)
    stack: list[tuple[Optional[ET.Element], str, bool]] = []
    ready: list[ET.Element] = []
    depth_in_target = 0

    def _start(tag: str, attrs: dict[str, str]) -> None:
        nonlocal depth_in_target
        fixed_tag = _fix_expat_name(tag)
        local = fixed_tag.rsplit("}", 1)[-1]
        is_target = local in target_local_tags
        keep = depth_in_target > 0 or is_target
        if keep:
            fixed_attrs = {_fix_expat_name(k): v for k, v in attrs.items()} if attrs else {}
            el = ET.Element(fixed_tag, fixed_attrs)
            if depth_in_target > 0:
                parent = stack[-1][0]
                if parent is not None:
                    parent.append(el)
            stack.append((el, local, True))
        else:
            stack.append((None, local, False))
        if is_target:
            depth_in_target += 1

    def _data(text: str) -> None:
        if not stack or not text:
            return
        el = stack[-1][0]
        if el is None:
            return
        if len(el):
            last = el[-1]
            last.tail = (last.tail or "") + text
        else:
            el.text = (el.text or "") + text

    def _end(_tag: str) -> None:
        nonlocal depth_in_target
        el, local, kept = stack.pop()
        if local in target_local_tags:
            depth_in_target -= 1
            if kept and el is not None:
                ready.append(el)

    parser.StartElementHandler = _start
    parser.EndElementHandler = _end
    parser.CharacterDataHandler = _data

    member_total = 0
    try:
        while True:
            chunk = stream.read(_ZIP_CHUNK_BYTES)
            if not chunk:
                break
            member_total = _track_read_bytes(
                len(chunk),
                member_total,
                member_name=member_name,
                max_member_bytes=max_bytes,
                budget=budget,
                max_total_bytes=max_total_bytes,
            )
            parser.Parse(chunk, False)
            if ready:
                yield from ready
                ready.clear()
        parser.Parse(b"", True)
        if ready:
            yield from ready
            ready.clear()
    except expat.ExpatError as exc:
        raise ET.ParseError(str(exc)) from exc


class ImportedFlowRow(BaseModel):
    """Single parsed row from a plant activity CSV or XLSX sheet."""

    source_node: str
    target_node: str
    flow: str
    kind: str = "material"
    amount: float
    unit: str
    source: Optional[str] = None
    notes: Optional[str] = None
    matched_existing: bool = False


class ImportActivityResult(BaseModel):
    """Parsed rows and merged ProjectDiagram returned by POST /api/import."""

    filename: str
    rows_parsed: int
    updated_edges: int
    added_edges: int
    added_nodes: int
    warnings: list[str] = Field(default_factory=list)
    rows: list[ImportedFlowRow] = Field(default_factory=list)
    diagram: ProjectDiagram


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    return s or "node"


def _col_idx(ref: str) -> int:
    col = 0
    for ch in ref:
        if "A" <= ch <= "Z":
            col = col * 26 + (ord(ch) - ord("A") + 1)
        elif ch.isdigit():
            break
    return col - 1


def _parse_xlsx_rows(raw_bytes: bytes) -> list[dict[str, str]]:
    budget = [0]
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as z:
        names = z.namelist()
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = safe_read_zip_xml(z, "xl/sharedStrings.xml", budget=budget)
            for si in root:
                texts = [t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t"]
                shared.append("".join(texts))

        sheet_name = next((n for n in sorted(names) if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")), None)
        if not sheet_name:
            raise ValueError("XLSX archive has no worksheet XML.")

        sheet_root = safe_read_zip_xml(z, sheet_name, budget=budget)
        table: list[list[str]] = []
        for elem in sheet_root.iter():
            if not (elem.tag.endswith("}row") or elem.tag == "row"):
                continue
            row_vals: dict[int, str] = {}
            max_c = -1
            seq_idx = 0
            for c in elem:
                if not (c.tag.endswith("}c") or c.tag == "c"):
                    continue
                ref = c.attrib.get("r", "")
                idx = _col_idx(ref) if ref else seq_idx
                if idx < 0:
                    idx = seq_idx
                seq_idx = idx + 1
                ctype = c.attrib.get("t", "")
                val_str = ""
                for child in c:
                    if child.tag.endswith("}v") or child.tag == "v":
                        v = (child.text or "").strip()
                        if ctype == "s":
                            if not v:
                                val_str = ""
                            elif v.isdigit():
                                ss_idx = int(v)
                                val_str = shared[ss_idx] if 0 <= ss_idx < len(shared) else v
                            else:
                                val_str = v
                        else:
                            val_str = v
                        break
                    if child.tag.endswith("}is") or child.tag == "is":
                        val_str = "".join(t.text or "" for t in child.iter() if t.tag.endswith("}t") or t.tag == "t")
                        break
                row_vals[idx] = val_str.strip()
                if idx > max_c:
                    max_c = idx
            if max_c >= 0:
                table.append([row_vals.get(i, "") for i in range(max_c + 1)])

    if len(table) < 2:
        return []
    headers = [re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_") for h in table[0]]
    out: list[dict[str, str]] = []
    for row in table[1:]:
        if not any(cell.strip() for cell in row):
            continue
        out.append({headers[i]: (row[i] if i < len(row) else "").strip() for i in range(len(headers)) if headers[i]})
    return out


def _sniff_csv_dialect(text: str) -> csv.Dialect:
    try:
        return csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
    except csv.Error:
        return csv.excel


def _decimal_comma_hint(dialect: csv.Dialect) -> Optional[bool]:
    delimiter = getattr(dialect, "delimiter", ",")
    if delimiter == ";":
        return True
    if delimiter == ",":
        return False
    return None


def _parse_csv_rows(text: str) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), dialect=_sniff_csv_dialect(text))
    if not reader.fieldnames:
        return []
    out: list[dict[str, str]] = []
    for raw_row in reader:
        cleaned = {
            re.sub(r"[^a-z0-9]+", "_", str(k).strip().lower()).strip("_"): (str(v).strip() if v is not None else "")
            for k, v in raw_row.items()
            if k
        }
        if any(cleaned.values()):
            out.append(cleaned)
    return out


def _pick_field(row: dict[str, str], *keys: str) -> str:
    for k in keys:
        if k in row and row[k] != "":
            return row[k]
    return ""


def parse_tabular_activity_bytes(
    filename: str,
    raw_bytes: bytes,
    existing_diagram: Optional[ProjectDiagram] = None,
) -> ImportActivityResult:
    """Parse CSV or XLSX plant activity tables and merge or create an EcoLens ProjectDiagram."""
    low_name = filename.lower()
    decimal_comma: Optional[bool] = None
    if low_name.endswith((".xlsx", ".xlsm")):
        raw_rows = _parse_xlsx_rows(raw_bytes)
    else:
        csv_text = raw_bytes.decode("utf-8", errors="replace")
        dialect = _sniff_csv_dialect(csv_text)
        raw_rows = _parse_csv_rows(csv_text)
        decimal_comma = _decimal_comma_hint(dialect)

    if not raw_rows:
        raise ValueError("No data rows found in uploaded file.")

    base = existing_diagram.model_copy(deep=True) if existing_diagram is not None else None
    if base is None:
        base = ProjectDiagram.model_validate(
            {
                "project": {
                    "name": Path(filename).stem or filename,
                    "functional_unit": {"node": "final_product", "amount": 1.0, "unit": default_unit()},
                    "method": default_method_id(),
                    "scope": default_scope_id(),
                    "description": f"Imported from {filename}",
                },
                "nodes": [],
                "edges": [],
            }
        )

    nodes_by_id = {n.id: n for n in base.nodes}
    nodes_by_name = {n.name.lower(): n for n in base.nodes}

    warnings: list[str] = []
    parsed_rows: list[ImportedFlowRow] = []
    updated_edges = 0
    added_edges = 0
    added_nodes = 0

    def ensure_node(
        name_or_id: str,
        idx_hint: int,
        forced_type: Optional[str] = None,
        stage_hint: Optional[str] = None,
    ) -> str:
        nonlocal added_nodes
        raw = name_or_id.strip()
        if raw in nodes_by_id:
            return raw
        if raw.lower() in nodes_by_name:
            return nodes_by_name[raw.lower()].id
        nid = _slug(raw)
        if nid in nodes_by_id:
            suffix = 2
            while f"{nid}_{suffix}" in nodes_by_id:
                suffix += 1
            nid = f"{nid}_{suffix}"
        low = raw.lower()
        if forced_type:
            ntype = forced_type
        elif "env" in low or "emission" in low or "atmosphere" in low:
            ntype = "environment"
        elif "product" in low:
            ntype = "product"
        elif "supply" in low or "grid" in low or "source" in low:
            ntype = "source"
        elif "transport" in low or "truck" in low or "ship" in low or "rail" in low:
            ntype = "transport"
        else:
            ntype = "process"
        valid_stage = stage_hint if stage_hint in {"cradle", "gate", "use", "grave"} else None
        new_node = Node(
            id=nid,
            type=ntype,
            name=raw,
            x=120.0 + (idx_hint % 4) * 240.0,
            y=120.0 + (idx_hint // 4) * 110.0,
            stage=valid_stage or ("cradle" if ntype == "source" else "grave" if ntype == "waste" else "gate"),
            data_quality="site_specific",
        )
        base.nodes.append(new_node)
        nodes_by_id[nid] = new_node
        nodes_by_name[raw.lower()] = new_node
        added_nodes += 1
        return nid

    default_gate_step = next(
        (
            _pick_field(r, "step_name", "process", "step", "activity")
            for r in raw_rows
            if _pick_field(r, "step_name", "process", "step", "activity")
            and _pick_field(r, "stage", "lifecycle_stage").lower() == "gate"
        ),
        None,
    ) or next(
        (
            _pick_field(r, "step_name", "process", "step", "activity")
            for r in raw_rows
            if _pick_field(r, "step_name", "process", "step", "activity")
            and _pick_field(r, "direction", "io", "in_out").lower() in {"out", "output", "produced"}
        ),
        "Core Process",
    )

    for r_i, row in enumerate(raw_rows, start=1):
        flow = _pick_field(row, "flow", "flow_id", "material", "item", "stream")
        amt_str = _pick_field(row, "amount", "quantity", "qty", "value")
        unit = _pick_field(row, "unit", "uom") or "kg"
        step_name = _pick_field(row, "step_name", "process", "step", "activity")
        direction = _pick_field(row, "direction", "io", "in_out").lower()
        stage_hint = _pick_field(row, "stage", "lifecycle_stage").lower()
        src = _pick_field(row, "from", "source_node", "supplier", "step_from")
        dst = _pick_field(row, "to", "target_node", "target", "consumer", "step_to")
        kind = (_pick_field(row, "kind", "flow_kind", "type") or "material").lower()
        has_explicit_from = bool(src)
        if not src and not step_name and not direction and dst:
            src = _pick_field(row, "source")
        src_forced_type: Optional[str] = None
        dst_forced_type: Optional[str] = None
        src_stage: Optional[str] = None
        dst_stage: Optional[str] = None
        if not src and not dst and step_name and direction:
            if direction in {"in", "input", "consumed"}:
                if kind == "emission":
                    warnings.append(f"Row {r_i}: skipped emission input row on '{step_name}'.")
                    continue
                if stage_hint == "cradle":
                    src = step_name
                    src_forced_type = "source"
                    src_stage = "cradle"
                    dst = default_gate_step
                    dst_forced_type = "process"
                    dst_stage = "gate"
                else:
                    src = f"{flow} supply"
                    src_forced_type = "source"
                    src_stage = "cradle"
                    dst = step_name
                    dst_forced_type = "process"
                    dst_stage = stage_hint or "gate"
            elif direction in {"out", "output", "produced"}:
                src = step_name
                src_forced_type = "process"
                src_stage = stage_hint or "gate"
                if kind == "emission":
                    dst = "Environment"
                    dst_forced_type = "environment"
                    dst_stage = "gate"
                else:
                    dst = "Final Product"
                    dst_forced_type = "product"
                    dst_stage = stage_hint or "gate"
        ref = _pick_field(row, "source_ref", "reference", "citation", "data_source") or (
            _pick_field(row, "source") if (has_explicit_from or bool(step_name)) else ""
        ) or filename
        raw_dt = _pick_field(row, "data_type", "data_quality").lower()
        data_type = raw_dt if raw_dt in {"measured", "calculated", "estimated", "generic"} else None
        notes = _pick_field(row, "notes", "comment", "remarks") or None

        if kind not in {"material", "energy", "emission"}:
            kind = "emission" if "env" in dst.lower() else ("energy" if unit.lower() in {"kwh", "mwh", "mj", "gj"} else "material")

        if not flow or not amt_str:
            warnings.append(f"Row {r_i}: skipped because flow or amount is missing.")
            continue
        try:
            amt = parse_locale_float(amt_str, decimal_comma=decimal_comma)
            if not math.isfinite(amt) or amt < 0:
                raise ValueError("negative_or_non_finite")
        except ValueError:
            warnings.append(f"Row {r_i}: invalid numeric amount '{amt_str}'.")
            continue

        # Try matching existing edge when existing_diagram was supplied
        matched_idx: Optional[int] = None
        for idx, edge in enumerate(base.edges):
            flow_match = edge.flow.lower() == _slug(flow) or edge.flow.lower() == flow.lower()
            src_match = not src or edge.source_node.lower() == src.lower() or (
                edge.source_node in nodes_by_id and nodes_by_id[edge.source_node].name.lower() == src.lower()
            )
            dst_match = not dst or edge.target_node.lower() == dst.lower() or (
                edge.target_node in nodes_by_id and nodes_by_id[edge.target_node].name.lower() == dst.lower()
            )
            if flow_match and src_match and dst_match:
                matched_idx = idx
                break

        if matched_idx is not None:
            existing_edge = base.edges[matched_idx]
            base.edges[matched_idx] = existing_edge.model_copy(
                update={
                    "amount": amt,
                    "formula": None,
                    "unit": unit,
                    "source": ref,
                    "notes": notes or existing_edge.notes,
                }
            )
            updated_edges += 1
            parsed_rows.append(
                ImportedFlowRow(
                    source_node=existing_edge.source_node,
                    target_node=existing_edge.target_node,
                    flow=existing_edge.flow,
                    kind=existing_edge.kind,
                    amount=amt,
                    unit=unit,
                    source=ref,
                    notes=notes,
                    matched_existing=True,
                )
            )
        else:
            if not src or not dst:
                warnings.append(f"Row {r_i}: flow '{flow}' did not match an existing edge and lacks 'from'/'to' columns.")
                continue
            src_id = ensure_node(src, len(base.nodes), forced_type=src_forced_type, stage_hint=src_stage)
            dst_id = ensure_node(dst, len(base.nodes), forced_type=dst_forced_type, stage_hint=dst_stage)
            flow_id = _slug(flow)
            new_edge = Edge.model_validate(
                {
                    "from": src_id,
                    "to": dst_id,
                    "flow": flow_id,
                    "kind": kind,
                    "amount": amt,
                    "unit": unit,
                    "source": ref,
                    "data_type": data_type,
                    "notes": notes,
                }
            )
            base.edges.append(new_edge)
            added_edges += 1
            parsed_rows.append(
                ImportedFlowRow(
                    source_node=src_id,
                    target_node=dst_id,
                    flow=flow_id,
                    kind=kind,
                    amount=amt,
                    unit=unit,
                    source=ref,
                    notes=notes,
                    matched_existing=False,
                )
            )

    if existing_diagram is None and not parsed_rows:
        raise ValueError(
            "Could not map any rows into flow edges. Include 'from'/'to' columns (or 'step_name'/'direction') alongside 'flow' and 'amount'."
        )

    # Set sensible functional unit if created from scratch
    if existing_diagram is None and base.nodes:
        prod = next((n for n in base.nodes if n.type == "product"), base.nodes[-1])
        first_in = next((e for e in base.edges if e.target_node == prod.id), None)
        base.project.functional_unit.node = prod.id
        if first_in is not None:
            if first_in.amount > 0:
                base.project.functional_unit.amount = first_in.amount
            else:
                base.project.functional_unit.amount = 1.0
                warnings.append(
                    "No functional-unit amount was found in the import; defaulted to 1.0."
                )
            base.project.functional_unit.unit = first_in.unit

    return ImportActivityResult(
        filename=filename,
        rows_parsed=len(parsed_rows),
        updated_edges=updated_edges,
        added_edges=added_edges,
        added_nodes=added_nodes,
        warnings=warnings,
        rows=parsed_rows,
        diagram=base,
    )
