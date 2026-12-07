from __future__ import annotations

import pint
from pint.errors import DimensionalityError, UndefinedUnitError

_UNIT_ALIASES: dict[str, str] = {
    "m3": "m**3",
    "m^3": "m**3",
    "nm3": "m**3",
    "cm3": "cm**3",
    "cm^3": "cm**3",
    "kwh": "kWh",
    "mwh": "MWh",
    "wh": "Wh",
    "mj": "MJ",
    "gj": "GJ",
    "kj": "kJ",
    "l": "L",
    "ton": "metric_ton",
    "tons": "metric_ton",
    "tonne": "metric_ton",
    "tonnes": "metric_ton",
    "t": "metric_ton",
    "unit": "item",
    "units": "item",
    "items": "item",
    "pcs": "item",
    "piece": "item",
    "pieces": "item",
    "ea": "item",
    "lb av": "lb",
    "lb": "lb",
    "lbs": "lb",
    "oz av": "oz",
    "cu ft": "ft**3",
    "ft3": "ft**3",
    "gal (us liq)": "gallon",
    "gal": "gallon",
    "sh tn": "short_ton",
    "ton (short)": "short_ton",
    "item(s)": "item",
    "usd": "USD",
    "btu": "Btu",
    "ft2": "ft**2",
    "gal (imp)": "imperial_gallon",
    "gal (us fl)": "gallon",
    "m2": "m**2",
    "m2*a": "m**2 * year",
    "m2a": "m**2 * year",
    "m3*a": "m**3 * year",
    "m3y": "m**3 * year",
    "kmy": "km * year",
    "my": "m * year",
    "p*km": "personkm",
    "personkm": "personkm",
}

_DIMENSION_LABELS: dict[str, str] = {
    "[mass]": "mass",
    "[length] ** 3": "volume",
    "[mass] * [length] ** 2 / [time] ** 2": "energy",
    "[length]": "distance",
    "[length] * [mass]": "transport",
    "[mass] * [length]": "transport",
    "[time]": "time",
    "[count]": "count",
}


class UnitError(ValueError):
    """Base error for unit parsing and conversion issues."""


class UnknownUnitError(UnitError):
    """Raised when a unit string cannot be recognized."""


class IncompatibleUnitsError(UnitError):
    """Raised when converting between physically incompatible dimensions."""


def _build_registry() -> pint.UnitRegistry:
    registry = pint.UnitRegistry()
    registry.define("tkm = metric_ton * kilometer")
    registry.define("kgkm = kilogram * kilometer")
    registry.define("item = [count]")
    registry.define("person = [person]")
    registry.define("personkm = person * kilometer")
    registry.define("USD = [currency]")
    return registry


_UREG = _build_registry()


def normalize_unit(unit: str) -> str:
    """Trim whitespace and normalize common LCA unit shorthand."""
    cleaned = unit.strip()
    if not cleaned:
        raise UnknownUnitError("Unit cannot be empty.")
    return _UNIT_ALIASES.get(cleaned.lower(), cleaned)


def parse_unit(unit: str) -> pint.Unit:
    """Parse a unit string into a Pint Unit with a plain-language error on failure."""
    normalized = normalize_unit(unit)
    try:
        return _UREG.Unit(normalized)
    except (UndefinedUnitError, ValueError, TypeError) as exc:
        raise UnknownUnitError(
            f"Unknown unit '{unit}'. Use standard units such as kg, t, kWh, MJ, m3, L, km, tkm, or item."
        ) from exc


def get_dimension_label(unit: str) -> str:
    """Return a readable dimension name such as 'mass', 'energy', or 'volume'."""
    parsed = parse_unit(unit)
    dim_key = str(parsed.dimensionality)
    return _DIMENSION_LABELS.get(dim_key, dim_key)


def are_compatible(unit_a: str, unit_b: str) -> bool:
    """Return True if two units represent the same physical dimension."""
    parsed_a = parse_unit(unit_a)
    parsed_b = parse_unit(unit_b)
    return parsed_a.is_compatible_with(parsed_b)


def convert(amount: float, from_unit: str, to_unit: str) -> float:
    """Convert a numeric amount between compatible units."""
    parsed_from = parse_unit(from_unit)
    parsed_to = parse_unit(to_unit)
    try:
        quantity = _UREG.Quantity(amount, parsed_from)
        return float(quantity.to(parsed_to).magnitude)
    except DimensionalityError as exc:
        dim_from = get_dimension_label(from_unit)
        dim_to = get_dimension_label(to_unit)
        raise IncompatibleUnitsError(
            f"Cannot convert '{from_unit}' ({dim_from}) to '{to_unit}' ({dim_to})."
        ) from exc
