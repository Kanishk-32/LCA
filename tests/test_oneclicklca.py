from __future__ import annotations

from pathlib import Path

from ecolens.data_io.oneclicklca import (
    read_oneclicklca_export,
    summarize,
    write_catalogues,
)

_SAMPLE = (
    "2121d662-b030-414d-a62c-4bb1529cffd2;"
    "18174b4d-452c-4f99-be81-843ee88b5132_7c08195b-a164-424c-b305-7cf357389b67;"
    "1.0;Process: battery module packaging production, Li-ion | "
    "battery module packaging, Li-ion | Cutoff, U;;RoW;;;;;;;;;;;;;;;;;\n"
    "bfa26b15-5340-441e-acb4-0bb19a4028d3;"
    "Direct emission to air: Hydrocarbons, aliphatic, alkanes, unspecified;"
    "1.0;Hydrocarbons, aliphatic, alkanes, unspecified;"
    "Elementary flows/Emission to air/high population density;;;;;;;;;;;;;;;;;\n"
)


def _write(tmp_path: Path) -> Path:
    path = tmp_path / "export.csv"
    path.write_text(_SAMPLE, encoding="utf-8")
    return path


def test_parses_technosphere_and_elementary_rows(tmp_path: Path) -> None:
    rows = read_oneclicklca_export(_write(tmp_path))
    assert len(rows) == 2

    tech, elem = rows
    assert tech.kind == "technosphere"
    assert tech.process_uuid == "18174b4d-452c-4f99-be81-843ee88b5132"
    assert tech.flow_uuid == "7c08195b-a164-424c-b305-7cf357389b67"
    assert tech.process_name == "battery module packaging production, Li-ion"
    assert tech.geography == "RoW"

    assert elem.kind == "elementary"
    assert elem.category == "Elementary flows/Emission to air/high population density"
    assert elem.flow_uuid is None


def test_summary_and_catalogue_files(tmp_path: Path) -> None:
    rows = read_oneclicklca_export(_write(tmp_path))
    summary = summarize(rows)
    assert summary.rows == 2
    assert summary.technosphere_links == 1
    assert summary.elementary_flows == 1
    assert summary.unique_processes == 1

    out = tmp_path / "catalogues"
    paths = write_catalogues(rows, out)
    assert paths["processes"].exists()
    assert paths["flows"].exists()
    assert paths["links"].exists()

    process_lines = paths["processes"].read_text(encoding="utf-8").splitlines()
    assert process_lines[0] == "process_uuid,process_name,geography,link_count"
    assert len(process_lines) == 2

    link_lines = paths["links"].read_text(encoding="utf-8").splitlines()
    assert len(link_lines) == 3
