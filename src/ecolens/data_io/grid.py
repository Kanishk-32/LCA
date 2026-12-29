from __future__ import annotations

import csv
import io
import json
import logging
import time
import urllib.request
from pathlib import Path
from typing import Any, Optional

from ecolens.config import default_grid_region
from ecolens.data_io.paths import get_data_dir
from ecolens.units import UnitError, convert

logger = logging.getLogger(__name__)


class UnknownRegionError(ValueError):
    """Raised when a grid region id is not in the starter grid_factors.csv."""


_GRID_EMISSION_COLUMNS = {
    "ch4_fossil": "ch4_per_mwh",
    "n2o": "n2o_per_mwh",
    "nox": "nox_per_mwh",
    "sox": "sox_per_mwh",
    "pm": "pm_per_mwh",
}


class GridFactor:
    """CO2-equivalent intensity of a power grid, in kg CO2e per MWh (g CO2e/kWh).

    ``co2_per_mwh`` is always required and stores the number printed in gCO2e/kWh,
    which is numerically identical to kg CO2e/MWh. ``co2_per_kwh`` is the same value
    divided by 1000. ``boundary`` records which accounting scope the number carries:
    ``generation_direct`` (direct generation emissions only, OWID / Ember),
    ``lifecycle_mv`` (lifecycle medium-voltage supply) or ``lifecycle_ppa``.

    Optional per-emission columns (``ch4_per_mwh``, ``n2o_per_mwh``,
    ``nox_per_mwh``, ``sox_per_mwh``, ``pm_per_mwh``) let a region override the
    generic grid LCI row for that pollutant. When a column is blank, the engine
    scales the generic starter row by the region's CO2 intensity ratio and labels
    the result as scaled.
    """

    def __init__(
        self,
        region: str,
        co2_per_mwh: float,
        source: Optional[str],
        data_type: Optional[str] = None,
        license: Optional[str] = None,
        emission_factors: Optional[dict[str, Optional[float]]] = None,
        boundary: Optional[str] = None,
    ):
        self.region = region
        self.co2_per_mwh = float(co2_per_mwh)
        self.co2_per_kwh = self.co2_per_mwh / 1000.0
        self.source = source
        self.data_type = data_type
        self.license = license
        self.boundary = boundary
        self.emission_factors = {
            key: (float(value) if value is not None else None)
            for key, value in (emission_factors or {}).items()
        }

    def emission_factor_per_mwh(self, emission_flow: str) -> Optional[float]:
        """Return a region-specific pollutant factor, or None when not published."""
        return self.emission_factors.get(emission_flow)


def _data_default_region(factors: dict[str, "GridFactor"]) -> str:
    """Pick a default region from the loaded data instead of a magic literal."""
    if not factors:
        return "global_average"
    if "global_average" in factors:
        return "global_average"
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


def _optional_float(value: object) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def default_grid_factor() -> "GridFactor":
    """Return the baseline grid factor from data (global fossil where available)."""
    factors = load_grid_factors()
    if not factors:
        raise UnknownRegionError("No grid regions loaded from grid_factors.csv.")
    return factors[_data_default_region(factors)]


_GRID_FACTORS_CACHE: dict[tuple[str, int, int], dict[str, "GridFactor"]] = {}


def load_grid_factors(data_dir: Optional[Path] = None) -> dict[str, GridFactor]:
    """Load regional grid emission factors from data/starter/grid_factors.csv."""
    root = get_data_dir(data_dir)
    csv_path = root / "starter" / "grid_factors.csv"
    if not csv_path.exists():
        return {}
    st = csv_path.stat()
    sig = (str(csv_path), st.st_mtime_ns, st.st_size)
    cached = _GRID_FACTORS_CACHE.get(sig)
    if cached is not None:
        return dict(cached)

    factors: dict[str, GridFactor] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            region = row["region"].strip()
            try:
                co2_per_mwh = float(row["co2_per_mwh"])
            except (TypeError, ValueError):
                continue
            emission_factors = {
                emission_flow: _optional_float(row.get(column))
                for emission_flow, column in _GRID_EMISSION_COLUMNS.items()
            }
            factors[region] = GridFactor(
                region,
                co2_per_mwh,
                row.get("source"),
                data_type=(row.get("data_type") or None),
                license=(row.get("license") or None),
                emission_factors=emission_factors,
                boundary=(row.get("boundary") or None),
            )
    _GRID_FACTORS_CACHE[sig] = factors
    return dict(factors)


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


_OWID_LIVE_URL = (
    "https://ourworldindata.org/grapher/carbon-intensity-electricity.csv"
    "?v=1&csvType=full&useColumnShortNames=true"
)
_UK_NESO_LIVE_URL = "https://api.carbonintensity.org.uk/intensity"
_LIVE_CACHE: dict[str, tuple[float, dict[str, dict[str, Any]]]] = {}
_COUNTRY_ALIAS_MAP: dict[str, str] = {
    "global_average": "OWID_WRL",
    "world": "OWID_WRL",
    "owid_wrl": "OWID_WRL",
    "india": "IND",
    "in": "IND",
    "ind": "IND",
    "china": "CHN",
    "cn": "CHN",
    "chn": "CHN",
    "united_states": "USA",
    "us": "USA",
    "usa": "USA",
    "europe": "OWID_EU27",
    "eu": "OWID_EU27",
    "owid_eu27": "OWID_EU27",
    "united_kingdom": "GBR",
    "uk": "GBR",
    "gb": "GBR",
    "gbr": "GBR",
    "germany": "DEU",
    "de": "DEU",
    "deu": "DEU",
    "france": "FRA",
    "fr": "FRA",
    "fra": "FRA",
    "japan": "JPN",
    "jp": "JPN",
    "jpn": "JPN",
    "australia": "AUS",
    "au": "AUS",
    "aus": "AUS",
    "canada": "CAN",
    "ca": "CAN",
    "can": "CAN",
    "south_korea": "KOR",
    "kr": "KOR",
    "kor": "KOR",
    "south_africa": "ZAF",
    "za": "ZAF",
    "zaf": "ZAF",
    "norway": "NOR",
    "no": "NOR",
    "nor": "NOR",
    "sweden": "SWE",
    "se": "SWE",
    "swe": "SWE",
    "switzerland": "CHE",
    "ch": "CHE",
    "che": "CHE",
    "brazil": "BRA",
    "br": "BRA",
    "bra": "BRA",
}


_OWID_LIVE_MAX_BYTES = 20 * 1024 * 1024
_UK_NESO_LIVE_MAX_BYTES = 1 * 1024 * 1024


def _read_bounded(resp: Any, max_bytes: int, label: str) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while total <= max_bytes:
        chunk = resp.read(min(64 * 1024, max_bytes + 1 - total))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    if total > max_bytes:
        raise ValueError(f"{label} response exceeds the {max_bytes // (1024 * 1024)} MB limit.")
    return b"".join(chunks)


def _fetch_owid_index() -> dict[str, dict[str, Any]]:
    now = time.time()
    cached = _LIVE_CACHE.get("owid")
    if cached and (now - cached[0]) < 3600.0:
        return cached[1]
    req = urllib.request.Request(_OWID_LIVE_URL, headers={"User-Agent": "EcoLens/2.0"})
    with urllib.request.urlopen(req, timeout=8.0) as resp:
        text = _read_bounded(resp, _OWID_LIVE_MAX_BYTES, "OWID").decode("utf-8")
    index: dict[str, dict[str, Any]] = {}
    for row in csv.DictReader(io.StringIO(text)):
        val_raw = (row.get("co2_intensity__gco2_kwh") or "").strip()
        if not val_raw:
            continue
        try:
            g_kwh = float(val_raw)
            year = int(row["year"])
        except (TypeError, ValueError):
            continue
        code = (row.get("code") or "").strip().upper()
        entity = (row.get("entity") or "").strip()
        orig_year = (row.get("co2_intensity__gco2_kwh__original_year") or str(year)).strip()
        key = code or entity.upper()
        prev = index.get(key)
        if prev is None or year >= int(prev["year"]):
            index[key] = {
                "code": key,
                "entity": entity,
                "year": year,
                "original_year": orig_year,
                "co2_per_mwh": round(g_kwh, 4),
                "co2_per_kwh": round(g_kwh / 1000.0, 6),
                "boundary": "generation_direct",
                "source": f"Our World in Data / Ember live feed ({entity}, {orig_year or year})",
                "url": _OWID_LIVE_URL,
                "live": True,
            }
        if entity:
            ekey = entity.upper()
            prev_e = index.get(ekey)
            if prev_e is None or year >= int(prev_e["year"]):
                index[ekey] = index[key]
    _LIVE_CACHE["owid"] = (now, index)
    return index


def fetch_live_grid_intensity(target: str = "GB_LIVE") -> dict[str, Any]:
    """Fetch latest live or annual electricity carbon intensity without requiring an API key."""
    clean = (target or "GB_LIVE").strip()
    low = clean.lower()
    if low in {"gb_live", "uk_live", "neso"}:
        req = urllib.request.Request(_UK_NESO_LIVE_URL, headers={"User-Agent": "EcoLens/2.0"})
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            payload = json.loads(_read_bounded(resp, _UK_NESO_LIVE_MAX_BYTES, "UK NESO").decode("utf-8"))
        rows = payload.get("data") or []
        first = rows[0] if rows else {}
        inten = first.get("intensity") or {}
        val = inten.get("actual")
        kind = "actual"
        if val is None:
            val = inten.get("forecast")
            kind = "forecast"
        if val is None:
            raise ValueError("NESO Carbon Intensity API returned no numeric intensity.")
        g_kwh = float(val)
        window = f"{first.get('from', '')} to {first.get('to', '')}".strip()
        return {
            "target": "GB_LIVE",
            "entity": "Great Britain (NESO Real-Time)",
            "period": window or "live",
            "index": inten.get("index") or "",
            "co2_per_mwh": round(g_kwh, 4),
            "co2_per_kwh": round(g_kwh / 1000.0, 6),
            "boundary": "generation_direct",
            "source": f"UK NESO Carbon Intensity API live {kind} ({window})",
            "url": _UK_NESO_LIVE_URL,
            "live": True,
        }

    iso_code = _COUNTRY_ALIAS_MAP.get(low, clean.upper())
    index = _fetch_owid_index()
    hit = index.get(iso_code) or index.get(clean.upper())
    if hit is None:
        raise UnknownRegionError(
            f"No live electricity carbon intensity entry found for '{target}'. Try an ISO code (IND, USA, CHN, DEU, FRA, GBR, OWID_WRL, OWID_EU27) or GB_LIVE."
        )
    return {
        "target": clean,
        "entity": hit["entity"],
        "period": str(hit["original_year"] or hit["year"]),
        "index": "annual",
        "co2_per_mwh": hit["co2_per_mwh"],
        "co2_per_kwh": hit["co2_per_kwh"],
        "boundary": hit.get("boundary", "generation_direct"),
        "source": hit["source"],
        "url": hit["url"],
        "live": True,
    }
