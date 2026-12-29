"""Read parameter values from CSV/XLSX and apply them to an EcoLens project.

This is the native replacement for the openLCA Jython parameter script. It does
not depend on openLCA: it reads a tabular file, updates the project's
``parameters`` list, and lets the caller recalculate with the normal engine.
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from ecolens.data_io.importers import _parse_xlsx_rows, parse_locale_float
from ecolens.models import ProjectDiagram

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_NAME_KEYS = ("parameter_name", "name", "parameter")
_VALUE_KEYS = ("value", "parameter_value", "amount")
_MIN_KEYS = ("min_value", "minimum", "lower_bound", "min")
_MAX_KEYS = ("max_value", "maximum", "upper_bound", "max")
_UNIT_KEYS = ("unit", "parameter_unit")
_DESC_KEYS = ("description", "notes", "comment")


class ParameterImportError(ValueError):
    """Raised when a parameter file cannot be interpreted safely."""


class ParameterImportRow(BaseModel):
    """One parameter override read from a CSV/XLSX workbook."""

    name: str
    value: float
    unit: Optional[str] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    description: Optional[str] = None
    row_number: int = 0


def _norm_header(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (value or "").strip().lower()).strip("_")


def _clean_row(raw: dict[str, str]) -> dict[str, str]:
    return {
        _norm_header(str(key)): (str(val).strip() if val is not None else "")
        for key, val in raw.items()
        if key is not None
    }


def _first(row: dict[str, str], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = row.get(key)
        if value:
            return value
    return ""


def _parse_number(
    raw: str,
    field: str,
    row_number: int,
    *,
    decimal_comma: Optional[bool] = None,
) -> float:
    import math

    text = raw.strip()
    if not text:
        raise ParameterImportError(f"Row {row_number}: missing {field}.")
    try:
        candidate = parse_locale_float(text, decimal_comma=decimal_comma)
    except ValueError:
        candidate = None
    if candidate is None or not math.isfinite(candidate):
        raise ParameterImportError(
            f"Row {row_number}: {field} '{raw}' is not a valid finite number."
        )
    return candidate


def _optional_number(
    raw: str,
    field: str,
    row_number: int,
    *,
    decimal_comma: Optional[bool] = None,
) -> Optional[float]:
    return (
        _parse_number(raw, field, row_number, decimal_comma=decimal_comma)
        if raw.strip()
        else None
    )


def _csv_dialect(text: str) -> csv.Dialect:
    try:
        return csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
    except csv.Error:
        return csv.excel


def _rows_from_csv_text(text: str) -> list[dict[str, str]]:
    if not text.strip():
        return []
    dialect = _csv_dialect(text)
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        return []
    rows = []
    for raw in reader:
        cleaned = _clean_row(raw)
        if any(cleaned.values()):
            rows.append(cleaned)
    return rows


def _decimal_comma_hint(text: str) -> Optional[bool]:
    delimiter = getattr(_csv_dialect(text), "delimiter", ",")
    if delimiter == ";":
        return True
    if delimiter == ",":
        return False
    return None


def _rows_from_csv(path: Path) -> list[dict[str, str]]:
    return _rows_from_csv_text(path.read_text(encoding="utf-8-sig"))


def _rows_from_xlsx_bytes(raw_bytes: bytes) -> list[dict[str, str]]:
    return [_clean_row(row) for row in _parse_xlsx_rows(raw_bytes)]


def _rows_from_xlsx(path: Path) -> list[dict[str, str]]:
    return _rows_from_xlsx_bytes(path.read_bytes())


def read_parameter_rows(path: Path) -> list[ParameterImportRow]:
    """Read parameter rows from a CSV or XLSX file.

    Required columns: a parameter name and a value. Optional columns:
    ``unit``, ``min_value``, ``max_value``, ``description``. openLCA-specific
    UUID/scope columns are accepted but ignored.
    """
    suffix = path.suffix.lower()
    decimal_comma: Optional[bool] = None
    if suffix in {".xlsx", ".xlsm"}:
        raw_rows = _rows_from_xlsx(path)
    elif suffix in {".csv", ".tsv", ".txt"}:
        text = path.read_text(encoding="utf-8-sig")
        raw_rows = _rows_from_csv_text(text)
        decimal_comma = _decimal_comma_hint(text)
    else:
        raise ParameterImportError(
            f"Unsupported parameter file '{path.name}'. Use .csv, .tsv, or .xlsx."
        )
    return _parse_parameter_rows(raw_rows, source=path.name, decimal_comma=decimal_comma)


def read_parameter_rows_bytes(filename: str, raw_bytes: bytes) -> list[ParameterImportRow]:
    """Read parameter rows from an uploaded CSV/XLSX payload."""
    suffix = Path(filename).suffix.lower()
    decimal_comma: Optional[bool] = None
    if suffix in {".xlsx", ".xlsm"}:
        raw_rows = _rows_from_xlsx_bytes(raw_bytes)
    elif suffix in {".csv", ".tsv", ".txt"}:
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        raw_rows = _rows_from_csv_text(text)
        decimal_comma = _decimal_comma_hint(text)
    else:
        raise ParameterImportError(
            f"Unsupported parameter file '{filename}'. Use .csv, .tsv, or .xlsx."
        )
    return _parse_parameter_rows(raw_rows, source=filename, decimal_comma=decimal_comma)


def _parse_parameter_rows(
    raw_rows: list[dict[str, str]],
    source: str,
    *,
    decimal_comma: Optional[bool] = None,
) -> list[ParameterImportRow]:
    if not raw_rows:
        raise ParameterImportError(f"No parameter rows found in '{source}'.")

    if not any(_first(row, _NAME_KEYS) for row in raw_rows):
        raise ParameterImportError(
            "No parameter name column found. Expected one of: "
            + ", ".join(_NAME_KEYS)
            + "."
        )

    parsed: list[ParameterImportRow] = []
    for idx, row in enumerate(raw_rows, start=2):
        name = _first(row, _NAME_KEYS)
        if not name:
            continue
        if not _NAME_RE.match(name):
            raise ParameterImportError(
                f"Row {idx}: invalid parameter name '{name}'. "
                "Use letters, digits, and underscores, starting with a letter or underscore."
            )
        value_text = _first(row, _VALUE_KEYS)
        value = _parse_number(value_text, "value", idx, decimal_comma=decimal_comma)
        min_value = _optional_number(
            _first(row, _MIN_KEYS), "min_value", idx, decimal_comma=decimal_comma
        )
        max_value = _optional_number(
            _first(row, _MAX_KEYS), "max_value", idx, decimal_comma=decimal_comma
        )
        if min_value is not None and max_value is not None and min_value > max_value:
            raise ParameterImportError(
                f"Row {idx}: min_value ({min_value}) is greater than max_value ({max_value})."
            )
        parsed.append(
            ParameterImportRow(
                name=name,
                value=value,
                unit=_first(row, _UNIT_KEYS) or None,
                min_value=min_value,
                max_value=max_value,
                description=_first(row, _DESC_KEYS) or None,
                row_number=idx,
            )
        )

    if not parsed:
        raise ParameterImportError(f"No usable parameter rows found in '{source}'.")
    return parsed


def apply_parameter_rows(
    diagram: ProjectDiagram,
    rows: list[ParameterImportRow],
) -> tuple[ProjectDiagram, list[str]]:
    """Return a copy of ``diagram`` with parameter values applied.

    Existing parameters keep unspecified fields; new parameters are appended.
    A warning is returned when a value falls outside its declared min/max.
    """
    payload = diagram.model_dump(by_alias=True, exclude_none=True)
    params: list[dict] = [dict(p) for p in payload.get("parameters", [])]
    index = {p["name"]: i for i, p in enumerate(params)}
    warnings: list[str] = []

    for row in rows:
        if row.name in index:
            param = params[index[row.name]]
            param["value"] = row.value
            if row.unit is not None:
                param["unit"] = row.unit
            if row.min_value is not None:
                param["min_value"] = row.min_value
            if row.max_value is not None:
                param["max_value"] = row.max_value
            if row.description is not None:
                param["description"] = row.description
        else:
            param = {"name": row.name, "value": row.value}
            if row.unit is not None:
                param["unit"] = row.unit
            if row.min_value is not None:
                param["min_value"] = row.min_value
            if row.max_value is not None:
                param["max_value"] = row.max_value
            if row.description is not None:
                param["description"] = row.description
            params.append(param)
            index[row.name] = len(params) - 1

        low = param.get("min_value")
        high = param.get("max_value")
        if low is not None and row.value < low:
            warnings.append(
                f"Parameter '{row.name}' value {row.value} is below min_value {low}."
            )
        if high is not None and row.value > high:
            warnings.append(
                f"Parameter '{row.name}' value {row.value} is above max_value {high}."
            )

    payload["parameters"] = params
    return ProjectDiagram.model_validate(payload), warnings
