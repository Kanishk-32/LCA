from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import zipfile

_UNIT_MAP = {
    "qm": "m2",
    "m^2": "m2",
    "m2": "m2",
    "m^3": "m3",
    "m3": "m3",
    "kg": "kg",
    "t": "t",
    "ton": "t",
    "stk.": "item",
    "stk": "item",
    "pcs": "item",
    "piece": "item",
    "mj": "MJ",
    "kwh": "kWh",
    "l": "L",
}


def _clean_float(val: object) -> float | None:
    if val is None:
        return None
    s = str(val).strip().replace("'", "").replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _norm_unit(raw: str) -> str:
    low = (raw or "").strip().lower()
    return _UNIT_MAP.get(low, (raw or "").strip() or "kg")


def convert_oekobaudat_csv_to_jsonld_zip(csv_bytes: bytes, out_zip: Path) -> int:
    """Convert ÖKOBAUDAT EN 15804 EPD CSV export into an openLCA JSON-LD .zip archive."""
    text = csv_bytes.decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(text), delimiter=";")

    grouped: dict[str, dict[str, object]] = {}
    for row in reader:
        uuid = (row.get("UUID") or "").strip()
        if not uuid:
            continue
        modul = (row.get("Modul") or "").strip().upper()
        name = (row.get("Name (en)") or row.get("Name (de)") or "").strip()
        if not name:
            continue

        entry = grouped.setdefault(
            uuid,
            {
                "name": name,
                "geo": (row.get("Laenderkennung") or "DE").strip(),
                "category": (row.get("Kategorie (en)") or row.get("Kategorie (original)") or "")
                .replace("'", "")
                .strip(),
                "unit": _norm_unit(row.get("Bezugseinheit") or "kg"),
                "amount": _clean_float(row.get("Bezugsgroesse")) or 1.0,
                "year": (row.get("Referenzjahr") or "").strip(),
                "owner": (row.get("Declaration owner") or "").strip(),
                "conformity": (row.get("Konformitaet") or "").replace("'", "").strip(),
                "ref_flow_name": (row.get("Referenzfluss-Name") or name).strip(),
                "modules": {},
            },
        )
        if modul:
            mods = entry["modules"]
            assert isinstance(mods, dict)
            # Keep first/default scenario per EN 15804 module
            if modul not in mods:
                mods[modul] = {
                    "gwp": _clean_float(row.get("GWPfossil (A2)"))
                    if _clean_float(row.get("GWPfossil (A2)")) is not None
                    else _clean_float(row.get("GWP")),
                    "gwp_total": _clean_float(row.get("GWPtotal (A2)")) or _clean_float(row.get("GWP")),
                    "fw": _clean_float(row.get("FW")),
                    "penre": _clean_float(row.get("PENRE")) or _clean_float(row.get("ADPF")),
                }

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("openlca.json", json.dumps({"schemaVersion": 5, "source": "OEKOBAUDAT"}))
        for uuid, info in grouped.items():
            mods = info["modules"]
            assert isinstance(mods, dict)
            # Prefer cradle-to-gate A1-A3 module; fallback to summed A1+A2+A3 or first module.
            pref = mods.get("A1-A3")
            used_mod = "A1-A3"
            if pref is None and any(k in mods for k in ("A1", "A2", "A3")):
                used_mod = "A1+A2+A3"
                pref = {
                    "gwp": sum((mods[k]["gwp"] or 0.0) for k in ("A1", "A2", "A3") if k in mods),
                    "gwp_total": sum((mods[k]["gwp_total"] or 0.0) for k in ("A1", "A2", "A3") if k in mods),
                    "fw": sum((mods[k]["fw"] or 0.0) for k in ("A1", "A2", "A3") if k in mods),
                }
            if pref is None and mods:
                used_mod, pref = next(iter(mods.items()))
            if pref is None:
                continue

            gwp_val = pref.get("gwp")
            exchanges: list[dict[str, object]] = [
                {
                    "isInput": False,
                    "isQuantitativeReference": True,
                    "amount": info["amount"],
                    "unit": {"name": info["unit"]},
                    "flow": {
                        "name": info["ref_flow_name"],
                        "flowType": "PRODUCT_FLOW",
                        "refUnit": info["unit"],
                    },
                }
            ]
            if isinstance(gwp_val, (int, float)) and gwp_val > 0:
                exchanges.append(
                    {
                        "isInput": False,
                        "isQuantitativeReference": False,
                        "amount": float(gwp_val),
                        "unit": {"name": "kg"},
                        "flow": {
                            "name": "Carbon dioxide, fossil",
                            "flowType": "ELEMENTARY_FLOW",
                            "category": "Elementary flows/emission/air",
                            "refUnit": "kg",
                        },
                    }
                )
            fw_val = pref.get("fw")
            if isinstance(fw_val, (int, float)) and fw_val > 0:
                exchanges.append(
                    {
                        "isInput": True,
                        "isQuantitativeReference": False,
                        "amount": float(fw_val),
                        "unit": {"name": "m3"},
                        "flow": {
                            "name": "Water, unspecified natural origin",
                            "flowType": "ELEMENTARY_FLOW",
                            "category": "Elementary flows/resource/water",
                            "refUnit": "m3",
                        },
                    }
                )

            proc_doc = {
                "@type": "Process",
                "@id": uuid,
                "name": str(info["name"]),
                "description": (
                    f"ÖKOBAUDAT EPD ({used_mod}). Conformity: {info['conformity']}. "
                    f"Owner: {info['owner'] or 'German Federal Ministry (BMWSB)'}."
                ),
                "category": str(info["category"]),
                "location": {"code": str(info["geo"]), "name": str(info["geo"])},
                "exchanges": exchanges,
            }
            zf.writestr(f"processes/{uuid}.json", json.dumps(proc_doc))
            count += 1
    return count
