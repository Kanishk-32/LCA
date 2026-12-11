from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import re
import zipfile

# Map Base Carbone English/French unit strings to EcoLens reference units + scaling divisor.
_UNIT_RULES: tuple[tuple[str, str, float], ...] = (
    ("kgco2e/kg", "kg", 1.0),
    ("kgco2e/ton of waste", "t", 1.0),
    ("kgco2e/ton", "t", 1.0),
    ("kgco2e/tonne", "t", 1.0),
    ("kgco2e/t.km", "tkm", 1.0),
    ("kgco2e/tkm", "tkm", 1.0),
    ("kgco2e/kwh", "kWh", 1.0),
    ("kgco2e/mwh", "MWh", 1.0),
    ("kgco2e/mj", "MJ", 1.0),
    ("kgco2e/l", "L", 1.0),
    ("kgco2e/litre", "L", 1.0),
    ("kgco2e/liter", "L", 1.0),
    ("kgco2e/m3", "m3", 1.0),
    ("kgco2e/m³", "m3", 1.0),
    ("kgco2e/m2", "m2", 1.0),
    ("kgco2e/m²", "m2", 1.0),
    ("kgco2e/km", "km", 1.0),
    ("kgco2e/unit", "item", 1.0),
    ("kgco2e/unité", "item", 1.0),
    ("kgco2e/piece", "item", 1.0),
    ("kgco2e/pièce", "item", 1.0),
)


def _clean_float(val: object) -> float | None:
    if val is None:
        return None
    s = str(val).strip().replace("\xa0", "").replace(" ", "").replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _decode_csv(raw_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            txt = raw_bytes.decode(enc)
            if "Statut" in txt[:600] or "Identifiant" in txt[:600]:
                return txt
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("latin-1", errors="replace")


def _parse_unit(unit_en: str, unit_fr: str) -> str | None:
    cand = (unit_en or unit_fr or "").strip().lower()
    if not cand:
        return None
    for prefix, ref_unit, _scale in _UNIT_RULES:
        if cand.startswith(prefix):
            # Exclude composite denominator patterns like "kgCO2e/m².an" or "kgCO2e/kg.km"
            rest = cand[len(prefix) :].strip()
            if rest.startswith((".", "/")) and not rest.startswith(" net") and not rest.startswith(" live"):
                continue
            return ref_unit
    return None


def _norm_geo(geo_raw: str) -> str:
    g = (geo_raw or "").strip()
    low = g.lower()
    if not g or "france" in low:
        return "FR"
    if "europe" in low or "ue" == low:
        return "RER"
    if "monde" in low or "world" in low:
        return "GLO"
    return g[:40]


def _translate_cat(raw_cat: str) -> str:
    top = (raw_cat or "").split(">")[0].strip()
    return f"ADEME Base Carbone/{top}" if top else "ADEME Base Carbone"


def convert_base_carbone_csv_to_jsonld_zip(csv_bytes: bytes, out_zip: Path) -> int:
    """Convert ADEME Base Carbone CSV (Licence Ouverte 2.0) into an openLCA JSON-LD .zip archive."""
    text = _decode_csv(csv_bytes)
    first_line = text.splitlines()[0] if text else ""
    delim = ";" if first_line.count(";") >= first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)

    dedup: dict[str, dict[str, str]] = {}
    for row in reader:
        if (row.get("Type Ligne") or "").strip() != "Elément":
            continue
        status = (row.get("Statut de l'élément") or "").strip()
        if "Archiv" in status or "Obsol" in status:
            continue
        eid = (row.get("Identifiant de l'élément") or "").strip()
        tp = (row.get("Type poste") or "").strip()
        if not eid:
            continue
        if eid not in dedup or not tp:
            dedup[eid] = row

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("openlca.json", json.dumps({"schemaVersion": 5, "source": "ADEME_BASE_CARBONE"}))
        for eid, row in dedup.items():
            ref_unit = _parse_unit(row.get("Unité anglais") or "", row.get("Unité français") or "")
            if not ref_unit:
                continue

            total = _clean_float(row.get("Total poste non décomposé"))
            if total is None or total <= 0:
                continue

            name_en = (row.get("Nom base anglais") or "").strip().strip('"')
            attr_en = (row.get("Nom attribut anglais") or "").strip().strip('"')
            front_en = (row.get("Nom frontière anglais") or "").strip().strip('"')
            name_fr = (row.get("Nom base français") or "").strip().strip('"')
            attr_fr = (row.get("Nom attribut français") or "").strip().strip('"')

            base_title = name_en or name_fr
            if not base_title:
                continue
            attr_part = attr_en or attr_fr
            if attr_part and attr_part.lower() not in base_title.lower():
                full_name = f"{base_title} - {attr_part}"
            else:
                full_name = base_title
            if front_en and front_en.lower() not in full_name.lower():
                full_name = f"{full_name} ({front_en})"

            co2f = _clean_float(row.get("CO2f"))
            ch4f = _clean_float(row.get("CH4f"))
            n2o = _clean_float(row.get("N2O"))

            exchanges: list[dict[str, object]] = [
                {
                    "isInput": False,
                    "isQuantitativeReference": True,
                    "amount": 1.0,
                    "unit": {"name": ref_unit},
                    "flow": {
                        "name": full_name,
                        "flowType": "PRODUCT_FLOW",
                        "refUnit": ref_unit,
                    },
                }
            ]

            if co2f is not None and co2f > 0 and ((ch4f or 0.0) > 0 or (n2o or 0.0) > 0):
                exchanges.append(
                    {
                        "isInput": False,
                        "isQuantitativeReference": False,
                        "amount": float(co2f),
                        "unit": {"name": "kg"},
                        "flow": {
                            "name": "Carbon dioxide, fossil",
                            "flowType": "ELEMENTARY_FLOW",
                            "category": "Elementary flows/emission/air",
                            "refUnit": "kg",
                        },
                    }
                )
                if ch4f and ch4f > 0:
                    exchanges.append(
                        {
                            "isInput": False,
                            "isQuantitativeReference": False,
                            "amount": float(ch4f),
                            "unit": {"name": "kg"},
                            "flow": {
                                "name": "Methane, fossil",
                                "flowType": "ELEMENTARY_FLOW",
                                "category": "Elementary flows/emission/air",
                                "refUnit": "kg",
                            },
                        }
                    )
                if n2o and n2o > 0:
                    exchanges.append(
                        {
                            "isInput": False,
                            "isQuantitativeReference": False,
                            "amount": float(n2o),
                            "unit": {"name": "kg"},
                            "flow": {
                                "name": "Dinitrogen monoxide",
                                "flowType": "ELEMENTARY_FLOW",
                                "category": "Elementary flows/emission/air",
                                "refUnit": "kg",
                            },
                        }
                    )
            else:
                exchanges.append(
                    {
                        "isInput": False,
                        "isQuantitativeReference": False,
                        "amount": float(total),
                        "unit": {"name": "kg"},
                        "flow": {
                            "name": "Carbon dioxide, fossil",
                            "flowType": "ELEMENTARY_FLOW",
                            "category": "Elementary flows/emission/air",
                            "refUnit": "kg",
                        },
                    }
                )

            geo = _norm_geo(row.get("Localisation géographique") or "")
            source_ref = (row.get("Source") or "").strip()
            unc = (row.get("Incertitude") or "").strip()
            unit_raw = (row.get("Unité anglais") or row.get("Unité français") or "").strip()

            desc_parts = [
                f"ADEME Base Carbone (ID {eid}, Licence Ouverte 2.0)",
                f"Unit: {unit_raw}" if unit_raw else "",
                f"Total CO2e: {total:.4g} kg CO2e/{ref_unit}",
                f"Source: {source_ref}" if source_ref else "",
                f"Uncertainty: {unc}%" if unc else "",
                f"Category: {row.get('Code de la catégorie', '').strip()}" if row.get("Code de la catégorie") else "",
            ]
            proc_uuid = f"bc-{re.sub(r'[^a-zA-Z0-9_-]', '-', eid)}"
            proc_doc = {
                "@type": "Process",
                "@id": proc_uuid,
                "name": full_name,
                "description": "; ".join(p for p in desc_parts if p),
                "category": _translate_cat(row.get("Code de la catégorie") or ""),
                "location": {"name": geo, "code": geo},
                "exchanges": exchanges,
            }
            zf.writestr(f"processes/{proc_uuid}.json", json.dumps(proc_doc))
            count += 1

    return count
