from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import zipfile


def _clean_float(val: object) -> float | None:
    if val is None:
        return None
    s = str(val).strip().replace("\xa0", "").replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def convert_agribalyse_csv_to_jsonld_zip(csv_bytes: bytes, out_zip: Path) -> int:
    """Convert ADEME AGRIBALYSE 4 Synthèse CSV into an openLCA JSON-LD .zip archive."""
    text = csv_bytes.decode("utf-8-sig", errors="replace")
    first_line = text.splitlines()[0] if text else ""
    delim = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    seen_ids: set[str] = set()

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("openlca.json", json.dumps({"schemaVersion": 5, "source": "AGRIBALYSE_4"}))
        for idx, row in enumerate(reader):
            agb_code = (row.get("Code AGB") or row.get("Code_AGB") or "").strip()
            name = (row.get("LCI Name") or row.get("LCI_Name") or row.get("Nom du Produit en Français") or "").strip()
            if not name:
                continue
            proc_uuid = f"agb4-{agb_code or idx}"
            if proc_uuid in seen_ids:
                proc_uuid = f"{proc_uuid}-{idx}"
            seen_ids.add(proc_uuid)

            group = (row.get("Groupe d'aliment") or row.get("Groupe_d'aliment") or "Food & Agriculture").strip()
            subgroup = (row.get("Sous-groupe d'aliment") or row.get("Sous-groupe_d'aliment") or "").strip()
            fr_name = (row.get("Nom du Produit en Français") or row.get("Nom_du_Produit_en_Français") or "").strip()
            packaging = (row.get("Matériau d'emballage") or "").strip()
            delivery = (row.get("Livraison") or "").strip()
            prep = (row.get("Préparation") or "").strip()
            dqr = (row.get("DQR") or "").strip()

            gwp_total = _clean_float(row.get("Changement climatique"))
            gwp_fossil = _clean_float(row.get("Changement climatique - Fossil"))
            gwp_luluc = _clean_float(row.get("Changement climatique - Land use and Land use change"))
            ef_score = _clean_float(row.get("Score unique EF"))
            water_scarcity = _clean_float(row.get("Épuisement des ressources eau"))
            acidification = _clean_float(row.get("Acidification terrestre et eaux douces"))
            land_use = _clean_float(row.get("Utilisation du sol"))
            energy_res = _clean_float(row.get("Épuisement des ressources énergétiques"))

            co2_fossil_val = gwp_fossil if gwp_fossil is not None else gwp_total

            exchanges: list[dict[str, object]] = [
                {
                    "isInput": False,
                    "isQuantitativeReference": True,
                    "amount": 1.0,
                    "unit": {"name": "kg"},
                    "flow": {
                        "name": name,
                        "flowType": "PRODUCT_FLOW",
                        "refUnit": "kg",
                    },
                }
            ]
            if isinstance(co2_fossil_val, (int, float)) and co2_fossil_val > 0:
                exchanges.append(
                    {
                        "isInput": False,
                        "isQuantitativeReference": False,
                        "amount": float(co2_fossil_val),
                        "unit": {"name": "kg"},
                        "flow": {
                            "name": "Carbon dioxide, fossil",
                            "flowType": "ELEMENTARY_FLOW",
                            "category": "Elementary flows/emission/air",
                            "refUnit": "kg",
                        },
                    }
                )
            if isinstance(gwp_luluc, (int, float)) and gwp_luluc > 0:
                exchanges.append(
                    {
                        "isInput": False,
                        "isQuantitativeReference": False,
                        "amount": float(gwp_luluc),
                        "unit": {"name": "kg"},
                        "flow": {
                            "name": "Carbon dioxide, from soil or biomass stock",
                            "flowType": "ELEMENTARY_FLOW",
                            "category": "Elementary flows/emission/air",
                            "refUnit": "kg",
                        },
                    }
                )

            desc_parts = [
                "ADEME AGRIBALYSE 4 Food & Agriculture LCA",
                f"FR: {fr_name}" if fr_name else "",
                f"Packaging: {packaging}" if packaging else "",
                f"Delivery: {delivery}" if delivery else "",
                f"Preparation: {prep}" if prep else "",
                f"GWP100 total: {gwp_total:.4g} kg CO2 eq/kg" if gwp_total is not None else "",
                f"EF 3.1 Single Score: {ef_score:.4g} mPt/kg" if ef_score is not None else "",
                f"Water deprivation: {water_scarcity:.4g} m3 world eq/kg" if water_scarcity is not None else "",
                f"Acidification: {acidification:.4g} mol H+ eq/kg" if acidification is not None else "",
                f"Land use: {land_use:.4g} Pt/kg" if land_use is not None else "",
                f"Energy resources: {energy_res:.4g} MJ/kg" if energy_res is not None else "",
                f"DQR: {dqr}" if dqr else "",
            ]
            category_path = f"Food & Agriculture/{group}" + (f"/{subgroup}" if subgroup else "")

            proc_doc = {
                "@type": "Process",
                "@id": proc_uuid,
                "name": name,
                "description": "; ".join(p for p in desc_parts if p),
                "category": category_path,
                "location": {"name": "FR", "code": "FR"},
                "exchanges": exchanges,
            }
            zf.writestr(f"processes/{proc_uuid}.json", json.dumps(proc_doc))
            count += 1

    return count
