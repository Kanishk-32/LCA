"""Export EcoLens cross-check benchmark systems as openLCA 2.x JSON-LD `.zip` packages.

Uses `export_diagram_jsonld` for every deterministic case in `scripts/crosscheck_brightway.py`
and writes `expected_results.csv` with closed-form / Brightway reference values and an
intentionally blank `openlca_value` column to be filled after running openLCA 2.x.

Usage:
    python scripts/export_for_openlca.py [--out-dir paper/openlca_exports]
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys
from typing import Optional
import zipfile

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from ecolens.data_io import export_diagram_jsonld
from ecolens.models import ImpactMethod, ProjectDiagram
from scripts.crosscheck_brightway import (
    _case_avoided_credit,
    _case_recycle_loop,
    _case_refinery_allocation,
    _case_urea_chain,
    build_reference_diagrams,
    gwp_method,
)


def _method_payload(method: ImpactMethod, doc: dict) -> tuple[dict, dict]:
    """Build explicit olca-schema ImpactCategory + ImpactMethod entries for openLCA import."""
    if doc.get("impactMethods"):
        m_doc = dict(doc["impactMethods"][0])
        cats = m_doc.get("impactCategories", [])
        if cats:
            c_doc = dict(cats[0])
            m_ref = {
                "@type": "ImpactMethod",
                "@id": m_doc["@id"],
                "name": m_doc["name"],
                "impactCategories": [{"@type": "ImpactCategory", "@id": c_doc["@id"], "name": c_doc["name"]}],
            }
            return c_doc, m_ref

    cat_id = f"cat-{method.id}"
    m_id = f"method-{method.id}"
    flow_lookup = {f["name"]: f for f in doc.get("flows", [])}
    c_doc = {
        "@type": "ImpactCategory",
        "@id": cat_id,
        "name": method.name,
        "refUnit": method.unit,
        "impactFactors": [
            {
                "@type": "ImpactFactor",
                "value": val,
                "flow": {
                    "@type": "Flow",
                    "@id": flow_lookup.get(fid, {}).get("@id", f"flow-{fid}"),
                    "name": fid,
                },
                "unit": {"@type": "Unit", "name": method.get_factor_unit(fid) or "kg"},
            }
            for fid, val in method.factors.items()
        ],
    }
    m_ref = {
        "@type": "ImpactMethod",
        "@id": m_id,
        "name": method.name,
        "impactCategories": [{"@type": "ImpactCategory", "@id": cat_id, "name": method.name}],
    }
    return c_doc, m_ref


def write_openlca_jsonld_zip(diagram: ProjectDiagram, method: ImpactMethod, dest_zip: Path) -> None:
    """Serialize one ProjectDiagram into an openLCA JSON-LD zip package."""
    doc = export_diagram_jsonld(diagram)
    cat_doc, method_doc = _method_payload(method, doc)
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("olca-schema.json", json.dumps({"schemaVersion": 2}, indent=2))
        for flow in doc.get("flows", []):
            zf.writestr(f"flows/{flow['@id']}.json", json.dumps(flow, indent=2))
        for proc in doc.get("processes", []):
            zf.writestr(f"processes/{proc['@id']}.json", json.dumps(proc, indent=2))
        ps = doc.get("productSystem")
        if ps:
            zf.writestr(f"product_systems/{ps['@id']}.json", json.dumps(ps, indent=2))
        zf.writestr(f"lcia_categories/{cat_doc['@id']}.json", json.dumps(cat_doc, indent=2))
        zf.writestr(f"lcia_methods/{method_doc['@id']}.json", json.dumps(method_doc, indent=2))
        zf.writestr("jsonld_bundle.json", json.dumps(doc, indent=2))


def export_benchmark_bundle(out_dir: Path) -> Path:
    """Write openLCA JSON-LD zips for benchmark cases + `expected_results.csv`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    method = gwp_method()
    diagrams = build_reference_diagrams(method)
    fast_rows = [
        _case_urea_chain(method, diagrams["urea_chain"]),
        _case_recycle_loop(method, diagrams["carbamate_loop"]),
        _case_refinery_allocation(method, diagrams["refinery_mass"], "refinery_mass", "3a. Refinery mass allocation", 200.0, 100.0 / 150.0, 300.0, 100.0, 50.0),
        _case_refinery_allocation(method, diagrams["refinery_energy"], "refinery_energy", "3b. Refinery energy allocation", 215.0, 4300.0 / 6500.0, 325.0, 4300.0, 2200.0),
        _case_refinery_allocation(method, diagrams["refinery_economic"], "refinery_economic", "3c. Refinery economic alloc.", 240.0, 200.0 / 250.0, 300.0, 100.0, 50.0),
        _case_avoided_credit(method, diagrams["avoided_credit"]),
    ]
    rows_by_id = {r.case_id: r for r in fast_rows}

    export_ids = [
        "urea_chain",
        "carbamate_loop",
        "refinery_mass",
        "refinery_energy",
        "refinery_economic",
        "avoided_credit",
    ]
    csv_path = out_dir / "expected_results.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "case_id",
                "case",
                "zip_file",
                "product_system",
                "lcia_method",
                "unit",
                "ecolens_value",
                "closed_form_value",
                "brightway_value",
                "openlca_value",
                "tolerance",
            ]
        )
        for cid in export_ids:
            diag = diagrams[cid]
            row = rows_by_id[cid]
            zip_name = f"{cid}.jsonld.zip"
            write_openlca_jsonld_zip(diag, method, out_dir / zip_name)
            bw_str = f"{row.bw2calc_value:.10g}" if row.bw2calc_value is not None else ""
            writer.writerow(
                [
                    cid,
                    row.case,
                    zip_name,
                    diag.project.name,
                    method.name,
                    row.unit,
                    f"{row.ecolens_value:.10g}",
                    f"{row.reference_value:.10g}",
                    bw_str,
                    "",
                    f"{row.tolerance:.1e}",
                ]
            )
    return csv_path


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Export EcoLens benchmark cases as openLCA JSON-LD zips.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=_ROOT / "paper" / "openlca_exports",
        help="Output directory for JSON-LD zip packages and expected_results.csv",
    )
    args = parser.parse_args(argv)
    csv_path = export_benchmark_bundle(args.out_dir)
    print(f"Exported openLCA JSON-LD packages and expected_results.csv -> {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
