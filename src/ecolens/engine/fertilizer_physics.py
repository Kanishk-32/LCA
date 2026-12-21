"""Deterministic stoichiometry, NPK blend solver, and IPCC (2019) field emissions for fertilizers.

Pure Python physics module (no LLM dependency, no modifications to Leontief solver/matrices).
References:
- IPCC (2006 / 2019 Refinement) Guidelines for National Greenhouse Gas Inventories, Vol. 4, Ch. 11.
- EC LVIC-AAF BREF (2007) & Brentrup, Hoxha & Christensen (2016) European fertilizer benchmarks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

FertilizerRoute = Literal[
    "N1_UREA",
    "N2_AN_CAN",
    "N3_UAN",
    "N4_AMMONIA",
    "P_PHOSPHATE",
    "K_POTASH",
    "NPK_BLEND",
    "BIO_ORGANIC",
]
ClimateZone = Literal["wet", "dry", "temperate_default"]
FertilizerForm = Literal["urea", "nitrate_can", "organic"]
InhibitorMode = Literal["none", "nbpt_urease", "dcd_nitrification", "double_inhibitor"]

# ---------------------------------------------------------------------------
# Chemical & process stoichiometry constants
# ---------------------------------------------------------------------------
# Urea: CH4N2O (M = 60.056 g/mol), 2 N (28.014 g/mol -> 46.65% theoretical, 46.0% prilled N)
UREA_N_FRACTION = 0.46
UREA_NH3_T_PER_T_STOICH = 34.061 / 60.056  # 0.5672 t NH3 / t urea
UREA_CO2_T_PER_T_STOICH = 44.009 / 60.056  # 0.7328 t CO2 / t urea
NH3_REQ_T_PER_T_UREA = UREA_NH3_T_PER_T_STOICH / 0.985  # ~0.5758 t NH3 / t urea (practical default ~0.580)
CO2_REQ_T_PER_T_UREA = UREA_CO2_T_PER_T_STOICH / 0.985  # ~0.7440 t CO2 / t urea
# IPCC Vol. 4 Eq. 11.13: urea carbon fraction = 0.20 t C / t urea -> 0.20 * 44/12 = 733.33 kg CO2 / t urea
UREA_HYDROLYSIS_CO2_KG_PER_T = 1000.0 * 0.20 * (44.0 / 12.0)  # 733.333... kg CO2 / t urea
UREA_HYDROLYSIS_CO2_KG_PER_KG = UREA_HYDROLYSIS_CO2_KG_PER_T / 1000.0

# Nitric acid (100% HNO3) & AN/CAN
NH3_PER_T_HNO3 = 0.285  # t NH3 / t HNO3 (Ostwald ~95% conversion)
HNO3_N2O_KG_PER_T_UNABATED = 7.5  # kg N2O / t HNO3 (typical older unabated plant 7.5-9.0)
HNO3_N2O_KG_PER_T_PARTIAL = 3.5   # kg N2O / t HNO3 (partial catalytic abatement)
HNO3_N2O_KG_PER_T_BAT = 1.0       # kg N2O / t HNO3 (modern secondary/tertiary catalyst 0.6-1.5)
AN_N_FRACTION = 0.345             # Ammonium nitrate (NH4NO3) ~33.5-34.5% N
AN_NH3_PER_T = 0.213              # t NH3 / t AN
AN_HNO3_PER_T = 0.788             # t HNO3 / t AN
CAN_N_FRACTION = 0.27             # Calcium ammonium nitrate ~26-27% N
CAN_AN_PER_T = 0.783              # t AN / t CAN
CAN_LIME_PER_T = 0.217            # t CaCO3/dolomite / t CAN

# Phosphate & Potash
DAP_N_FRACTION = 0.18
DAP_P2O5_FRACTION = 0.46
DAP_NH3_PER_T = 0.220
DAP_P2O5_REQ_PER_T = 0.465
MAP_N_FRACTION = 0.11
MAP_P2O5_FRACTION = 0.52
TSP_P2O5_FRACTION = 0.46
SSP_P2O5_FRACTION = 0.20
ROCK_PER_T_P2O5 = 3.2             # t phosphate rock / t P2O5 (wet-process H3PO4)
H2SO4_PER_T_P2O5 = 2.7            # t H2SO4 / t P2O5
MOP_K2O_FRACTION = 0.60           # KCl (0-0-60)
SOP_K2O_FRACTION = 0.50           # K2SO4 (0-0-50)

# Green/blue ammonia electrolysis & methane GWP100
ELECTROLYZER_MWH_PER_T_NH3 = 9.5  # ~50-55 kWh/kg H2 -> ~9.0-10.0 MWh/t NH3

# IPCC (2019 Refinement) Vol. 4 Ch. 11 emission factors
IPCC_EF1: dict[ClimateZone, float] = {
    "wet": 0.016,
    "dry": 0.005,
    "temperate_default": 0.010,
}
IPCC_EF4 = 0.010   # kg N2O-N / kg NH3-N+NOx-N volatilized
IPCC_EF5 = 0.011   # kg N2O-N / kg N leached/runoff
IPCC_FRAC_GASF: dict[FertilizerForm, float] = {
    "urea": 0.15,
    "nitrate_can": 0.04,  # AN/CAN range 0.03-0.05
    "organic": 0.21,
}
IPCC_FRAC_LEACH: dict[ClimateZone, float] = {
    "wet": 0.24,
    "dry": 0.0,
    "temperate_default": 0.24,
}
P_RUNOFF_FRAC_DEFAULT = 0.015  # 1-2% P2O5 runoff fraction screening default

# Inhibitor screening reduction factors (literature mid-range)
_UI_NH3_REDUCTION = 0.50   # NBPT urease inhibitor
_NI_N2O_REDUCTION = 0.35   # DCD nitrification inhibitor


@dataclass(frozen=True)
class NPKBlendResult:
    """Carrier mass shares (kg per 1,000 kg compound NPK product)."""

    n_pct: float
    p2o5_pct: float
    k2o_pct: float
    n_carrier: Literal["urea", "ammonium_nitrate"]
    dap_kg_per_t: float
    mop_kg_per_t: float
    n_carrier_kg_per_t: float
    filler_kg_per_t: float
    total_kg_per_t: float


def solve_npk_blend(
    n_pct: float,
    p2o5_pct: float,
    k2o_pct: float,
    *,
    n_carrier: Literal["urea", "ammonium_nitrate"] = "urea",
) -> NPKBlendResult:
    """Solve exact linear carrier masses (kg/t) so N, P2O5, K2O + inert filler sum to 1,000 kg/t.

    Raises ValueError for physically impossible grades (negative values or carrier sum > 1,000 kg/t,
    e.g. NPK 40-40-40).
    """
    if n_pct < 0 or p2o5_pct < 0 or k2o_pct < 0:
        raise ValueError(f"NPK percentages must be non-negative, got ({n_pct}, {p2o5_pct}, {k2o_pct}).")
    if n_pct + p2o5_pct + k2o_pct > 100.0:
        raise ValueError(
            f"Physically impossible NPK grade {n_pct:g}-{p2o5_pct:g}-{k2o_pct:g}: sum exceeds 100%."
        )

    # DAP supplies P2O5 (46%) plus co-nutrient N (18%)
    dap_kg = (p2o5_pct / 100.0) / DAP_P2O5_FRACTION * 1000.0 if p2o5_pct > 0 else 0.0
    n_from_dap_kg = dap_kg * DAP_N_FRACTION
    remaining_n_kg = n_pct * 10.0 - n_from_dap_kg
    if remaining_n_kg < -1e-6:
        raise ValueError(
            f"NPK grade {n_pct:g}-{p2o5_pct:g}-{k2o_pct:g} cannot be formulated with DAP carrier "
            f"(DAP already supplies {n_from_dap_kg / 10.0:.1f}% N > {n_pct:g}% N)."
        )
    remaining_n_kg = max(0.0, remaining_n_kg)

    n_frac = UREA_N_FRACTION if n_carrier == "urea" else AN_N_FRACTION
    n_carrier_kg = remaining_n_kg / n_frac if remaining_n_kg > 0 else 0.0
    mop_kg = (k2o_pct / 100.0) / MOP_K2O_FRACTION * 1000.0 if k2o_pct > 0 else 0.0

    carrier_sum = dap_kg + mop_kg + n_carrier_kg
    if carrier_sum > 1000.0 + 1e-6:
        raise ValueError(
            f"Physically impossible NPK grade {n_pct:g}-{p2o5_pct:g}-{k2o_pct:g}: "
            f"minimum carriers require {carrier_sum:.1f} kg/t (> 1,000 kg/t)."
        )

    filler_kg = max(0.0, 1000.0 - carrier_sum)
    return NPKBlendResult(
        n_pct=float(n_pct),
        p2o5_pct=float(p2o5_pct),
        k2o_pct=float(k2o_pct),
        n_carrier=n_carrier,
        dap_kg_per_t=round(dap_kg, 4),
        mop_kg_per_t=round(mop_kg, 4),
        n_carrier_kg_per_t=round(n_carrier_kg, 4),
        filler_kg_per_t=round(filler_kg, 4),
        total_kg_per_t=round(dap_kg + mop_kg + n_carrier_kg + filler_kg, 4),
    )


@dataclass(frozen=True)
class FieldEmissionsResult:
    """IPCC (2019 Refinement) Vol. 4 Ch. 11 soil emissions (all values in kg)."""

    direct_n2o_kg: float
    indirect_n2o_vol_kg: float
    indirect_n2o_leach_kg: float
    total_n2o_kg: float
    nh3_kg: float
    nox_kg: float
    nitrate_water_kg: float
    phosphate_water_kg: float
    urea_hydrolysis_co2_kg: float
    urea_co2_flow_id: Literal["co2_fossil", "co2_biogenic"]


def compute_field_emissions(
    *,
    n_applied_kg: float,
    p2o5_applied_kg: float = 0.0,
    urea_applied_kg: float = 0.0,
    climate_zone: ClimateZone = "temperate_default",
    fertilizer_form: FertilizerForm = "urea",
    inhibitor_mode: InhibitorMode = "none",
    biogenic_urea_co2: bool = False,
    p_runoff_frac: float = P_RUNOFF_FRAC_DEFAULT,
) -> FieldEmissionsResult:
    """Calculate Tier 1/2 field air & water exchanges for applied fertilizer nutrients."""
    n_kg = max(0.0, float(n_applied_kg))
    p_kg = max(0.0, float(p2o5_applied_kg))
    urea_kg = max(0.0, float(urea_applied_kg))

    ef1 = IPCC_EF1.get(climate_zone, IPCC_EF1["temperate_default"])
    frac_gasf = IPCC_FRAC_GASF.get(fertilizer_form, IPCC_FRAC_GASF["urea"])
    frac_leach = IPCC_FRAC_LEACH.get(climate_zone, IPCC_FRAC_LEACH["temperate_default"])

    red_ui = _UI_NH3_REDUCTION if inhibitor_mode in ("nbpt_urease", "double_inhibitor") else 0.0
    red_ni = _NI_N2O_REDUCTION if inhibitor_mode in ("dcd_nitrification", "double_inhibitor") else 0.0

    direct_n2o = n_kg * ef1 * (1.0 - red_ni) * (44.0 / 28.0)
    vol_n = n_kg * frac_gasf * (1.0 - red_ui)
    nh3_kg = vol_n * (17.0 / 14.0)
    # Small NOx fraction from volatilized reactive N (~5% of NH3-N screening split)
    nox_kg = vol_n * 0.05 * (46.0 / 14.0)
    indirect_n2o_vol = vol_n * IPCC_EF4 * (44.0 / 28.0)

    leached_n = n_kg * frac_leach
    indirect_n2o_leach = leached_n * IPCC_EF5 * (44.0 / 28.0)
    nitrate_water_kg = leached_n * (62.0 / 14.0)

    phosphate_water_kg = p_kg * max(0.0, p_runoff_frac) * (95.0 / 142.0)
    urea_co2_kg = urea_kg * UREA_HYDROLYSIS_CO2_KG_PER_KG

    return FieldEmissionsResult(
        direct_n2o_kg=round(direct_n2o, 6),
        indirect_n2o_vol_kg=round(indirect_n2o_vol, 6),
        indirect_n2o_leach_kg=round(indirect_n2o_leach, 6),
        total_n2o_kg=round(direct_n2o + indirect_n2o_vol + indirect_n2o_leach, 6),
        nh3_kg=round(nh3_kg, 6),
        nox_kg=round(nox_kg, 6),
        nitrate_water_kg=round(nitrate_water_kg, 6),
        phosphate_water_kg=round(phosphate_water_kg, 6),
        urea_hydrolysis_co2_kg=round(urea_co2_kg, 6),
        urea_co2_flow_id="co2_biogenic" if biogenic_urea_co2 else "co2_fossil",
    )


def compute_nutrient_kpis(
    impact_per_t_product: float,
    *,
    n_pct: float = 0.0,
    p2o5_pct: float = 0.0,
    k2o_pct: float = 0.0,
    application_rate_kg_n_ha: Optional[float] = None,
) -> dict[str, Optional[float]]:
    """Return normalized impact intensities per t product, per kg nutrient, and per hectare."""
    per_t = float(impact_per_t_product)
    per_kg_n = (per_t / (n_pct * 10.0)) if n_pct > 0 else None
    per_kg_p2o5 = (per_t / (p2o5_pct * 10.0)) if p2o5_pct > 0 else None
    per_kg_k2o = (per_t / (k2o_pct * 10.0)) if k2o_pct > 0 else None
    per_ha = (
        per_kg_n * float(application_rate_kg_n_ha)
        if (per_kg_n is not None and application_rate_kg_n_ha and application_rate_kg_n_ha > 0)
        else None
    )
    return {
        "per_t_product": round(per_t, 4),
        "per_kg_N": round(per_kg_n, 4) if per_kg_n is not None else None,
        "per_kg_P2O5": round(per_kg_p2o5, 4) if per_kg_p2o5 is not None else None,
        "per_kg_K2O": round(per_kg_k2o, 4) if per_kg_k2o is not None else None,
        "per_ha": round(per_ha, 4) if per_ha is not None else None,
    }


def route_sanity_band_kg_per_t(route: FertilizerRoute, scope: str) -> tuple[float, float]:
    """Return literature GWP100 screening envelope (kg CO2e / t product) for route & scope."""
    is_grave = scope == "cradle_to_grave"
    bands: dict[tuple[FertilizerRoute, bool], tuple[float, float]] = {
        ("N1_UREA", False): (1000.0, 2900.0),
        ("N1_UREA", True): (3200.0, 7500.0),
        ("N2_AN_CAN", False): (800.0, 3800.0),
        ("N2_AN_CAN", True): (2200.0, 6200.0),
        ("N3_UAN", False): (750.0, 2600.0),
        ("N3_UAN", True): (2000.0, 5600.0),
        ("N4_AMMONIA", False): (150.0, 3400.0),
        ("N4_AMMONIA", True): (150.0, 5000.0),
        ("P_PHOSPHATE", False): (900.0, 2500.0),
        ("P_PHOSPHATE", True): (1100.0, 3800.0),
        ("K_POTASH", False): (250.0, 900.0),
        ("K_POTASH", True): (300.0, 1200.0),
        ("NPK_BLEND", False): (550.0, 2400.0),
        ("NPK_BLEND", True): (1200.0, 4600.0),
        ("BIO_ORGANIC", False): (-400.0, 600.0),
        ("BIO_ORGANIC", True): (-200.0, 1200.0),
    }
    return bands.get((route, is_grave), (100.0, 8000.0))
