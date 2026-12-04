from __future__ import annotations

import io
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile


def parse_bafu_lcia_results_zip(zip_path: Path) -> dict[tuple[str, str], dict[str, float]]:
    """Parse BAFU-2026 LCIA Results xlsx inside a zip into {(product_name, unit): {metric: value}}."""
    if not zip_path.exists():
        return {}

    with zipfile.ZipFile(zip_path) as outer:
        xlsx_entries = [n for n in outer.namelist() if n.endswith(".xlsx")]
        if not xlsx_entries:
            return {}
        xlsx_bytes = outer.read(xlsx_entries[0])

    results: dict[tuple[str, str], dict[str, float]] = {}
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as xz:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in xz.namelist():
            sroot = ET.fromstring(xz.read("xl/sharedStrings.xml"))
            for si in sroot.findall("{*}si"):
                shared_strings.append(
                    "".join(t.text or "" for t in si.iter() if t.tag.endswith("}t"))
                )

        if "xl/worksheets/sheet2.xml" not in xz.namelist():
            return {}

        headers: list[str] = []
        row_idx = 0
        with xz.open("xl/worksheets/sheet2.xml") as sf:
            for _, elem in ET.iterparse(sf, events=("end",)):
                if not elem.tag.endswith("}row"):
                    continue
                row_idx += 1
                row_vals: list[str] = []
                for c in elem.findall("{*}c"):
                    t = c.attrib.get("t")
                    v = c.find("{*}v")
                    is_el = c.find("{*}is")
                    if v is not None and v.text is not None:
                        row_vals.append(shared_strings[int(v.text)] if t == "s" else v.text)
                    elif is_el is not None:
                        row_vals.append(
                            "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t"))
                        )
                    else:
                        row_vals.append("")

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
