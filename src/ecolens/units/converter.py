from __future__ import annotations

import pint
from pint.errors import DimensionalityError, UndefinedUnitError

# Normal conditions used for Nm3 <-> actual m3 conversions (DIN 1343 / ISO 13443).
NORMAL_TEMPERATURE_K = 273.15
NORMAL_PRESSURE_PA = 101325.0

_UNIT_ALIASES: dict[str, str] = {
    "m3": "m**3",
    "m^3": "m**3",
    "nm3": "normal_m3",
    "normal m3": "normal_m3",
    "n m3": "normal_m3",
    "scm": "normal_m3",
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
    "short ton": "short_ton",
    "shortton": "short_ton",
    "us ton": "short_ton",
    "long ton": "long_ton",
    "ton (long)": "long_ton",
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
    "[currency]": "currency",
    "[person]": "persons",
    "[person] * [length]": "person-distance",
    "[mass] * [length] ** 2 / [time] ** 3": "power",
    "[substance]": "amount of substance",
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
    # A normal cubic metre is one cubic metre of gas at 0 C and 101.325 kPa. It is
    # registered as its own unit so a normal-volume exchange can be told apart from
    # an actual-volume one; convert_gas_volume() applies the ideal-gas correction.
    registry.define("normal_m3 = meter ** 3 = Nm3 = nm3")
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


def is_normal_volume(unit: str) -> bool:
    """Return True when the unit denotes gas volume at normal conditions (0 C, 101.325 kPa)."""
    return normalize_unit(unit) == "normal_m3"


def convert_gas_volume(
    amount: float,
    from_unit: str,
    to_unit: str,
    *,
    temperature_c: float = 20.0,
    pressure_pa: float = NORMAL_PRESSURE_PA,
) -> float:
    """Convert between normal cubic metres and actual cubic metres at a stated state.

    ``convert`` treats Nm3 and m3 as the same dimension, which is right at normal
    conditions but wrong for a gas metered hot or compressed: 1 Nm3 occupies
    ``T/273.15 * 101325/P`` actual cubic metres. Use this helper whenever a
    stream's temperature or pressure is known.
    """
    if pressure_pa <= 0:
        raise UnitError("Gas pressure must be positive.")
    if temperature_c <= -273.15:
        raise UnitError("Gas temperature must be above absolute zero.")
    base = convert(amount, from_unit, "m3")
    state_factor = (temperature_c + 273.15) / NORMAL_TEMPERATURE_K * NORMAL_PRESSURE_PA / pressure_pa
    if is_normal_volume(from_unit) and not is_normal_volume(to_unit):
        volume_m3 = base * state_factor
    elif is_normal_volume(to_unit) and not is_normal_volume(from_unit):
        volume_m3 = base / state_factor
    else:
        volume_m3 = base
    return convert(volume_m3, "m3", to_unit)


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
