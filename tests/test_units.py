from __future__ import annotations

import pytest

from ecolens.units import IncompatibleUnitsError, UnknownUnitError, are_compatible, convert


def test_mass_and_energy_conversions() -> None:
    assert convert(1.5, "t", "kg") == pytest.approx(1500.0)
    assert convert(2.0, "ton", "kg") == pytest.approx(2000.0)
    assert convert(1.0, "MWh", "kWh") == pytest.approx(1000.0)
    assert convert(3.6, "MJ", "kWh") == pytest.approx(1.0)
    assert convert(1000.0, "L", "m3") == pytest.approx(1.0)
    assert convert(5.0, "Nm3", "m3") == pytest.approx(5.0)


def test_incompatible_units_raise_error() -> None:
    assert not are_compatible("kg", "kWh")
    with pytest.raises(IncompatibleUnitsError):
        convert(10.0, "kg", "kWh")


def test_unknown_unit_raises_error() -> None:
    with pytest.raises(UnknownUnitError):
        convert(10.0, "bogus_unit", "kg")
