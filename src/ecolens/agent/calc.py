from __future__ import annotations

from typing import Mapping

from ecolens.engine.parameters import safe_eval_formula
from ecolens.units.converter import UnitError, convert

_C_ATOMIC_WEIGHT = 12.011
_CO2_MOLAR_WEIGHT = 44.01
_G_PER_TROY_OZ = 31.1034768


def convert_agent_unit(amount: float, from_unit: str, to_unit: str) -> float:
    """Convert unit quantities via EcoLens Pint registry, adding ore-grade & percent helpers."""
    f_clean = (from_unit or "").strip()
    t_clean = (to_unit or "").strip()
    if f_clean == t_clean or not f_clean or not t_clean:
        return float(amount)

    low_f = f_clean.lower()
    low_t = t_clean.lower()

    if low_f == "%" and low_t in {"fraction", "item", "kg/kg"}:
        return float(amount) / 100.0
    if low_f in {"fraction", "item", "kg/kg"} and low_t == "%":
        return float(amount) * 100.0

    # Ore grade conversions: oz/t (troy ounces per metric tonne) <-> g/t
    if low_f == "oz/t" and low_t == "g/t":
        return float(amount) * _G_PER_TROY_OZ
    if low_f == "g/t" and low_t == "oz/t":
        return float(amount) / _G_PER_TROY_OZ

    # Gold mass helpers: troy_oz / oz_t <-> g / kg
    if low_f in {"oz_t", "troy_oz"}:
        grams = float(amount) * _G_PER_TROY_OZ
        return grams if low_t == "g" else convert(grams, "g", t_clean)
    if low_t in {"oz_t", "troy_oz"}:
        grams = float(amount) if low_f == "g" else convert(float(amount), f_clean, "g")
        return grams / _G_PER_TROY_OZ

    try:
        return float(convert(float(amount), f_clean, t_clean))
    except UnitError:
        raise


def stoich_co2_kg(
    *,
    mass_kg: float = 1.0,
    carbon_fraction: float,
    dry_share: float = 1.0,
    oxidation_fraction: float = 1.0,
) -> float:
    """Compute exact stoichiometric fossil CO2 (kg) from carbon oxidation: C + O2 -> CO2."""
    if mass_kg < 0 or carbon_fraction < 0 or dry_share < 0 or oxidation_fraction < 0:
        raise ValueError("Stoichiometry inputs must be non-negative.")
    return (
        float(mass_kg)
        * float(dry_share)
        * float(carbon_fraction)
        * float(oxidation_fraction)
        * (_CO2_MOLAR_WEIGHT / _C_ATOMIC_WEIGHT)
    )


def evaluate_formula(expr: str, env: Mapping[str, float]) -> float:
    """Safely evaluate an engineering formula against explicit numeric parameters."""
    return safe_eval_formula(expr, {k: float(v) for k, v in env.items()})


def gold_ore_metrics(
    *,
    grade_g_per_t: float,
    recovery: float = 0.90,
    strip_ratio: float = 3.0,
    diesel_l_per_t_moved: float = 1.1,
    elec_kwh_per_t_ore: float = 28.0,
    gold_output_kg: float = 1.0,
) -> dict[str, float]:
    """Compute mass-balance and utility demands for primary gold mining per target Au mass."""
    if grade_g_per_t <= 0 or recovery <= 0:
        raise ValueError("Ore grade and recovery must be positive.")
    ore_t = (float(gold_output_kg) * 1000.0) / (float(grade_g_per_t) * float(recovery))
    total_rock_t = ore_t * (1.0 + max(0.0, float(strip_ratio)))
    diesel_l = total_rock_t * max(0.0, float(diesel_l_per_t_moved))
    return {
        "ore_t": ore_t,
        "waste_rock_t": ore_t * max(0.0, float(strip_ratio)),
        "total_rock_t": total_rock_t,
        "diesel_l": diesel_l,
        "diesel_co2_kg": diesel_l * 2.68,
        "electricity_mwh": (ore_t * max(0.0, float(elec_kwh_per_t_ore))) / 1000.0,
        "sodium_cyanide_kg": ore_t * 0.5,
        "quicklime_kg": ore_t * 1.2,
    }
