from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Optional

from ecolens.config import default_grid_region
from ecolens.data_io.paths import get_data_dir
from ecolens.units import UnitError, convert

logger = logging.getLogger(__name__)


class UnknownRegionError(ValueError):
    """Raised when a grid region id is not in the starter grid_factors.csv."""


class GridFactor:
    """CO2-equivalent intensity of a power grid, in kg CO2e per kWh."""

    def __init__(
        self,
        region: str,
        co2_per_mwh: float,
        source: Optional[str],
        data_type: Optional[str] = None,
        license: Optional[str] = None,
    ):
        self.region = region
        self.co2_per_mwh = float(co2_per_mwh)
        self.co2_per_kwh = self.co2_per_mwh / 1000.0
        self.source = source
        self.data_type = data_type
        self.license = license


def _data_default_region(factors: dict[str, "GridFactor"]) -> str:
    """Pick a default region from the loaded data instead of a magic literal."""
    if not factors:
        return "global_fossil"
    if "global_fossil" in factors:
        return "global_fossil"
    return sorted(factors)[0]


def get_grid_region() -> str:
    """Return the active grid region id, from env, config, or the data default."""
    env_region = default_grid_region()
    if env_region:
        return env_region
    return _data_default_region(load_grid_factors())


def get_grid_region_factor() -> GridFactor:
    """Return the GridFactor for the active region, falling back to the data default."""
    region = get_grid_region()
    try:
        return grid_factor_for_region(region)
    except UnknownRegionError:
        factors = load_grid_factors()
        if not factors:
            raise UnknownRegionError("No grid regions loaded from grid_factors.csv.")
        fallback = _data_default_region(factors)
        logger.warning(
            "Unknown grid region '%s'; falling back to '%s' (%s kg CO2e/MWh). "
            "Set ECOLENS_GRID_REGION or project.grid_region to a listed region.",
            region,
            fallback,
            factors[fallback].co2_per_mwh,
        )
        return factors[fallback]


def get_available_grid_regions(data_dir: Optional[Path] = None) -> list[str]:
    """Return the sorted list of available grid region ids."""
    return sorted(load_grid_factors(data_dir).keys())


def load_grid_factors(data_dir: Optional[Path] = None) -> dict[str, GridFactor]:
    """Load regional grid emission factors from data/starter/grid_factors.csv."""
    root = get_data_dir(data_dir)
    csv_path = root / "starter" / "grid_factors.csv"
    factors: dict[str, GridFactor] = {}
    if not csv_path.exists():
        return factors
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            region = row["region"].strip()
            try:
                co2_per_mwh = float(row["co2_per_mwh"])
            except (TypeError, ValueError):
                continue
            factors[region] = GridFactor(
                region,
                co2_per_mwh,
                row.get("source"),
                data_type=(row.get("data_type") or None),
                license=(row.get("license") or None),
            )
    return factors


def grid_factor_for_region(region: str) -> GridFactor:
    factors = load_grid_factors()
    if region not in factors:
        raise UnknownRegionError(
            f"Unknown grid region '{region}'. Choose one of: {', '.join(sorted(factors))}."
        )
    return factors[region]


def electricity_co2_per_mwh(region: str) -> float:
    """Return kg CO2e per MWh for a grid region, falling back to the data default."""
    try:
        return grid_factor_for_region(region).co2_per_mwh
    except UnknownRegionError:
        factors = load_grid_factors()
        if not factors:
            raise UnknownRegionError(
                f"Unknown grid region '{region}' and no fallback grid factors exist."
            )
        fallback = _data_default_region(factors)
        logger.warning(
            "Unknown grid region '%s'; using fallback '%s' (%s kg CO2e/MWh).",
            region,
            fallback,
            factors[fallback].co2_per_mwh,
        )
        return factors[fallback].co2_per_mwh


def apply_grid_to_electricity(mwh: float, region: str) -> float:
    """Convert MWh of grid electricity into kg CO2e using the region's grid factor."""
    if mwh <= 0.0:
        return 0.0
    factor = grid_factor_for_region(region).co2_per_kwh
    try:
        mwh_kwh = convert(mwh, "MWh", "kWh")
    except UnitError:
        return 0.0
    return mwh_kwh * factor
