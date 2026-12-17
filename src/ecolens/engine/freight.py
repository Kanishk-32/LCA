from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class FreightCalculationResult(BaseModel):
    """Transparent freight emission calculation with route, mass, load factor, and source trace."""

    mode: str
    basis: Literal["tonne_km", "vehicle_km"]
    direction: Literal["inbound", "internal", "outbound"] = "outbound"
    origin: str = ""
    destination: str = ""
    distance_km: float
    mass_tonnes: Optional[float] = None
    includes_packaging: bool = True
    load_factor: float = 1.0
    empty_return_factor: float = 1.0
    emission_factor: float
    emission_factor_unit: str
    emissions_kg_co2e: float
    is_estimate: bool = False
    formula_str: str
    warnings: list[str] = Field(default_factory=list)


def compute_freight_emissions(
    *,
    distance_km: float,
    emission_factor: float,
    basis: Literal["tonne_km", "vehicle_km"] = "tonne_km",
    mass_tonnes: Optional[float] = None,
    mode: str = "road_truck",
    direction: Literal["inbound", "internal", "outbound"] = "outbound",
    origin: str = "",
    destination: str = "",
    includes_packaging: bool = True,
    load_factor: float = 1.0,
    empty_return_factor: float = 1.0,
    is_estimate: bool = False,
) -> FreightCalculationResult:
    """Compute freight GHG emissions in kg CO2e using either tonne-km or vehicle-km basis."""
    if distance_km < 0 or emission_factor < 0:
        raise ValueError("Distance and emission factor must be non-negative.")
    if not (0.0 < load_factor <= 1.0):
        raise ValueError("Load factor must be in (0, 1].")
    if empty_return_factor < 1.0 or empty_return_factor > 2.0:
        raise ValueError("Empty return factor must be in [1.0, 2.0] (1.0=one-way, 2.0=empty backhaul).")

    warnings: list[str] = []
    if not origin.strip() or not destination.strip():
        warnings.append("Origin and destination not specified; route distance cannot be independently audited.")
    if is_estimate:
        warnings.append("Freight parameters are flagged as an estimate/illustrative assumption; replace with logistics records.")

    if basis == "tonne_km":
        if mass_tonnes is None or mass_tonnes <= 0:
            raise ValueError("mass_tonnes must be positive when calculating tonne_km emissions.")
        emissions = float(mass_tonnes) * float(distance_km) * float(emission_factor) * float(empty_return_factor)
        ef_unit = "kg CO2e/tonne-km"
        ret_note = f" × {empty_return_factor:g} (return)" if empty_return_factor > 1.0 else ""
        formula_str = (
            f"{mass_tonnes:g} t × {distance_km:g} km × {emission_factor:g} kg CO2e/tkm{ret_note} "
            f"= {emissions:.4g} kg CO2e"
        )
    else:
        effective_dist = float(distance_km) * float(empty_return_factor) / float(load_factor)
        emissions = effective_dist * float(emission_factor)
        ef_unit = "kg CO2e/vehicle-km"
        formula_str = (
            f"({distance_km:g} km × {empty_return_factor:g} return / {load_factor:g} load) × "
            f"{emission_factor:g} kg CO2e/vkm = {emissions:.4g} kg CO2e"
        )

    return FreightCalculationResult(
        mode=mode,
        basis=basis,
        direction=direction,
        origin=origin,
        destination=destination,
        distance_km=float(distance_km),
        mass_tonnes=mass_tonnes,
        includes_packaging=includes_packaging,
        load_factor=float(load_factor),
        empty_return_factor=float(empty_return_factor),
        emission_factor=float(emission_factor),
        emission_factor_unit=ef_unit,
        emissions_kg_co2e=emissions,
        is_estimate=is_estimate,
        formula_str=formula_str,
        warnings=warnings,
    )
