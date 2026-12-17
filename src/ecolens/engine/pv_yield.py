from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class PvGenerationResult(BaseModel):
    """Solar PV annual/lifetime electricity generation and manufacturing carbon intensity."""

    module_area_m2: float
    active_area_factor: float
    active_area_m2: float
    irradiation_kwh_m2_yr: float
    module_efficiency: float
    performance_ratio: float
    lifetime_years: float
    degradation_pct_per_yr: float = 0.0
    annual_year1_kwh: float
    lifetime_kwh: float
    manufacturing_intensity_kg_co2e_per_kwh: Optional[float] = None
    manufacturing_intensity_g_co2e_per_kwh: Optional[float] = None
    formula_str: str
    boundary_note: str
    warnings: list[str] = Field(default_factory=list)


def compute_pv_lifetime_generation(
    *,
    irradiation_kwh_m2_yr: float,
    module_area_m2: float,
    module_efficiency: float,
    active_area_factor: float,
    performance_ratio: float,
    lifetime_years: float,
    degradation_pct_per_yr: float = 0.0,
    cradle_to_gate_gwp_kg_co2e: Optional[float] = None,
) -> PvGenerationResult:
    """Compute PV annual and lifetime electricity output separating module area from active cell area.

    Implements ISO-transparent Eq.: Annual_kWh = I * module_area * active_area_factor * eta * PR,
    and optionally sums year-by-year geometric degradation over service life.
    """
    if irradiation_kwh_m2_yr <= 0 or module_area_m2 <= 0 or lifetime_years <= 0:
        raise ValueError("Irradiation, module area, and lifetime years must be positive.")
    if not (0.0 < module_efficiency <= 1.0):
        raise ValueError("Module efficiency must be in (0, 1] (e.g., 0.195 for 19.5%).")
    if not (0.0 < active_area_factor <= 1.0):
        raise ValueError("Active area factor must be in (0, 1] (e.g., 0.75).")
    if not (0.0 < performance_ratio <= 1.0):
        raise ValueError("Performance ratio must be in (0, 1] (e.g., 0.80).")
    if not (0.0 <= degradation_pct_per_yr < 10.0):
        raise ValueError("Annual degradation rate must be in [0, 10) %/yr.")

    active_area_m2 = module_area_m2 * active_area_factor
    annual_y1 = irradiation_kwh_m2_yr * active_area_m2 * module_efficiency * performance_ratio

    if degradation_pct_per_yr > 0.0:
        rate = degradation_pct_per_yr / 100.0
        whole_years = int(lifetime_years)
        frac = lifetime_years - whole_years
        lifetime_kwh = sum(annual_y1 * ((1.0 - rate) ** yr) for yr in range(whole_years))
        if frac > 1e-9:
            lifetime_kwh += frac * annual_y1 * ((1.0 - rate) ** whole_years)
        deg_note = f" (with {degradation_pct_per_yr:g}%/yr degradation)"
    else:
        lifetime_kwh = annual_y1 * lifetime_years
        deg_note = ""

    intensity_kg: Optional[float] = None
    intensity_g: Optional[float] = None
    if cradle_to_gate_gwp_kg_co2e is not None and lifetime_kwh > 0.0:
        intensity_kg = float(cradle_to_gate_gwp_kg_co2e) / lifetime_kwh
        intensity_g = intensity_kg * 1000.0

    warnings: list[str] = []
    if abs(active_area_factor - 1.0) < 1e-6:
        warnings.append(
            "active_area_factor is 1.0 (full module area treated as active aperture); verify this does not double-count efficiency or mismatch published cell packing factors."
        )

    formula_str = (
        f"{irradiation_kwh_m2_yr:g} kWh/m²/yr × {module_area_m2:g} m² × "
        f"{active_area_factor:g} (active) × {module_efficiency:g} (η) × "
        f"{performance_ratio:g} (PR) × {lifetime_years:g} yr{deg_note} = {lifetime_kwh:,.2f} kWh"
    )
    if intensity_kg is not None and cradle_to_gate_gwp_kg_co2e is not None:
        formula_str += (
            f" | Intensity = {cradle_to_gate_gwp_kg_co2e:g} kg CO2e / {lifetime_kwh:,.2f} kWh "
            f"= {intensity_kg:.4e} kg CO2e/kWh ({intensity_g:.2f} g CO2e/kWh)"
        )

    return PvGenerationResult(
        module_area_m2=module_area_m2,
        active_area_factor=active_area_factor,
        active_area_m2=active_area_m2,
        irradiation_kwh_m2_yr=irradiation_kwh_m2_yr,
        module_efficiency=module_efficiency,
        performance_ratio=performance_ratio,
        lifetime_years=lifetime_years,
        degradation_pct_per_yr=degradation_pct_per_yr,
        annual_year1_kwh=annual_y1,
        lifetime_kwh=lifetime_kwh,
        manufacturing_intensity_kg_co2e_per_kwh=intensity_kg,
        manufacturing_intensity_g_co2e_per_kwh=intensity_g,
        formula_str=formula_str,
        boundary_note=(
            "Cradle-to-gate manufacturing impact divided by lifetime electricity yield represents "
            "manufacturing impact intensity only; do not label as a complete cradle-to-grave footprint "
            "unless transport, installation, O&M, inverter replacement, and end-of-life stages are included."
        ),
        warnings=warnings,
    )
