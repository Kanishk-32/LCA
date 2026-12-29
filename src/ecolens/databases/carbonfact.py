from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import re
import zipfile

from ecolens.data_io.importers import read_zip_member_bounded


def _clean_float(val: object) -> float | None:
    if val is None:
        return None
    s = str(val).strip().replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_region(descriptor: str) -> str:
    m = re.search(r"@([A-Z0-9_-]+)$", (descriptor or "").strip())
    return m.group(1) if m else "GLO"


def convert_carbonfact_zip_to_jsonld_zip(repo_zip_bytes: bytes, out_zip: Path) -> int:
    """Convert Carbonfact Footwear & Apparel open-source CSV archive into openLCA JSON-LD .zip."""
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    seen_ids: set[str] = set()

    budget = [0]
    with zipfile.ZipFile(io.BytesIO(repo_zip_bytes)) as src_zf, zipfile.ZipFile(
        out_zip, "w", compression=zipfile.ZIP_DEFLATED
    ) as dst_zf:
        dst_zf.writestr("openlca.json", json.dumps({"schemaVersion": 5, "source": "CARBONFACT_APPAREL"}))
        for member in sorted(src_zf.namelist()):
            if "/datasets/" not in member or not member.endswith("impact-scores.csv"):
                continue
            sector = member.split("/datasets/", 1)[1].rsplit("/impact-scores.csv", 1)[0]
            sector_title = sector.replace("/", " / ").replace("-", " ").title()
            raw_text = read_zip_member_bounded(src_zf, member, budget=budget).decode("utf-8-sig", errors="replace")
            reader = csv.DictReader(io.StringIO(raw_text))
            for idx, row in enumerate(reader):
                activity = (row.get("Activity") or "").strip()
                descriptor = (row.get("descriptor") or "").strip()
                if not activity:
                    continue
                region = _parse_region(descriptor)
                slug = re.sub(r"[^a-z0-9]+", "-", (descriptor or activity).lower()).strip("-")[:96]
                proc_uuid = f"cf-{slug or idx}"
                if proc_uuid in seen_ids:
                    proc_uuid = f"{proc_uuid}-{count}"
                seen_ids.add(proc_uuid)

                ghg = _clean_float(row.get("GHG"))
                fru = _clean_float(row.get("FRU"))
                wtu = _clean_float(row.get("WTU"))
                acd = _clean_float(row.get("ACD"))
                fwe = _clean_float(row.get("FWE"))
                ldu = _clean_float(row.get("LDU"))

                exchanges: list[dict[str, object]] = [
                    {
                        "isInput": False,
                        "isQuantitativeReference": True,
                        "amount": 1.0,
                        "unit": {"name": "kg"},
                        "flow": {
                            "name": activity,
                            "flowType": "PRODUCT_FLOW",
                            "refUnit": "kg",
                        },
                    }
                ]
                if isinstance(ghg, (int, float)) and ghg > 0:
                    exchanges.append(
                        {
                            "isInput": False,
                            "isQuantitativeReference": False,
                            "amount": float(ghg),
                            "unit": {"name": "kg"},
                            "flow": {
                                "name": "Carbon dioxide, fossil",
                                "flowType": "ELEMENTARY_FLOW",
                                "category": "Elementary flows/emission/air",
                                "refUnit": "kg",
                            },
                        }
                    )

                desc_parts = [
                    f"Carbonfact Open Source Footwear & Apparel LCA ({sector_title})",
                    f"Descriptor: {descriptor}" if descriptor else "",
                    f"GHG (EF 3.1): {ghg:.4g} kg CO2 eq/kg" if ghg is not None else "",
                    f"Fossil resource use (FRU): {fru:.4g} MJ/kg" if fru is not None else "",
                    f"Water use (WTU): {wtu:.4g} m3 world eq/kg" if wtu is not None else "",
                    f"Acidification (ACD): {acd:.4g} mol H+ eq/kg" if acd is not None else "",
                    f"Freshwater eutrophication (FWE): {fwe:.4g} kg P eq/kg" if fwe is not None else "",
                    f"Land use (LDU): {ldu:.4g} Pt/kg" if ldu is not None else "",
                ]
                proc_doc = {
                    "@type": "Process",
                    "@id": proc_uuid,
                    "name": activity,
                    "description": "; ".join(p for p in desc_parts if p),
                    "category": f"Textiles & Footwear/{sector_title}",
                    "location": {"name": region, "code": region},
                    "exchanges": exchanges,
                }
                dst_zf.writestr(f"processes/{proc_uuid}.json", json.dumps(proc_doc))
                count += 1

    return count
