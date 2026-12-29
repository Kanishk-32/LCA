from __future__ import annotations

import json
from pathlib import Path
import re
import zipfile

from ecolens.databases.desnz import _clean_float, _read_sheet_rows

_LB_TO_KG = 0.45359237
_SHORT_TON_TO_KG = 907.18474
_SHORT_TON_TO_T = 0.90718474
_GALLON_TO_L = 3.785411784
_SCF_TO_M3 = 0.0283168466


def _add_proc(
    zf: zipfile.ZipFile,
    proc_uuid: str,
    name: str,
    category: str,
    ref_unit: str,
    geo: str,
    desc: str,
    co2_kg: float | None = None,
    ch4_kg: float | None = None,
    n2o_kg: float | None = None,
) -> bool:
    exchanges: list[dict[str, object]] = [
        {
            "isInput": False,
            "isQuantitativeReference": True,
            "amount": 1.0,
            "unit": {"name": ref_unit},
            "flow": {"name": name, "flowType": "PRODUCT_FLOW", "refUnit": ref_unit},
        }
    ]
    if isinstance(co2_kg, (int, float)) and co2_kg > 0:
        exchanges.append(
            {
                "isInput": False,
                "isQuantitativeReference": False,
                "amount": float(co2_kg),
                "unit": {"name": "kg"},
                "flow": {
                    "name": "Carbon dioxide, fossil",
                    "flowType": "ELEMENTARY_FLOW",
                    "category": "Elementary flows/emission/air",
                    "refUnit": "kg",
                },
            }
        )
    if isinstance(ch4_kg, (int, float)) and ch4_kg > 0:
        exchanges.append(
            {
                "isInput": False,
                "isQuantitativeReference": False,
                "amount": float(ch4_kg),
                "unit": {"name": "kg"},
                "flow": {
                    "name": "Methane, fossil",
                    "flowType": "ELEMENTARY_FLOW",
                    "category": "Elementary flows/emission/air",
                    "refUnit": "kg",
                },
            }
        )
    if isinstance(n2o_kg, (int, float)) and n2o_kg > 0:
        exchanges.append(
            {
                "isInput": False,
                "isQuantitativeReference": False,
                "amount": float(n2o_kg),
                "unit": {"name": "kg"},
                "flow": {
                    "name": "Dinitrogen monoxide",
                    "flowType": "ELEMENTARY_FLOW",
                    "category": "Elementary flows/emission/air",
                    "refUnit": "kg",
                },
            }
        )
    if len(exchanges) == 1:
        return False

    doc = {
        "@type": "Process",
        "@id": proc_uuid,
        "name": name,
        "description": desc,
        "category": category,
        "location": {"name": geo, "code": geo},
        "exchanges": exchanges,
    }
    zf.writestr(f"processes/{proc_uuid}.json", json.dumps(doc))
    return True


def convert_epa_hub_xlsx_to_jsonld_zip(xlsx_bytes: bytes, out_zip: Path, year: str = "2025") -> int:
    """Convert US EPA GHG Emission Factors Hub XLSX (Tables 1, 6 eGRID, 8 Freight, 9 Waste) to JSON-LD."""
    rows = _read_sheet_rows(xlsx_bytes, sheet_index=0)
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    seen_ids: set[str] = set()

    def unique_id(raw: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")[:80]
        uid = f"epahub-{year}-{slug}"
        if uid in seen_ids:
            uid = f"{uid}-{len(seen_ids)}"
        seen_ids.add(uid)
        return uid

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("openlca.json", json.dumps({"schemaVersion": 5, "source": f"US_EPA_HUB_{year}"}))

        section = ""
        stat_unit = ""
        for row in rows:
            vals = [str(c or "").strip() for c in row]
            while vals and not vals[0]:
                vals.pop(0)
            if not vals:
                continue

            if vals[0] == "Table 1":
                section = "T1"
                stat_unit = ""
                continue
            if vals[0] == "Table 2":
                section = "T2"
                continue
            if vals[0] in {"Table 3", "Table 4", "Table 5", "Table 7", "Table 10", "Table 11", "Table 12"}:
                section = ""
                continue
            if vals[0] == "Table 6":
                section = "T6"
                continue
            if vals[0] == "Table 8":
                section = "T8"
                continue
            if vals[0] == "Table 9":
                section = "T9"
                continue
            if vals[0].startswith(("Source:", "Notes:", "Federal Register")):
                section = ""
                continue

            # Table 1: Stationary Combustion (heat content col=1, then 3 mmBtu cols, then 3 per-unit cols at idx 5,6,7)
            if section == "T1":
                if len(vals) >= 7 and vals[4].startswith("kg CO2 per"):
                    u_desc = vals[4].lower()
                    if "short ton" in u_desc:
                        stat_unit = "t"
                    elif "scf" in u_desc:
                        stat_unit = "m3"
                    elif "gallon" in u_desc:
                        stat_unit = "L"
                    else:
                        stat_unit = ""
                    continue
                if stat_unit and len(vals) >= 8:
                    fuel = vals[0]
                    co2_raw = _clean_float(vals[5])
                    ch4_g = _clean_float(vals[6]) or 0.0
                    n2o_g = _clean_float(vals[7]) or 0.0
                    if fuel and co2_raw is not None:
                        div = (
                            _SHORT_TON_TO_T
                            if stat_unit == "t"
                            else (_SCF_TO_M3 if stat_unit == "m3" else _GALLON_TO_L)
                        )
                        co2_kg = co2_raw / div
                        ch4_kg = (ch4_g / 1000.0) / div
                        n2o_kg = (n2o_g / 1000.0) / div
                        uid = unique_id(f"t1-{fuel}-{stat_unit}")
                        if _add_proc(
                            zf,
                            uid,
                            f"{fuel} stationary combustion (US EPA {year})",
                            "US EPA GHG Hub/Stationary Combustion",
                            stat_unit,
                            "US",
                            f"US EPA {year} Hub Table 1 Stationary Combustion ({fuel}); CO2={co2_kg:.5g} kg/{stat_unit}",
                            co2_kg=co2_kg,
                            ch4_kg=ch4_kg,
                            n2o_kg=n2o_kg,
                        ):
                            count += 1

            # Table 2: Mobile Combustion CO2 (Fuel Type, kg CO2 per unit, Unit)
            elif section == "T2":
                if len(vals) >= 3 and vals[2].lower() in {"gallon", "scf"}:
                    fuel, co2_raw, unit_raw = vals[0], _clean_float(vals[1]), vals[2].lower()
                    if fuel and co2_raw is not None:
                        ref_u = "L" if unit_raw == "gallon" else "m3"
                        div = _GALLON_TO_L if unit_raw == "gallon" else _SCF_TO_M3
                        uid = unique_id(f"t2-{fuel}-{ref_u}")
                        if _add_proc(
                            zf,
                            uid,
                            f"{fuel} mobile combustion CO2 (US EPA {year})",
                            "US EPA GHG Hub/Mobile Combustion",
                            ref_u,
                            "US",
                            f"US EPA {year} Hub Table 2 Mobile Combustion ({fuel}); CO2={co2_raw / div:.5g} kg/{ref_u}",
                            co2_kg=co2_raw / div,
                        ):
                            count += 1

            # Table 6: eGRID Subregion Electricity (lb/MWh -> kg/MWh)
            elif section == "T6":
                if len(vals) >= 5 and vals[0] and not vals[0].startswith(("Total ", "eGRID ", "(lb ", "For ")):
                    acronym, sname = vals[0], vals[1]
                    co2_lb = _clean_float(vals[2])
                    ch4_lb = _clean_float(vals[3]) or 0.0
                    n2o_lb = _clean_float(vals[4]) or 0.0
                    if sname and co2_lb is not None:
                        co2_kg = co2_lb * _LB_TO_KG
                        ch4_kg = ch4_lb * _LB_TO_KG
                        n2o_kg = n2o_lb * _LB_TO_KG
                        uid = unique_id(f"egrid-{acronym}")
                        if _add_proc(
                            zf,
                            uid,
                            f"Electricity, at grid, eGRID {acronym} - {sname} (US EPA {year})",
                            "US EPA GHG Hub/Electricity eGRID",
                            "MWh",
                            acronym if acronym != "US Average" else "US",
                            f"US EPA {year} Hub Table 6 eGRID2023 Total Output ({acronym} - {sname}): {co2_kg:.2f} kg CO2/MWh",
                            co2_kg=co2_kg,
                            ch4_kg=ch4_kg,
                            n2o_kg=n2o_kg,
                        ):
                            count += 1

            # Table 8: Freight transportation (per short ton-mile -> per tkm)
            elif section == "T8":
                if len(vals) >= 5 and "short ton-mile" in vals[4].lower():
                    mode = vals[0]
                    co2_raw = _clean_float(vals[1])
                    ch4_g = _clean_float(vals[2]) or 0.0
                    n2o_g = _clean_float(vals[3]) or 0.0
                    if mode and co2_raw is not None:
                        # 1 short ton-mile = 0.90718474 t * 1.609344 km = 1.4599723 tkm
                        tkm_per_stm = _SHORT_TON_TO_T * 1.609344
                        uid = unique_id(f"freight-{mode}")
                        if _add_proc(
                            zf,
                            uid,
                            f"Freight transport, {mode} (US EPA {year})",
                            "US EPA GHG Hub/Scope 3 Freight",
                            "tkm",
                            "US",
                            f"US EPA {year} Hub Table 8 Scope 3 Freight ({mode})",
                            co2_kg=co2_raw / tkm_per_stm,
                            ch4_kg=(ch4_g / 1000.0) / tkm_per_stm,
                            n2o_kg=(n2o_g / 1000.0) / tkm_per_stm,
                        ):
                            count += 1

            # Table 9: Waste management pathways (Metric Tons CO2e / short ton -> kg CO2e / kg)
            elif section == "T9":
                if len(vals) >= 4 and vals[0] and not vals[0].startswith(("These ", "Metric ", "Material", "U.S. ")):
                    mat = vals[0]
                    pathways = [
                        ("Recycled", vals[1]),
                        ("Landfilled", vals[2]),
                        ("Combusted", vals[3]),
                        ("Composted", vals[4] if len(vals) > 4 else ""),
                        ("Anaerobic Digestion (Dry)", vals[5] if len(vals) > 5 else ""),
                        ("Anaerobic Digestion (Wet)", vals[6] if len(vals) > 6 else ""),
                    ]
                    for pathway, raw_val in pathways:
                        mt_per_st = _clean_float(raw_val)
                        if mt_per_st is None or mt_per_st <= 0:
                            continue
                        # 1 metric ton CO2e = 1000 kg CO2e; 1 short ton = 907.18474 kg
                        kg_co2e_per_kg = (mt_per_st * 1000.0) / _SHORT_TON_TO_KG
                        uid = unique_id(f"waste-{mat}-{pathway}")
                        if _add_proc(
                            zf,
                            uid,
                            f"{mat} waste treatment - {pathway} (US EPA WARM / Hub {year})",
                            f"US EPA GHG Hub/Waste Management/{pathway}",
                            "kg",
                            "US",
                            f"US EPA {year} Hub Table 9 Waste Management ({mat}, {pathway}): {kg_co2e_per_kg:.4f} kg CO2e/kg",
                            co2_kg=kg_co2e_per_kg,
                        ):
                            count += 1

    return count
