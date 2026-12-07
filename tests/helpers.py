from __future__ import annotations

import io
import zipfile


def make_minimal_xlsx(rows: list[list[str]]) -> bytes:
    """Build a minimal in-memory XLSX workbook bytes payload for test fixtures."""
    shared: list[str] = []
    shared_idx: dict[str, int] = {}

    def intern(val: str) -> int:
        if val not in shared_idx:
            shared_idx[val] = len(shared)
            shared.append(val)
        return shared_idx[val]

    row_xml_parts: list[str] = []
    for r_i, row in enumerate(rows, start=1):
        cells = []
        for c_i, val in enumerate(row):
            col = chr(ord("A") + c_i)
            try:
                float(val)
                is_num = True
            except ValueError:
                is_num = False
            if is_num:
                cells.append(f'<c r="{col}{r_i}"><v>{val}</v></c>')
            else:
                si = intern(val)
                cells.append(f'<c r="{col}{r_i}" t="s"><v>{si}</v></c>')
        row_xml_parts.append(f'<row r="{r_i}">{"".join(cells)}</row>')

    ss_xml = (
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        + "".join(f"<si><t>{s}</t></si>" for s in shared)
        + "</sst>"
    )
    sheet_xml = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        + "".join(row_xml_parts)
        + "</sheetData></worksheet>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/sharedStrings.xml", ss_xml)
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()
