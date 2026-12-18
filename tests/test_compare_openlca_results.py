from __future__ import annotations

from pathlib import Path
import zipfile

from scripts.compare_openlca_results import compare_openlca_csv, main as compare_main
from scripts.export_for_openlca import export_benchmark_bundle


def test_export_for_openlca_writes_valid_zips_and_blank_csv(tmp_path: Path) -> None:
    csv_path = export_benchmark_bundle(tmp_path)
    assert csv_path.exists()
    rows = compare_openlca_csv(csv_path)
    assert len(rows) == 6
    assert all(r.status == "PENDING" and r.openlca_value is None for r in rows)

    for cid in ("urea_chain", "carbamate_loop", "refinery_mass", "refinery_energy", "refinery_economic", "avoided_credit"):
        zpath = tmp_path / f"{cid}.jsonld.zip"
        assert zpath.exists()
        with zipfile.ZipFile(zpath, "r") as zf:
            names = zf.namelist()
            assert "olca-schema.json" in names
            assert any(n.startswith("processes/") for n in names)
            assert any(n.startswith("product_systems/") for n in names)
            assert any(n.startswith("lcia_methods/") for n in names)


def test_compare_openlca_results_handles_pass_fail_and_pending(tmp_path: Path) -> None:
    sample_csv = tmp_path / "openlca_filled.csv"
    sample_csv.write_text(
        "\n".join(
            [
                "case_id,case,zip_file,product_system,lcia_method,unit,ecolens_value,closed_form_value,brightway_value,openlca_value,tolerance",
                "urea_chain,1. Urea supply chain,urea_chain.jsonld.zip,Bench 1,EF v3.1 Climate Change,kg CO2e,2.14548,2.14548,2.14548,2.1454801,1.0e-06",
                "carbamate_loop,2. Carbamate recycle loop,carbamate_loop.jsonld.zip,Bench 2,EF v3.1 Climate Change,kg CO2e,700,700,700,,1.0e-06",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    rows = compare_openlca_csv(sample_csv)
    assert [r.status for r in rows] == ["PASS", "PENDING"]
    assert compare_main(["--csv", str(sample_csv)]) == 0
    assert compare_main(["--csv", str(sample_csv), "--strict"]) == 1

    fail_csv = tmp_path / "openlca_fail.csv"
    fail_csv.write_text(
        "\n".join(
            [
                "case_id,case,zip_file,product_system,lcia_method,unit,ecolens_value,closed_form_value,brightway_value,openlca_value,tolerance",
                "urea_chain,1. Urea supply chain,urea_chain.jsonld.zip,Bench 1,EF v3.1 Climate Change,kg CO2e,2.14548,2.14548,2.14548,2.20,1.0e-06",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert compare_openlca_csv(fail_csv)[0].status == "FAIL"
    assert compare_main(["--csv", str(fail_csv)]) == 1
