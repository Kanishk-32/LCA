from __future__ import annotations

import io
from pathlib import Path
import zipfile

from ecolens.data_io.importers import (
    read_zip_member_bounded,
    safe_iter_xml_elements,
    safe_read_zip_xml,
)


def _column_index(reference: str) -> int:
    index = 0
    for ch in reference or "":
        if "A" <= ch.upper() <= "Z":
            index = index * 26 + (ord(ch.upper()) - 64)
        else:
            break
    return max(0, index - 1)


def parse_bafu_lcia_results_zip(zip_path: Path) -> dict[tuple[str, str], dict[str, float]]:
    """Parse BAFU-2026 LCIA Results xlsx inside a zip into {(product_name, unit): {metric: value}}."""
    if not zip_path.exists():
        return {}

    budget = [0]
    with zipfile.ZipFile(zip_path) as outer:
        xlsx_entries = [n for n in outer.namelist() if n.endswith(".xlsx")]
        if not xlsx_entries:
            return {}
        xlsx_bytes = read_zip_member_bounded(outer, xlsx_entries[0], budget=budget)

    results: dict[tuple[str, str], dict[str, float]] = {}
    inner_budget = [0]
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as xz:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in xz.namelist():
            sroot = safe_read_zip_xml(xz, "xl/sharedStrings.xml", budget=inner_budget)
            for si in sroot.findall("{*}si"):
                shared_strings.append(
                    "".join(t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t")
                )

        if "xl/worksheets/sheet2.xml" not in xz.namelist():
            return {}

        headers: list[str] = []
        row_idx = 0
        with xz.open("xl/worksheets/sheet2.xml") as sf:
            for elem in safe_iter_xml_elements(
                sf,
                {"row"},
                member_name="xl/worksheets/sheet2.xml",
                budget=inner_budget,
            ):
                row_idx += 1
                row_cells: dict[int, str] = {}
                seq_idx = 0
                for c in elem.findall("{*}c"):
                    ref = c.attrib.get("r", "")
                    col_idx = _column_index(ref) if ref else seq_idx
                    if ref == "":
                        col_idx = seq_idx
                    seq_idx = col_idx + 1
                    t = c.attrib.get("t")
                    v = c.find("{*}v")
                    is_el = c.find("{*}is")
                    if v is not None and v.text is not None:
                        if t == "s":
                            raw_idx = v.text.strip()
                            idx = int(raw_idx) if raw_idx.isdigit() else -1
                            value = shared_strings[idx] if 0 <= idx < len(shared_strings) else ""
                        else:
                            value = v.text
                    elif is_el is not None:
                        value = "".join(
                            x.text or "" for x in is_el.iter() if x.tag.endswith("}t") or x.tag == "t"
                        )
                    else:
                        value = ""
                    row_cells[col_idx] = value
                row_vals = (
                    [row_cells.get(i, "") for i in range(max(row_cells) + 1)]
                    if row_cells
                    else []
                )

                elem.clear()
                if row_idx == 2:
                    headers = row_vals
                    continue
                if row_idx <= 2 or not row_vals:
                    continue

                product_label = row_vals[0].strip() if len(row_vals) > 0 else ""
                unit = row_vals[3].strip() if len(row_vals) > 3 else ""
                if not product_label:
                    continue

                metrics: dict[str, float] = {}
                for col_i in range(4, min(len(headers), len(row_vals))):
                    h = headers[col_i].strip()
                    if not h or not row_vals[col_i]:
                        continue
                    try:
                        metrics[h] = float(row_vals[col_i])
                    except ValueError:
                        continue

                # Product column format in BAFU xlsx is "<name> - <location>"
                results[(product_label, unit)] = metrics

    return results
