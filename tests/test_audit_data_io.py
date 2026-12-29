from __future__ import annotations

import io
import math
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import pytest

from ecolens.data_io import get_blueprint, get_template
from ecolens.data_io.importers import (
    _parse_xlsx_rows,
    parse_locale_float,
    parse_tabular_activity_bytes,
    read_zip_member_bounded,
    safe_iter_xml_elements,
    safe_xml_fromstring,
)
from ecolens.data_io.parameters import ParameterImportError, _parse_number, read_parameter_rows_bytes
from ecolens.data_io.printed_electronics import _parse_amount, read_workbook
from ecolens.databases.desnz import _read_sheet_rows
from ecolens.databases.ecospold1 import parse_ecospold1_xml
from ecolens.databases.ilcd import iter_ilcd_processes
from ecolens.databases.lcia_results_xlsx import parse_bafu_lcia_results_zip
from ecolens.databases.store import DatabaseStore


def _zip_bytes(entries: dict[str, bytes | str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


_BILLION_LAUGHS = (
    b'<?xml version="1.0"?>'
    b'<!DOCTYPE lolz ['
    b'  <!ENTITY lol "lol">'
    b'  <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;">'
    b']>'
    b'<lolz>&lol2;</lolz>'
)

_UTF16_DTD = (
    '<?xml version="1.0" encoding="UTF-16"?>'
    '<!DOCTYPE foo [<!ENTITY a "b">]>'
    '<foo>&a;</foo>'
).encode("utf-16")

_LATIN1_DTD = (
    '<?xml version="1.0" encoding="ISO-8859-1"?>'
    '<!DOCTYPE foo SYSTEM "file:///etc/passwd">'
    '<foo/>'
).encode("latin-1")


# --- B6: EU / US numeric parsing ---


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,56", 1234.56),
        ("-1.234,56", -1234.56),
        ("+1.234,56", 1234.56),
        ("1.234.567,89", 1234567.89),
        ("1,234.56", 1234.56),
        ("1,234,567.89", 1234567.89),
        ("1,23,456.78", 123456.78),
        ("1,234", 1234.0),
        ("1,234,567", 1234567.0),
        ("1.234.567", 1234567.0),
        ("1.234", 1.234),
        ("2,5", 2.5),
        ("0,125", 0.125),
        ("-0,005", -0.005),
        ("+0,125", 0.125),
        ("1.234,56e2", 123456.0),
        ("1,234.56e2", 123456.0),
    ],
)
def test_parse_locale_float_and_parameters(raw: str, expected: float) -> None:
    assert parse_locale_float(raw) == pytest.approx(expected)
    assert _parse_number(raw, "value", 2) == pytest.approx(expected)


@pytest.mark.parametrize("raw", ["1.234,56,78", "1,234.56.78", "1.2.3", "nan", "inf", "-inf", ""])
def test_parameters_rejects_malformed_and_non_finite(raw: str) -> None:
    with pytest.raises(ParameterImportError):
        _parse_number(raw, "value", 2)


def test_importers_and_parameters_parse_eu_csv() -> None:
    params = read_parameter_rows_bytes("p.csv", b"name;value\nrate;1.234,56\n")
    assert params[0].value == pytest.approx(1234.56)

    activity_csv_comma = (
        'from,to,flow,amount,unit\n'
        'Grid,Plant,electricity,"1.234,56",kWh\n'
        'Gas,Plant,natural_gas,"1.234.567,89",m3\n'
        'Water,Plant,water,"1,234,567.89",kg\n'
        'Bad,Plant,steam,"1.234,56,78",kg\n'
    ).encode("utf-8")
    res = parse_tabular_activity_bytes("eu.csv", activity_csv_comma)
    amounts = {r.flow: r.amount for r in res.rows}
    assert amounts["electricity"] == pytest.approx(1234.56)
    assert amounts["natural_gas"] == pytest.approx(1234567.89)
    assert amounts["water"] == pytest.approx(1234567.89)
    assert any("1.234,56,78" in w for w in res.warnings)


def test_printed_electronics_parse_amount_handles_eu_decimal() -> None:
    assert _parse_amount("2,5") == pytest.approx(2.5)
    assert _parse_amount("1.234,56") == pytest.approx(1234.56)
    assert _parse_amount("1,234") == pytest.approx(1234.0)
    assert _parse_amount("nan") is None
    assert _parse_amount("inf") is None


# --- B15: Safe XML & bounded ZIP helpers ---


@pytest.mark.parametrize("payload", [_BILLION_LAUGHS, _UTF16_DTD, _LATIN1_DTD])
def test_safe_xml_fromstring_blocks_dtd_and_entities(payload: bytes) -> None:
    with pytest.raises(ValueError, match="DTD/entity"):
        safe_xml_fromstring(payload)


def test_safe_xml_fromstring_size_cap_and_parse_error() -> None:
    with pytest.raises(ValueError, match="size limit"):
        safe_xml_fromstring(b"<root>" + b"a" * 100 + b"</root>", max_bytes=50)
    with pytest.raises(ET.ParseError):
        safe_xml_fromstring(b"<unclosed>")


def test_safe_xml_fromstring_preserves_namespaces() -> None:
    raw = (
        b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        b'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        b'<sheet name="S1" r:id="rId1"><c r="A1"><v>42</v></c></sheet></worksheet>'
    )
    safe = safe_xml_fromstring(raw)
    std = ET.fromstring(raw)
    assert safe.tag == std.tag
    assert safe[0].attrib == std[0].attrib
    assert safe.find(".//{*}v") is not None
    assert safe.find(".//{*}v").text == "42"


def test_read_zip_member_bounded_enforces_member_and_total_caps() -> None:
    # ~500 KiB of repetitive zeros compresses to <2 KiB
    raw = _zip_bytes({"a.xml": b"0" * (500 * 1024), "b.xml": b"1" * (500 * 1024)})
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        with pytest.raises(ValueError, match="uncompressed size limit"):
            read_zip_member_bounded(zf, "a.xml", max_member_bytes=128 * 1024)

        budget = [0]
        data = read_zip_member_bounded(zf, "a.xml", max_member_bytes=600 * 1024, budget=budget, max_total_bytes=700 * 1024)
        assert len(data) == 500 * 1024
        with pytest.raises(ValueError, match="total uncompressed size limit"):
            read_zip_member_bounded(zf, "b.xml", max_member_bytes=600 * 1024, budget=budget, max_total_bytes=700 * 1024)


def test_safe_iter_xml_elements_streams_and_guards() -> None:
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    good = (
        f'<worksheet xmlns="{ns}"><sheetData>'
        '<row r="1"><c r="A1" t="inlineStr"><is><t>Header</t></is></c></row>'
        '<row r="2"><c r="A2"><v>3.14</v></c></row>'
        "</sheetData></worksheet>"
    ).encode("utf-8")
    rows = list(safe_iter_xml_elements(io.BytesIO(good), {"row"}, max_bytes=1024 * 1024))
    assert len(rows) == 2
    assert rows[0].tag == f"{{{ns}}}row"
    assert rows[1].find(".//{*}v").text == "3.14"

    with pytest.raises(ValueError, match="DTD/entity"):
        list(safe_iter_xml_elements(io.BytesIO(_UTF16_DTD), {"foo"}))

    with pytest.raises(ValueError, match="uncompressed size limit"):
        list(safe_iter_xml_elements(io.BytesIO(good), {"row"}, max_bytes=32))


# --- B15 integration across all affected parsers ---


def test_importers_and_desnz_reject_dtd_xlsx() -> None:
    evil_ss = _zip_bytes({"xl/sharedStrings.xml": _BILLION_LAUGHS, "xl/worksheets/sheet1.xml": b"<worksheet/>"})
    with pytest.raises(ValueError, match="DTD/entity"):
        _parse_xlsx_rows(evil_ss)
    with pytest.raises(ValueError, match="DTD/entity"):
        _read_sheet_rows(evil_ss, sheet_index=0)


def test_desnz_handles_bad_shared_string_index() -> None:
    xlsx = _zip_bytes(
        {
            "xl/sharedStrings.xml": b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>ok</t></si></sst>',
            "xl/worksheets/sheet1.xml": (
                b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                b'<sheetData><row r="1">'
                b'<c r="A1" t="s"><v>0</v></c>'
                b'<c r="B1" t="s"><v>-1</v></c>'
                b'<c r="C1" t="s"><v>not_an_int</v></c>'
                b"</row></sheetData></worksheet>"
            ),
        }
    )
    rows = _read_sheet_rows(xlsx, sheet_index=0)
    assert rows == [["ok", "", ""]]


def test_printed_electronics_rejects_dtd_workbook(tmp_path: Path) -> None:
    wb_path = tmp_path / "evil.xlsx"
    wb_path.write_bytes(_zip_bytes({"xl/workbook.xml": _BILLION_LAUGHS, "xl/_rels/workbook.xml.rels": b"<Relationships/>"}))
    with pytest.raises(ValueError, match="DTD/entity"):
        read_workbook(wb_path)


def test_ecospold1_rejects_dtd_xml() -> None:
    with pytest.raises(ValueError, match="DTD/entity"):
        parse_ecospold1_xml(_BILLION_LAUGHS, "p1")


def test_ilcd_raises_on_dtd_but_skips_malformed_xml(tmp_path: Path) -> None:
    evil_zip = tmp_path / "evil_ilcd.zip"
    evil_zip.write_bytes(_zip_bytes({"processes/p1.xml": _BILLION_LAUGHS}))
    with pytest.raises(ValueError, match="DTD/entity"):
        list(iter_ilcd_processes(evil_zip, "evil"))

    bad_zip = tmp_path / "bad_ilcd.zip"
    bad_zip.write_bytes(_zip_bytes({"processes/p1.xml": b"<broken"}))
    assert list(iter_ilcd_processes(bad_zip, "bad")) == []


def test_lcia_results_xlsx_parses_valid_and_rejects_dtd(tmp_path: Path) -> None:
    evil_inner = _zip_bytes({"xl/worksheets/sheet2.xml": _BILLION_LAUGHS})
    evil_outer = tmp_path / "evil_bafu.zip"
    evil_outer.write_bytes(_zip_bytes({"results.xlsx": evil_inner}))
    with pytest.raises(ValueError, match="DTD/entity"):
        parse_bafu_lcia_results_zip(evil_outer)

    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    good_inner = _zip_bytes(
        {
            "xl/sharedStrings.xml": (
                f'<sst xmlns="{ns}"><si><t>Product</t></si><si><t>GWP</t></si>'
                f'<si><t>Steel - GLO</t></si><si><t>kg</t></si></sst>'
            ).encode("utf-8"),
            "xl/worksheets/sheet2.xml": (
                f'<worksheet xmlns="{ns}"><sheetData>'
                '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
                '<row r="2"><c r="A2" t="s"><v>0</v></c><c r="B2"/><c r="C2"/><c r="D2"/><c r="E2" t="s"><v>1</v></c></row>'
                '<row r="3"><c r="A3" t="s"><v>2</v></c><c r="B3"/><c r="C3"/><c r="D3" t="s"><v>3</v></c><c r="E3"><v>2.5</v></c></row>'
                "</sheetData></worksheet>"
            ).encode("utf-8"),
        }
    )
    good_outer = tmp_path / "good_bafu.zip"
    good_outer.write_bytes(_zip_bytes({"results.xlsx": good_inner}))
    parsed = parse_bafu_lcia_results_zip(good_outer)
    assert math.isclose(parsed[("Steel - GLO", "kg")]["GWP"], 2.5)


# --- Extra security hardening ---


def test_library_rejects_path_traversal() -> None:
    with pytest.raises(FileNotFoundError):
        get_template("../../pyproject")
    with pytest.raises(FileNotFoundError):
        get_blueprint("../../pyproject")


def test_store_import_zip_rejects_backslash_traversal(tmp_path: Path) -> None:
    store = DatabaseStore(data_dir=tmp_path)
    good_zip = _zip_bytes({"openlca.json": b"{}", "processes/p1.json": b'{"@id":"p1","name":"Test","exchanges":[]}'})
    info = store.import_zip_bytes("..\\..\\safe_db.zip", good_zip)
    assert info.source_file == "safe_db.zip"
    assert not any("\\" in p.name for p in tmp_path.rglob("*"))


def test_store_import_removes_rejected_live_archive_after_index_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = DatabaseStore(data_dir=tmp_path)
    store.databases_dir.mkdir(parents=True, exist_ok=True)
    (store.databases_dir / "placeholder.zip").write_bytes(b"not a zip archive")
    assert store._active_sqlite_path() == store.index_path

    rejected_zip = _zip_bytes({"meta.info": b"{}", "openlca.json": b"{}"})

    def _reject(*_args, **_kwargs):
        raise ValueError("rejected archive payload")

    monkeypatch.setattr(store, "_index_zip_archive", _reject)
    with pytest.raises(ValueError, match="rejected archive payload"):
        store.import_zip_bytes("rejected.zip", rejected_zip)
    assert not (store.databases_dir / "rejected.zip").exists()
    # The store recovers and can index again instead of replaying the failure.
    monkeypatch.undo()
    store.ensure_indexed()



def test_parameter_rows_respect_csv_decimal_hints() -> None:
    eu = read_parameter_rows_bytes("params.csv", b"name;value\nrate;0,125\nbulk;1,125\n")
    assert [r.value for r in eu] == pytest.approx([0.125, 1.125])

    us = read_parameter_rows_bytes("params.csv", b'name,value\nrate,"1,125"\n')
    assert us[0].value == pytest.approx(1125.0)


def test_activity_csv_semicolon_hint_parses_decimal_comma() -> None:
    raw = b"from;to;flow;amount;unit\nGrid;Plant;electricity;1,125;kWh\n"
    res = parse_tabular_activity_bytes("eu_semi.csv", raw)
    assert res.rows[0].amount == pytest.approx(1.125)


def test_lcia_results_xlsx_handles_sparse_cell_references(tmp_path: Path) -> None:
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    inner = _zip_bytes(
        {
            "xl/sharedStrings.xml": (
                f'<sst xmlns="{ns}"><si><t>Product</t></si><si><t>GWP</t></si>'
                f'<si><t>Aluminium - RER</t></si><si><t>kg</t></si></sst>'
            ).encode("utf-8"),
            "xl/worksheets/sheet2.xml": (
                f'<worksheet xmlns="{ns}"><sheetData>'
                '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
                '<row r="2"><c r="A2" t="s"><v>0</v></c><c r="E2" t="s"><v>1</v></c></row>'
                '<row r="3"><c r="A3" t="s"><v>2</v></c><c r="D3" t="s"><v>3</v></c><c r="E3"><v>7.5</v></c></row>'
                "</sheetData></worksheet>"
            ).encode("utf-8"),
        }
    )
    outer = tmp_path / "sparse_bafu.zip"
    outer.write_bytes(_zip_bytes({"results.xlsx": inner}))
    parsed = parse_bafu_lcia_results_zip(outer)
    assert parsed[("Aluminium - RER", "kg")]["GWP"] == pytest.approx(7.5)


def test_db_exchange_conversion_uses_flow_name_alias() -> None:
    from ecolens.databases.product_system import _convert_db_exchange_amount

    assert _convert_db_exchange_amount(2.0, "m3", "kg", "water", "Supply Co") == pytest.approx(2000.0)
