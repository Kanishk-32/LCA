from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import re
import zipfile


def convert_owid_electricity_csv_to_jsonld_zip(csv_bytes: bytes, out_zip: Path) -> int:
    """Convert Our World in Data / Ember electricity carbon intensity CSV (CC BY 4.0) into openLCA JSON-LD .zip."""
    text = csv_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))

    latest: dict[str, tuple[int, str, float]] = {}
    for row in reader:
        entity = (row.get("Entity") or "").strip()
        code = (row.get("Code") or "").strip()
        year_raw = (row.get("Year") or "").strip()
        if not entity or not year_raw:
            continue
        ci_raw = (
            row.get("Carbon intensity")
            or row.get("Carbon intensity of electricity - gCO2/kWh")
            or list(row.values())[-1]
            or ""
        ).strip()
        if not ci_raw:
            continue
        try:
            year = int(year_raw)
            ci = float(ci_raw)
        except ValueError:
            continue
        if ci < 0:
            continue
        if entity not in latest or year > latest[entity][0]:
            latest[entity] = (year, code, ci)

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("openlca.json", json.dumps({"schemaVersion": 5, "source": "OWID_EMBER_ELECTRICITY"}))
        for entity, (year, code, ci_g_per_kwh) in sorted(latest.items()):
            slug = re.sub(r"[^a-z0-9]+", "-", entity.lower()).strip("-")[:72]
            proc_uuid = f"owid-grid-{slug}-{year}"
            geo = code if (code and len(code) <= 8) else entity[:24]
            name = f"Electricity grid carbon intensity - {entity} ({year}, Ember / OWID)"

            # 1 gCO2e / kWh == 1 kgCO2e / MWh
            co2e_kg_per_mwh = float(ci_g_per_kwh)
            exchanges: list[dict[str, object]] = [
                {
                    "isInput": False,
                    "isQuantitativeReference": True,
                    "amount": 1.0,
                    "unit": {"name": "MWh"},
                    "flow": {
                        "name": name,
                        "flowType": "PRODUCT_FLOW",
                        "refUnit": "MWh",
                    },
                }
            ]
            if co2e_kg_per_mwh > 0:
                exchanges.append(
                    {
                        "isInput": False,
                        "isQuantitativeReference": False,
                        "amount": co2e_kg_per_mwh,
                        "unit": {"name": "kg"},
                        "flow": {
                            "name": "Carbon dioxide, fossil",
                            "flowType": "ELEMENTARY_FLOW",
                            "category": "Elementary flows/emission/air",
                            "refUnit": "kg",
                        },
                    }
                )

            proc_doc = {
                "@type": "Process",
                "@id": proc_uuid,
                "name": name,
                "description": (
                    f"Our World in Data / Ember Yearly Electricity Data ({year}, CC BY 4.0): "
                    f"{co2e_kg_per_mwh:.2f} gCO2e/kWh ({co2e_kg_per_mwh:.2f} kg CO2e/MWh) for {entity}."
                ),
                "category": "Energy & Electricity/National & Regional Grids (OWID)",
                "location": {"name": geo, "code": geo},
                "exchanges": exchanges,
            }
            zf.writestr(f"processes/{proc_uuid}.json", json.dumps(proc_doc))
            count += 1

    return count
