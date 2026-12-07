from __future__ import annotations

import io
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from ecolens.data_io.printed_electronics import (
    read_directory,
    read_workbook,
    summarize,
    write_jsonld,
)
from ecolens.databases import DatabaseStore, ProcessToDiagramRequest, process_to_diagram
from ecolens.databases.store import _detect_zip_format


def _col(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(ord("A") + rem) + letters
    return letters


def _make_xlsx(sheets: list[tuple[str, list[list[str]]]]) -> bytes:
    shared: list[str] = []
    shared_index: dict[str, int] = {}

    def intern(value: str) -> int:
        if value not in shared_index:
            shared_index[value] = len(shared)
            shared.append(value)
        return shared_index[value]

    sheet_entries: list[str] = []
    rel_entries: list[str] = []
    sheet_xml: dict[str, str] = {}

    for number, (name, rows) in enumerate(sheets, start=1):
        cells: list[str] = []
        for row_number, row in enumerate(rows, start=1):
            row_cells = []
            for col_number, value in enumerate(row):
                if value == "":
                    continue
                ref = f"{_col(col_number)}{row_number}"
                try:
                    float(value)
                    row_cells.append(f'<c r="{ref}"><v>{value}</v></c>')
                except ValueError:
                    row_cells.append(f'<c r="{ref}" t="s"><v>{intern(value)}</v></c>')
            cells.append(f'<row r="{row_number}">{"".join(row_cells)}</row>')

        sheet_xml[f"xl/worksheets/sheet{number}.xml"] = (
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetData>{"".join(cells)}</sheetData></worksheet>'
        )
        sheet_entries.append(
            f'<sheet name="{escape(name)}" sheetId="{number}" r:id="rId{number}"/>'
        )
        rel_entries.append(
            f'<Relationship Id="rId{number}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{number}.xml"/>'
        )

    workbook_xml = (
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets>{"".join(sheet_entries)}</sheets></workbook>'
    )
    rels_xml = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'{"".join(rel_entries)}</Relationships>'
    )
    shared_xml = (
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        + "".join(f"<si><t>{escape(value)}</t></si>" for value in shared)
        + "</sst>"
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        archive.writestr("xl/sharedStrings.xml", shared_xml)
        for path, xml in sheet_xml.items():
            archive.writestr(path, xml)
    return buffer.getvalue()


def _workbook(path: Path) -> Path:
    path.write_bytes(
        _make_xlsx(
            [
                (
                    "A1/1 - Lithography of Au",
                    [
                        ["General Information", "", "", "Sources"],
                        ["Fabrication System A1/1", "", "", "https://example.org/source"],
                        ["Lithography of PVD Cr+Au"],
                        ["1inchx1inch borosilicate substrate (excluded)"],
                        ["Inputs"],
                        ["Flow", "Amount", "Unit", "Information"],
                        ["acetone", "23.535", "g", "30mL"],
                        ["*AZ MIF 726", "40", "g", "40mL"],
                        ["electricity", "13.035", "kWh", "PVD"],
                        ["Outputs"],
                        ["Flow", "Amount", "Unit", "Information"],
                        ["A1/1 - Lithography of Au", "1", "item"],
                        ["carbon dioxide, fossile", "2.5", "kg", "energy"],
                    ],
                ),
                (
                    "Hotplate",
                    [
                        ["General Information"],
                        ["Hotplate SAWATEC HP-150"],
                        ["Inputs"],
                        ["Flow", "Amount", "Unit", "Information"],
                        ["electricity", "3300", "Wh"],
                        ["Outputs"],
                        ["Flow", "Amount", "Unit", "Information"],
                        ["Hotplate SAWATEC HP-150", "1", "h"],
                    ],
                ),
            ]
        )
    )
    return path


def test_read_workbook_parses_sections(tmp_path: Path) -> None:
    processes = read_workbook(_workbook(tmp_path / "machines.xlsx"))
    assert [p.name for p in processes] == [
        "Fabrication System A1/1",
        "Hotplate SAWATEC HP-150",
    ]

    fabrication = processes[0]
    assert fabrication.inputs[1].name == "AZ MIF 726"
    assert fabrication.inputs[0].information == "30mL"
    assert fabrication.outputs[0].amount == 1.0
    assert fabrication.sources == ["https://example.org/source"]

    assert processes[1].inputs[0].unit == "Wh"
    assert processes[1].outputs[0].unit == "h"


def test_summary_counts(tmp_path: Path) -> None:
    processes = read_workbook(_workbook(tmp_path / "machines.xlsx"))
    summary = summarize(processes)
    assert summary["processes"] == 2
    assert summary["inputs"] == 4
    assert summary["outputs"] == 3
    assert summary["elementary_outputs"] == 1


def test_read_directory(tmp_path: Path) -> None:
    (tmp_path / "nested").mkdir()
    _workbook(tmp_path / "one.xlsx")
    _workbook(tmp_path / "nested" / "two.xlsx")
    processes = read_directory(tmp_path)
    assert len(processes) == 4


def test_jsonld_export_is_indexed_and_convertible(tmp_path: Path) -> None:
    processes = read_workbook(_workbook(tmp_path / "machines.xlsx"))
    output = write_jsonld(processes, tmp_path / "iapp.zip")

    assert _detect_zip_format(output) == "olca_jsonld"
    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
        assert "openlca.json" in names
        assert any(name.startswith("processes/") for name in names)
        assert any(name.startswith("flows/") for name in names)

    data_dir = tmp_path / "data"
    databases = data_dir / "databases"
    databases.mkdir(parents=True)
    (databases / output.name).write_bytes(output.read_bytes())

    store = DatabaseStore(data_dir=data_dir)
    listed = {database.id: database for database in store.list_databases()}
    db_id = next(key for key in listed if key.startswith("iapp"))
    assert listed[db_id].process_count == 2

    root = store.get_process(db_id, next(p.process_id for p in store.search_processes("Fabrication System A1/1")))
    diagram = process_to_diagram(
        store,
        ProcessToDiagramRequest(db_id=db_id, process_id=root.process_id, upstream_depth=0),
    )
    assert any(node.name.startswith("Fabrication System A1/1") for node in diagram.nodes)
    assert any(edge.flow == "electricity_grid" for edge in diagram.edges)
