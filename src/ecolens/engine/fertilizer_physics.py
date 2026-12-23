"""Deterministic stoichiometry, NPK blend solver, and IPCC (2019) field emissions for fertilizers.

Pure Python physics module (no LLM dependency, no modifications to Leontief solver/matrices).
References:
- IPCC (2006 / 2019 Refinement) Guidelines for National Greenhouse Gas Inventories, Vol. 4, Ch. 11.
- EC LVIC-AAF BREF (2007) & Brentrup, Hoxha & Christensen (2016) European fertilizer benchmarks.

Every constant below carries a provenance tag in its comment:

- ``derived``     recomputed here from atomic masses / reaction stoichiometry.
- ``literature``  published value from the cited source (see ``docs/fertilizer_agent_pipeline_spec.md``).
- ``assumption``  engineering screening assumption; override before reporting a result.
- ``placeholder`` screening placeholder awaiting owner verification (``TODO owner``).

The IPCC factor registry ``IPCC_FACTOR_PROVENANCE`` is the machine-readable form of those tags.

Planned refactor (do not move yet; see ``docs/fix_report_fertilizer.md``): this module is the
prototype for a ``src/ecolens/domain/fertilizer/`` package that will split it into
``constants.py``, ``stoichiometry.py``, ``npk_solver.py`` and ``field_emissions.py``.
The public names below are what that package must keep re-exporting.
"""

from __future__ import annotations

import warnings
from collections.abc import Iterable, Mapping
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
FertilizerForm = Literal["urea", "ammonium_nitrate", "nitrate", "ammonium", "organic"]
InhibitorMode = Literal["none", "nbpt_urease", "dcd_nitrification", "double_inhibitor"]
PCarrier = Literal["tsp", "map"]

# ---------------------------------------------------------------------------
# Atomic & molecular masses (IUPAC standard atomic weights) [derived]
# ---------------------------------------------------------------------------
MOLAR_N = 14.007        # g/mol
MOLAR_N2O = 44.009      # g/mol (N2O, 2 N)
MOLAR_NH3 = 17.031      # g/mol
MOLAR_NO2 = 46.006      # g/mol (NOx reported as NO2)
MOLAR_NO3 = 62.004      # g/mol
MOLAR_PO4 = 94.971      # g/mol (PO4(3-))
MOLAR_P2O5 = 141.944    # g/mol
MOLAR_NH4NO3 = 80.043   # g/mol ammonium nitrate
MOLAR_HNO3 = 63.013     # g/mol nitric acid (100% basis)

# N-nutrient to emitted-species conversion factors [derived]
N2O_N_TO_N2O = MOLAR_N2O / (2.0 * MOLAR_N)  # 1.5710 kg N2O / kg N2O-N
NH3_N_TO_NH3 = MOLAR_NH3 / MOLAR_N          # 1.2159 kg NH3 / kg NH3-N
NOX_N_TO_NOX = MOLAR_NO2 / MOLAR_N          # 3.2845 kg NO2 / kg NOx-N
NO3_N_TO_NO3 = MOLAR_NO3 / MOLAR_N          # 4.4266 kg NO3- / kg NO3-N
# 1 mol P2O5 = 2 mol PO4: 2 * 94.971 / 141.944 = 1.3381 kg PO4 / kg P2O5 [derived]
# (the previous 95/142 = 0.6690 omitted the factor of 2 for the two P atoms in P2O5;
#  for reference, elemental P/P2O5 = 2 * 30.974 / 141.944 = 0.4364)
PO4_PER_P2O5 = 2.0 * MOLAR_PO4 / MOLAR_P2O5

# ---------------------------------------------------------------------------
# Chemical & process stoichiometry constants
# ---------------------------------------------------------------------------
# Urea: CH4N2O (M = 60.056 g/mol), 2 N (28.014 g/mol -> 46.65% theoretical, 46.0% prilled N)
UREA_N_FRACTION = 0.46                   # [literature] granular/prilled urea 46-0-0 specification
UREA_MOLAR = 60.056                      # g/mol [derived]
UREA_NH3_T_PER_T_STOICH = 34.062 / UREA_MOLAR  # 0.5672 t NH3 / t urea [derived]
UREA_CO2_T_PER_T_STOICH = 44.009 / UREA_MOLAR  # 0.7328 t CO2 / t urea [derived]
UREA_SYNTHESIS_YIELD = 0.985             # [assumption] stripper/condenser practical yield
NH3_REQ_T_PER_T_UREA = UREA_NH3_T_PER_T_STOICH / UREA_SYNTHESIS_YIELD  # ~0.5758 t NH3 / t urea [derived]
CO2_REQ_T_PER_T_UREA = UREA_CO2_T_PER_T_STOICH / UREA_SYNTHESIS_YIELD  # ~0.7440 t CO2 / t urea [derived]
# IPCC Vol. 4 Eq. 11.13: urea carbon fraction = 0.20 t C / t urea -> 0.20 * 44/12 = 733.33 kg CO2 / t urea
UREA_CARBON_FRACTION = 0.20              # [literature] IPCC (2006/2019) Vol. 4 Eq. 11.13
UREA_HYDROLYSIS_CO2_KG_PER_T = 1000.0 * UREA_CARBON_FRACTION * (44.0 / 12.0)  # 733.333... [derived]
UREA_HYDROLYSIS_CO2_KG_PER_KG = UREA_HYDROLYSIS_CO2_KG_PER_T / 1000.0

# Nitric acid (100% HNO3) & AN/CAN
OSTWALD_NH3_YIELD = 0.95                 # [assumption] Ostwald NH3 -> HNO3 conversion, 94-96% range
# 17.031 / 63.013 / 0.95 = 0.2845 t NH3 / t HNO3 (100% basis) [derived]
NH3_PER_T_HNO3 = (MOLAR_NH3 / MOLAR_HNO3) / OSTWALD_NH3_YIELD
HNO3_N2O_KG_PER_T_UNABATED = 7.5  # kg N2O / t HNO3 [literature] typical older unabated plant 7.5-9.0
HNO3_N2O_KG_PER_T_PARTIAL = 3.5   # kg N2O / t HNO3 [literature] partial catalytic abatement
HNO3_N2O_KG_PER_T_BAT = 1.0       # kg N2O / t HNO3 [literature] modern secondary/tertiary catalyst 0.6-1.5
AN_N_FRACTION = 0.345             # [literature] ammonium nitrate (NH4NO3) 33.5-34.5% N
# AN = NH3 + HNO3: 63.013 / 80.043 = 0.7872 t HNO3 / t AN [derived]
AN_HNO3_PER_T = MOLAR_HNO3 / MOLAR_NH4NO3
# Neutralization consumes one NH3 per AN: 17.031 / 80.043 = 0.2128 t NH3 / t AN [derived]
AN_NH3_NEUTRALIZATION_PER_T = MOLAR_NH3 / MOLAR_NH4NO3
# Upstream NH3 embodied in that HNO3 (Ostwald feed): 0.7872 * 0.2845 = 0.2240 t NH3 / t AN [derived]
AN_NH3_VIA_HNO3_PER_T = AN_HNO3_PER_T * NH3_PER_T_HNO3
# Total pure-AN ammonia demand = 0.2128 + 0.2240 = 0.4367 t NH3 / t AN [derived]
# (the earlier 0.213 counted only neutralization, understating AN cradle ammonia demand by ~2x)
AN_NH3_PER_T = AN_NH3_NEUTRALIZATION_PER_T + AN_NH3_VIA_HNO3_PER_T
CAN_N_FRACTION = 0.27             # [literature] calcium ammonium nitrate ~26-27% N
CAN_AN_PER_T = 0.783              # [literature] t AN / t CAN
CAN_LIME_PER_T = 0.217            # [literature] t CaCO3/dolomite / t CAN
CAN_NH3_PER_T = AN_NH3_PER_T * CAN_AN_PER_T  # 0.3419 t NH3 / t CAN [derived]

# Phosphate & Potash
DAP_N_FRACTION = 0.18             # [literature] diammonium phosphate 18-46-0
DAP_P2O5_FRACTION = 0.46
DAP_NH3_PER_T = 0.220             # [literature] t NH3 / t DAP
DAP_P2O5_REQ_PER_T = 0.465        # [literature] t P2O5 (as H3PO4) / t DAP
MAP_N_FRACTION = 0.11             # [literature] monoammonium phosphate 11-52-0
MAP_P2O5_FRACTION = 0.52
TSP_P2O5_FRACTION = 0.46          # [literature] triple superphosphate 0-46-0
SSP_P2O5_FRACTION = 0.20          # [literature] single superphosphate 0-20-0
ROCK_PER_T_P2O5 = 3.2             # [literature] t phosphate rock / t P2O5 (wet-process H3PO4)
H2SO4_PER_T_P2O5 = 2.7            # [literature] t H2SO4 / t P2O5
MOP_K2O_FRACTION = 0.60           # [literature] KCl (0-0-60)
SOP_K2O_FRACTION = 0.50           # [literature] K2SO4 (0-0-50)

# Green/blue ammonia electrolysis & methane GWP100
ELECTROLYZER_MWH_PER_T_NH3 = 9.5  # [literature] ~50-55 kWh/kg H2 -> ~9.0-10.0 MWh/t NH3

# ---------------------------------------------------------------------------
# IPCC (2019 Refinement) Vol. 4 Ch. 11 emission factors
# ---------------------------------------------------------------------------
IPCC_EF1: dict[ClimateZone, float] = {
    "wet": 0.016,                # [literature] IPCC 2019 disaggregated EF1 (wet)
    "dry": 0.005,                # [literature] IPCC 2019 disaggregated EF1 (dry)
    "temperate_default": 0.010,  # [literature] IPCC 2019 global aggregate EF1
}
# kg N2O-N / kg NH3-N+NOx-N volatilized (IPCC 2019 Refinement Vol. 4 Ch. 11, Table 11.3).
IPCC_EF4: dict[ClimateZone, float] = {
    "wet": 0.014,                # [literature] IPCC 2019 Table 11.3 EF4 (wet climates)
    "dry": 0.005,                # [literature] IPCC 2019 Table 11.3 EF4 (dry climates)
    "temperate_default": 0.010,  # [literature] IPCC 2019 Table 11.3 EF4 (aggregated default)
}
IPCC_EF5 = 0.011                   # [literature] kg N2O-N / kg N leached-runoff
IPCC_FRAC_GASF: dict[FertilizerForm, float] = {
    "urea": 0.15,              # [literature] IPCC 2019 Table 11.3 surface-applied urea (range 0.03-0.43)
    "ammonium_nitrate": 0.05,  # [literature] IPCC 2019 Table 11.3 AN/CAN-based (range 0.00-0.20)
    "ammonium": 0.08,          # [literature] IPCC 2019 Table 11.3 ammonium-based (range 0.02-0.30)
    "nitrate": 0.01,           # [literature] IPCC 2019 Table 11.3 nitrate-based (range 0.00-0.02)
    "organic": 0.21,           # [unverified] v1 organic N value (not confirmed in IPCC 2019 text review)
}
IPCC_FRAC_LEACH: dict[ClimateZone, float] = {
    "wet": 0.24,               # [literature] IPCC Table 11.3 FracLEACH (wet)
    # IPCC condition: 0 applies only to dry climates without irrigation. An irrigated dry-climate
    # system must pass ``frac_leach_override`` instead of silently inheriting zero leaching.
    "dry": 0.0,                # [literature] IPCC dry-climate conditional default
    "temperate_default": 0.24,  # [literature] IPCC global aggregate FracLEACH
}
# Fraction of applied P2O5 lost as PO4 to freshwater. 1-2% is a screening placeholder, NOT an
# IPCC factor: replace with a site-specific runoff/erosion model before reporting eutrophication.
P_RUNOFF_FRAC_DEFAULT = 0.015      # [placeholder] TODO owner: replace with catchment measurement
# Screening split of volatilized reactive N into NOx (the remainder is reported as NH3).
NOX_FRACTION_OF_VOLATILIZED_N = 0.05  # [assumption] literature NOx:NH3 vent splits span 0.02-0.15

# Inhibitor screening reduction factors [placeholder] TODO owner: cite a specific meta-analysis
NBPT_NH3_REDUCTION = 0.50   # NBPT urease inhibitor (fractional NH3 reduction; placeholder)
DCD_N2O_REDUCTION = 0.35    # DCD nitrification inhibitor (fractional direct N2O reduction; placeholder)

# ---------------------------------------------------------------------------
# Alias maps & strict resolvers (no silent dict.get(..., default) fallbacks)
# ---------------------------------------------------------------------------
CLIMATE_ZONE_ALIASES: dict[str, ClimateZone] = {
    "temperate_default": "temperate_default",
    "temperate": "temperate_default",
    "default": "temperate_default",
    "ipcc_default": "temperate_default",
    "global_default": "temperate_default",
    "wet": "wet",
    "humid": "wet",
    "temperate_wet": "wet",
    "tropical": "wet",
    "monsoon": "wet",
    "dry": "dry",
    "arid": "dry",
    "semi_arid": "dry",
    "irrigated_dry": "dry",
}

FERTILIZER_FORM_ALIASES: dict[str, FertilizerForm] = {
    "urea": "urea",
    "granular_urea": "urea",
    "prilled_urea": "urea",
    "uan": "urea",
    "ammonium_nitrate": "ammonium_nitrate",
    "ammonium nitrate": "ammonium_nitrate",
    "an": "ammonium_nitrate",
    "can": "ammonium_nitrate",
    "nitrate_can": "ammonium_nitrate",
    "calcium_ammonium_nitrate": "ammonium_nitrate",
    "calcium ammonium nitrate": "ammonium_nitrate",
    "nitrate": "nitrate",
    "nitrate_based": "nitrate",
    "ammonium": "ammonium",
    "ammonium_based": "ammonium",
    "ammonia": "ammonium",
    "organic": "organic",
    "manure": "organic",
    "compost": "organic",
    "digestate": "organic",
}

_N_CARRIER_ALIASES: dict[str, str] = {
    "urea": "urea",
    "an": "ammonium_nitrate",
    "ammonium_nitrate": "ammonium_nitrate",
    "ammonium nitrate": "ammonium_nitrate",
}

_P_TOPUP_ALIASES: dict[str, str] = {
    "tsp": "tsp",
    "triple_superphosphate": "tsp",
    "triple superphosphate": "tsp",
    "map": "map",
    "monoammonium_phosphate": "map",
    "monoammonium phosphate": "map",
}


class FertilizerAliasWarning(UserWarning):
    """A legacy or free-text fertilizer key was normalized to its canonical form."""


def _normalize_key(raw: str, aliases: Mapping[str, str], field: str, canonical: Iterable[str]) -> str:
    """Map a free-text/legacy key onto its canonical form, warning on aliases and raising if unknown."""
    if not isinstance(raw, str):
        raise ValueError(f"{field} must be a string, got {type(raw).__name__}.")
    key = raw.strip().lower().replace("-", "_")
    if key not in aliases:
        raise ValueError(
            f"Unknown {field} {raw!r}; allowed values: {', '.join(sorted(canonical))} "
            f"(aliases: {', '.join(sorted(aliases))})."
        )
    resolved = aliases[key]
    if key != resolved:
        warnings.warn(
            f"{field} {raw!r} is an alias; normalized to {resolved!r}.",
            FertilizerAliasWarning,
            stacklevel=3,
        )
    return resolved


def resolve_climate_zone(raw: str) -> ClimateZone:
    """Return the canonical IPCC climate zone for ``raw``, raising ValueError for unknown keys."""
    if raw is None:
        raise ValueError(
            "climate_zone is required; choose one of: dry, temperate_default, wet "
            "(aliases such as 'humid' or 'semi_arid' are accepted)."
        )
    return _normalize_key(raw, CLIMATE_ZONE_ALIASES, "climate_zone", IPCC_EF1)  # type: ignore[return-value]


def resolve_fertilizer_form(raw: str) -> FertilizerForm:
    """Return the canonical IPCC fertilizer form for ``raw``, raising ValueError for unknown keys."""
    if raw is None:
        raise ValueError(
            "fertilizer_form is unset (FertilizerProfile.fertilizer_form is None when the prompt "
            "does not pin the applied N form); pass one of: ammonium, ammonium_nitrate, nitrate, "
            "organic, urea."
        )
    return _normalize_key(raw, FERTILIZER_FORM_ALIASES, "fertilizer_form", IPCC_FRAC_GASF)  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Factor provenance registry (consumed by tests and docs)
# ---------------------------------------------------------------------------
FactorStatus = Literal["derived", "literature", "assumption", "placeholder", "unverified"]


@dataclass(frozen=True)
class FactorProvenance:
    """Source and status label for one modelling factor."""

    status: FactorStatus
    source: str


IPCC_FACTOR_PROVENANCE: dict[str, FactorProvenance] = {
    "IPCC_EF1": FactorProvenance("literature", "IPCC (2019 Refinement) Vol. 4 Ch. 11, Table 11.1 EF1"),
    "IPCC_EF4": FactorProvenance(
        "literature", "IPCC (2019 Refinement) Vol. 4 Ch. 11, Table 11.3 EF4 (wet 0.014, dry 0.005, agg. 0.010)"
    ),
    "IPCC_EF5": FactorProvenance("literature", "IPCC (2006/2019) Vol. 4 Ch. 11, Table 11.3 EF5 = 0.011"),
    "IPCC_FRAC_GASF": FactorProvenance("literature", "IPCC (2006/2019) Vol. 4 Ch. 11, Table 11.3 FracGASF"),
    "IPCC_FRAC_LEACH": FactorProvenance("literature", "IPCC (2006/2019) Vol. 4 Ch. 11, Table 11.3 FracLEACH"),
    "P_RUNOFF_FRAC_DEFAULT": FactorProvenance(
        "placeholder", "1-2% P2O5 runoff screening default; TODO owner: replace with catchment data"
    ),
    "NOX_FRACTION_OF_VOLATILIZED_N": FactorProvenance(
        "assumption", "5% NOx share of volatilized reactive N; literature vent splits span 2-15%"
    ),
    "NBPT_NH3_REDUCTION": FactorProvenance(
        "placeholder", "NBPT urease inhibitor 50% NH3 reduction; TODO owner: cite a specific meta-analysis"
    ),
    "DCD_N2O_REDUCTION": FactorProvenance(
        "placeholder", "DCD nitrification inhibitor 35% direct N2O reduction; TODO owner: cite a specific meta-analysis"
    ),
    "OSTWALD_NH3_YIELD": FactorProvenance("assumption", "Ostwald NH3 -> HNO3 conversion 95%"),
    "AN_NH3_PER_T": FactorProvenance(
        "derived", "Neutralization 17.031/80.043 + Ostwald feed 0.7872 x 0.2845 = 0.4367 t NH3/t AN"
    ),
    "PO4_PER_P2O5": FactorProvenance("derived", "2 x M(PO4) / M(P2O5) = 2 x 94.971 / 141.944"),
    "UREA_HYDROLYSIS_CO2_KG_PER_T": FactorProvenance(
        "derived", "IPCC Vol. 4 Eq. 11.13: 0.20 t C/t urea x 44/12 = 733.33 kg CO2/t"
    ),
}


# ---------------------------------------------------------------------------
# NPK carrier solver
# ---------------------------------------------------------------------------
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
    map_kg_per_t: float = 0.0
    tsp_kg_per_t: float = 0.0


def _solve_dap_map(p_kg: float, n_kg: float, grade: str) -> tuple[float, float]:
    """Solve DAP + MAP masses so both P2O5 and N hit the target exactly (2x2 linear system).

    0.46*dap + 0.52*map = P2O5 and 0.18*dap + 0.11*map = N is feasible only inside the DAP/MAP
    N:P ratio window; outside it the grade needs an N-free phosphate carrier (TSP).
    """
    det = DAP_P2O5_FRACTION * MAP_N_FRACTION - MAP_P2O5_FRACTION * DAP_N_FRACTION
    dap = (MAP_N_FRACTION * p_kg - MAP_P2O5_FRACTION * n_kg) / det
    map_kg = (DAP_P2O5_FRACTION * n_kg - DAP_N_FRACTION * p_kg) / det
    if dap < -1e-6 or map_kg < -1e-6:
        raise ValueError(
            f"NPK grade {grade} is outside the DAP+MAP N:P2O5 window "
            f"({MAP_N_FRACTION / MAP_P2O5_FRACTION:.3f}-{DAP_N_FRACTION / DAP_P2O5_FRACTION:.3f}); "
            "use p_topup_carrier='tsp' to top up phosphate without co-supplying N."
        )
    return max(0.0, dap), max(0.0, map_kg)


def solve_npk_blend(
    n_pct: float,
    p2o5_pct: float,
    k2o_pct: float,
    *,
    n_carrier: Literal["urea", "ammonium_nitrate"] = "urea",
    p_topup_carrier: PCarrier = "tsp",
) -> NPKBlendResult:
    """Solve exact linear carrier masses (kg/t) so N, P2O5, K2O + inert filler sum to 1,000 kg/t.

    Phosphate comes from DAP up to the grade's N budget (DAP carries 18% N as well as 46%
    P2O5); any remaining P2O5 is topped up with TSP (0-46-0, no co-nutrient) or MAP (11-52-0,
    solved jointly with DAP). Nitrogen above the DAP/MAP share is met with the chosen N carrier
    (``urea`` 46-0-0 or ``ammonium_nitrate`` 34.5-0-0), potash with MOP (0-0-60), and the
    balance is inert filler.

    Raises ValueError for negative inputs and for grades whose minimum carrier mass exceeds
    1,000 kg/t (e.g. NPK 40-40-40 -> 2,065.5 kg/t of carriers).
    """
    if n_pct < 0 or p2o5_pct < 0 or k2o_pct < 0:
        raise ValueError(f"NPK percentages must be non-negative, got ({n_pct}, {p2o5_pct}, {k2o_pct}).")
    grade = f"{n_pct:g}-{p2o5_pct:g}-{k2o_pct:g}"
    carrier_key = _normalize_key(
        n_carrier, _N_CARRIER_ALIASES, "n_carrier", {"urea": None, "ammonium_nitrate": None}
    )
    topup_key = _normalize_key(
        p_topup_carrier, _P_TOPUP_ALIASES, "p_topup_carrier", {"tsp": None, "map": None}
    )

    n_kg = float(n_pct) * 10.0
    p_kg = float(p2o5_pct) * 10.0
    k_kg = float(k2o_pct) * 10.0

    mop_kg = k_kg / MOP_K2O_FRACTION if k_kg > 0 else 0.0
    dap_kg = map_kg = tsp_kg = 0.0
    if p_kg > 0:
        if topup_key == "map":
            dap_kg, map_kg = _solve_dap_map(p_kg, n_kg, grade)
        else:
            # DAP first, limited by whichever constraint binds: covering all P2O5 or all N.
            dap_kg = min(p_kg / DAP_P2O5_FRACTION, n_kg / DAP_N_FRACTION)
            tsp_kg = max(0.0, p_kg - DAP_P2O5_FRACTION * dap_kg) / TSP_P2O5_FRACTION

    n_from_p_carriers = DAP_N_FRACTION * dap_kg + MAP_N_FRACTION * map_kg
    remaining_n_kg = n_kg - n_from_p_carriers
    if remaining_n_kg < -1e-6:
        raise ValueError(
            f"NPK grade {grade} cannot be formulated: phosphate carriers already supply "
            f"{n_from_p_carriers / 10.0:.2f}% N > {n_pct:g}% N."
        )
    n_frac = UREA_N_FRACTION if carrier_key == "urea" else AN_N_FRACTION
    n_carrier_kg = max(0.0, remaining_n_kg) / n_frac

    carrier_sum = dap_kg + map_kg + tsp_kg + mop_kg + n_carrier_kg
    if carrier_sum > 1000.0 + 1e-6:
        raise ValueError(
            f"Physically impossible NPK grade {grade}: "
            f"minimum carriers require {carrier_sum:,.1f} kg/t (> 1,000 kg/t)."
        )

    filler_kg = max(0.0, 1000.0 - carrier_sum)
    return NPKBlendResult(
        n_pct=float(n_pct),
        p2o5_pct=float(p2o5_pct),
        k2o_pct=float(k2o_pct),
        n_carrier=carrier_key,  # type: ignore[arg-type]
        dap_kg_per_t=round(dap_kg, 4),
        mop_kg_per_t=round(mop_kg, 4),
        n_carrier_kg_per_t=round(n_carrier_kg, 4),
        filler_kg_per_t=round(filler_kg, 4),
        total_kg_per_t=round(dap_kg + map_kg + tsp_kg + mop_kg + n_carrier_kg + filler_kg, 4),
        map_kg_per_t=round(map_kg, 4),
        tsp_kg_per_t=round(tsp_kg, 4),
    )


# ---------------------------------------------------------------------------
# IPCC field emissions
# ---------------------------------------------------------------------------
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
    frac_leach_override: Optional[float] = None,
) -> FieldEmissionsResult:
    """Calculate Tier 1/2 field air & water exchanges for applied fertilizer nutrients.

    ``climate_zone`` and ``fertilizer_form`` are resolved strictly: unknown keys raise ValueError,
    while documented aliases (``nitrate_can``, ``humid``, ...) are normalized with a
    FertilizerAliasWarning. Omitting ``fertilizer_form`` assumes surface **urea** (FracGASF 0.15):
    pass the form explicitly for AN/CAN (0.05), ammonium-based (0.08) or nitrate-based (0.01)
    products, otherwise their NH3 and indirect N2O are overstated. ``frac_leach_override``
    supplies a non-zero FracLEACH for irrigated dry-climate systems, where the IPCC dry default
    of 0 would otherwise suppress leaching.
    """
    if n_applied_kg < 0 or p2o5_applied_kg < 0 or urea_applied_kg < 0:
        raise ValueError(
            "Applied nutrient masses must be non-negative, got "
            f"(N={n_applied_kg}, P2O5={p2o5_applied_kg}, urea={urea_applied_kg}). "
            "Model substitution credits with a negative-scaling flow, not a negative emission input."
        )
    zone = resolve_climate_zone(climate_zone)
    form = resolve_fertilizer_form(fertilizer_form)
    if inhibitor_mode not in ("none", "nbpt_urease", "dcd_nitrification", "double_inhibitor"):
        raise ValueError(
            f"Unknown inhibitor_mode {inhibitor_mode!r}; allowed values: "
            "none, nbpt_urease, dcd_nitrification, double_inhibitor."
        )
    if not 0.0 <= float(p_runoff_frac) <= 1.0:
        raise ValueError(f"p_runoff_frac must be in [0, 1], got {p_runoff_frac}.")
    if frac_leach_override is not None and not 0.0 <= float(frac_leach_override) <= 1.0:
        raise ValueError(f"frac_leach_override must be in [0, 1], got {frac_leach_override}.")

    n_kg = float(n_applied_kg)
    p_kg = float(p2o5_applied_kg)
    urea_kg = float(urea_applied_kg)

    ef1 = IPCC_EF1[zone]
    ef4 = IPCC_EF4[zone]
    frac_gasf = IPCC_FRAC_GASF[form]
    frac_leach = IPCC_FRAC_LEACH[zone] if frac_leach_override is None else float(frac_leach_override)

    red_ui = NBPT_NH3_REDUCTION if inhibitor_mode in ("nbpt_urease", "double_inhibitor") else 0.0
    red_ni = DCD_N2O_REDUCTION if inhibitor_mode in ("dcd_nitrification", "double_inhibitor") else 0.0

    direct_n2o = n_kg * ef1 * (1.0 - red_ni) * N2O_N_TO_N2O
    vol_n = n_kg * frac_gasf * (1.0 - red_ui)
    nh3_kg = vol_n * NH3_N_TO_NH3
    # Screening split of volatilized reactive N into NOx (assumption, not an IPCC factor).
    nox_kg = vol_n * NOX_FRACTION_OF_VOLATILIZED_N * NOX_N_TO_NOX
    indirect_n2o_vol = vol_n * ef4 * N2O_N_TO_N2O

    leached_n = n_kg * frac_leach
    indirect_n2o_leach = leached_n * IPCC_EF5 * N2O_N_TO_N2O
    nitrate_water_kg = leached_n * NO3_N_TO_NO3

    # PO4(3-) lost to freshwater: P2O5 runoff share x stoichiometric PO4/P2O5 ratio.
    phosphate_water_kg = p_kg * float(p_runoff_frac) * PO4_PER_P2O5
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


def field_emission_parameters(
    *,
    n_applied_kg: float,
    p2o5_applied_kg: float = 0.0,
    urea_applied_kg: float = 0.0,
    climate_zone: ClimateZone = "temperate_default",
    fertilizer_form: FertilizerForm = "urea",
    inhibitor_mode: InhibitorMode = "none",
    biogenic_urea_co2: bool = False,
    p_runoff_frac: float = P_RUNOFF_FRAC_DEFAULT,
    frac_leach_override: Optional[float] = None,
) -> dict[str, float]:
    """Return field emissions keyed by playbook parameter name (kg per 1,000 kg product).

    This is the single bridge between the physics module and the playbook templates: the resolver
    overwrites whichever of these names the active playbook declares, so a diagram can never carry
    hand-copied field values that have drifted from the IPCC calculation.
    """
    res = compute_field_emissions(
        n_applied_kg=n_applied_kg,
        p2o5_applied_kg=p2o5_applied_kg,
        urea_applied_kg=urea_applied_kg,
        climate_zone=climate_zone,
        fertilizer_form=fertilizer_form,
        inhibitor_mode=inhibitor_mode,
        biogenic_urea_co2=biogenic_urea_co2,
        p_runoff_frac=p_runoff_frac,
        frac_leach_override=frac_leach_override,
    )
    return {
        "FIELD_DIRECT_N2O_KG_PER_T": res.direct_n2o_kg,
        "FIELD_N2O_INDIRECT_VOL_KG_PER_T": res.indirect_n2o_vol_kg,
        "FIELD_N2O_INDIRECT_LEACH_KG_PER_T": res.indirect_n2o_leach_kg,
        "FIELD_NOX_KG_PER_T": res.nox_kg,
        "FIELD_NH3_KG_PER_T": res.nh3_kg,
        "FIELD_NITRATE_KG_PER_T": res.nitrate_water_kg,
        "FIELD_P_RUNOFF_KG_PER_T": res.phosphate_water_kg,
        "FIELD_CO2_HYDROLYSIS_KG_PER_T": res.urea_hydrolysis_co2_kg,
    }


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
