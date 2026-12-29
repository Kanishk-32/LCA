from __future__ import annotations

import io
import json
from pathlib import Path
import re
import zipfile

from ecolens.data_io.importers import safe_read_zip_xml

_UOM_MAP = {
    "tonnes": "t",
    "tonne": "t",
    "kg": "kg",
    "litres": "L",
    "litre": "L",
    "cubic metres": "m3",
    "m3": "m3",
    "kwh": "kWh",
    "kwh (net cv)": "kWh",
    "kwh (gross cv)": "kWh",
    "gj": "GJ",
    "km": "km",
    "tonne.km": "tkm",
    "tkm": "tkm",
    "passenger.km": "km",
    "miles": "km",
}

_UOM_SCALE = {
    "miles": 1.609344,  # per mile -> per km (per_mile / 1.609344) handled by dividing!
}


def _col_index(ref: str) -> int:
    n = 0
    for ch in ref:
        if ch.isalpha():
            n = n * 26 + (ord(ch.upper()) - 64)
        else:
            break
    return max(0, n - 1)


def _read_sheet_rows(xlsx_bytes: bytes, sheet_index: int = 1) -> list[list[str]]:
    budget = [0]
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_xml = safe_read_zip_xml(zf, "xl/sharedStrings.xml", budget=budget)
            for si in ss_xml:
                shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t"))
        sheet_files = sorted(
            n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
        )
        if not sheet_files:
            return []
        target = sheet_files[min(sheet_index, len(sheet_files) - 1)]
        s_xml = safe_read_zip_xml(zf, target, budget=budget)
        rows: list[list[str]] = []
        for r_el in s_xml.iter():
            if not r_el.tag.endswith("}row"):
                continue
            rd: dict[int, str] = {}
            for c_el in r_el:
                t = c_el.attrib.get("t", "")
                v_el = next((ch for ch in c_el if ch.tag.endswith("}v")), None)
                if v_el is None or v_el.text is None:
                    is_el = next((ch for ch in c_el if ch.tag.endswith("}is")), None)
                    val = (
                        "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t"))
                        if is_el is not None
                        else ""
                    )
                elif t == "s":
                    raw_idx = v_el.text.strip()
                    idx = int(raw_idx) if raw_idx.isdigit() else -1
                    val = shared[idx] if 0 <= idx < len(shared) else ""
                else:
                    val = v_el.text
                rd[_col_index(c_el.attrib.get("r", "A1"))] = val
            if rd:
                maxc = max(rd) + 1
                rows.append([rd.get(i, "") for i in range(maxc)])
        return rows


def _clean_float(val: object) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"na", "n/a", "-", ""}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def convert_desnz_xlsx_to_jsonld_zip(xlsx_bytes: bytes, out_zip: Path, year: str = "2026") -> int:
    """Convert UK DESNZ flat-format GHG conversion factors XLSX (OGL v3.0) into openLCA JSON-LD .zip."""
    rows = _read_sheet_rows(xlsx_bytes, sheet_index=1)
    if not rows:
        rows = _read_sheet_rows(xlsx_bytes, sheet_index=0)

    hdr_idx = next(
        (i for i, r in enumerate(rows) if len(r) >= 8 and r[0].strip() == "ID" and r[1].strip() == "Scope"),
        -1,
    )
    if hdr_idx < 0:
        raise ValueError("Could not locate 'Factors by Category' header row in DESNZ XLSX.")

    # Group gas rows belonging to the same factor item (ID prefix without trailing _1/_2/_3/_4)
    grouped: dict[str, dict[str, object]] = {}
    for row in rows[hdr_idx + 1 :]:
        if len(row) < 10:
            continue
        rid = (row[0] or "").strip()
        scope = (row[1] or "").strip()
        levels = [str(c or "").strip() for c in row[2:6] if str(c or "").strip()]
        col_text = (row[6] or "").strip()
        uom_raw = (row[7] or "").strip()
        ghg_unit = (row[8] or "").strip()
        val = _clean_float(row[9])
        if val is None or not uom_raw or not levels:
            continue

        uom_low = uom_raw.lower()
        if uom_low not in _UOM_MAP:
            continue

        base_id = rid.rsplit("_", 1)[0] if "_" in rid else rid
        entry = grouped.setdefault(
            base_id,
            {
                "scope": scope,
                "levels": levels,
                "col_text": col_text,
                "uom": uom_raw,
                "ref_unit": _UOM_MAP[uom_low],
                "scale": _UOM_SCALE.get(uom_low, 1.0),
                "co2e_total": None,
                "gases": {},
            },
        )
        if ghg_unit == "kg CO2e":
            entry["co2e_total"] = val / float(entry["scale"])
        else:
            gases = entry["gases"]
            assert isinstance(gases, dict)
            gases[ghg_unit] = val / float(entry["scale"])

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    seen_ids: set[str] = set()

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("openlca.json", json.dumps({"schemaVersion": 5, "source": f"UK_DESNZ_{year}"}))
        for base_id, item in grouped.items():
            co2e = item["co2e_total"]
            if not isinstance(co2e, (int, float)) or co2e <= 0:
                continue

            levels = item["levels"]
            assert isinstance(levels, list)
            col_text = str(item["col_text"])
            scope = str(item["scope"])
            ref_unit = str(item["ref_unit"])

            title_parts = list(dict.fromkeys(levels))
            if col_text and col_text.lower() not in " ".join(title_parts).lower():
                title_parts.append(col_text)
            if str(item["uom"]).lower() in {"kwh (net cv)", "kwh (gross cv)"}:
                title_parts.append(str(item["uom"]))
            name = " — ".join(title_parts)

            slug = re.sub(r"[^a-zA-Z0-9_-]", "-", base_id)
            proc_uuid = f"desnz-{year}-{slug}"
            if proc_uuid in seen_ids:
                proc_uuid = f"{proc_uuid}-{count}"
            seen_ids.add(proc_uuid)

            gases = item["gases"]
            assert isinstance(gases, dict)
            gas_notes = ", ".join(f"{k}: {v:.5g}" for k, v in gases.items())
            desc_parts = [
                f"UK DESNZ {year} GHG Conversion Factors ({scope}, Open Government Licence v3.0)",
                f"Original UOM: {item['uom']}",
                f"Total CO2e: {co2e:.6g} kg CO2e/{ref_unit}",
                f"Gas breakdown: {gas_notes}" if gas_notes else "",
            ]
            exchanges = [
                {
                    "isInput": False,
                    "isQuantitativeReference": True,
                    "amount": 1.0,
                    "unit": {"name": ref_unit},
                    "flow": {"name": name, "flowType": "PRODUCT_FLOW", "refUnit": ref_unit},
                },
                {
                    "isInput": False,
                    "isQuantitativeReference": False,
                    "amount": float(co2e),
                    "unit": {"name": "kg"},
                    "flow": {
                        "name": "Carbon dioxide, fossil",
                        "flowType": "ELEMENTARY_FLOW",
                        "category": "Elementary flows/emission/air",
                        "refUnit": "kg",
                    },
                },
            ]
            proc_doc = {
                "@type": "Process",
                "@id": proc_uuid,
                "name": name,
                "description": "; ".join(p for p in desc_parts if p),
                "category": f"UK DESNZ {year}/{scope}/" + (levels[0] if levels else "General"),
                "location": {"name": "GB", "code": "GB"},
                "exchanges": exchanges,
            }
            zf.writestr(f"processes/{proc_uuid}.json", json.dumps(proc_doc))
            count += 1

    return count
