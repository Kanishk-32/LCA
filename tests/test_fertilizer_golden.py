"""Locked IPCC (2019) Vol. 4 Ch. 11 golden values for the fertilizer pipeline (Round 3, Task 7).

Every expectation is written out as a hand-computed formula in the test body, so a drift in any
molar mass, emission factor, or factor-table row shows up as a named failure rather than as a
silently different number. Tolerance is 5e-4 relative: the reference table quotes 4-5 significant
figures, so a last-digit delta (e.g. 0.020643 -> 0.02065 for AN N2O) must not fail the build.

Constants assumed by the reference table:
    GWP100 N2O (IPCC AR6) = 273 kg CO2e/kg       (data/starter/methods/gwp100_ar6.csv)
    EF1 = 0.010 temperate / 0.016 wet            (IPCC 2019 Refinement)
    EF4 = 0.010 temperate / 0.014 wet            (IPCC Table 11.3 default; wet = regional refinement)
    EF5 = 0.011                                  (IPCC Table 11.3)
    FracLEACH = 0.24                             (IPCC Table 11.3, wet & aggregate)
    FracGASF = 0.15 urea / 0.05 ammonium nitrate (IPCC Table 11.3)
    Molar N2O-N -> N2O = 44.009/28.014 = 1.570964
    Molar NH3-N  -> NH3 = 17.031/14.007 = 1.215892
    Molar NO3-N  -> NO3- = 62.004/14.007 = 4.426644
"""

from __future__ import annotations

import pytest

from ecolens.engine.fertilizer_physics import (
    N2O_N_TO_N2O,
    NH3_N_TO_NH3,
    NO3_N_TO_NO3,
    UREA_HYDROLYSIS_CO2_KG_PER_T,
    compute_field_emissions,
)

TOL = 5e-4
AR6_N2O_GWP100 = 273.0


def test_molar_conversion_factors_match_reference_table() -> None:
    """44.009/28.014 = 1.570964 kg N2O/kg N2O-N, 17.031/14.007 = 1.215892 kg NH3/kg N, 62.004/14.007 = 4.426644."""
    assert N2O_N_TO_N2O == pytest.approx(1.570964, rel=TOL)
    assert NH3_N_TO_NH3 == pytest.approx(1.215892, rel=TOL)
    assert NO3_N_TO_NO3 == pytest.approx(4.426644, rel=TOL)


def test_one_kg_n_urea_temperate_aggregated() -> None:
    """Urea, EF1 0.010, FracGASF 0.15, FracLEACH 0.24:
    N2O = 0.010*1.570964 + 0.15*0.010*1.570964 + 0.24*0.011*1.570964 = 0.015710+0.002356+0.004147 = 0.02222
    NH3 = 0.15*1.215892 = 0.18238 -> 0.1824 ; NO3- = 0.24*4.426644 = 1.06239 -> 1.0624
    CO2e from N2O = 0.02222*273 = 6.066 kg CO2e/kg N."""
    res = compute_field_emissions(
        n_applied_kg=1.0,
        climate_zone="temperate_default",
        fertilizer_form="urea",
    )
    assert res.total_n2o_kg == pytest.approx(0.02222, rel=TOL)
    assert res.nh3_kg == pytest.approx(0.1824, rel=TOL)
    assert res.nitrate_water_kg == pytest.approx(1.0624, rel=TOL)
    assert res.total_n2o_kg * AR6_N2O_GWP100 == pytest.approx(6.066, rel=TOL)


def test_one_kg_n_ammonium_nitrate_temperate_aggregated() -> None:
    """AN/CAN, FracGASF 0.05: N2O = 0.015710 + 0.05*0.010*1.570964 + 0.004147 = 0.02064 -> 0.02065
    NH3 = 0.05*1.215892 = 0.060801 -> 0.0608 ; NO3- unchanged at 1.0624 ; CO2e = 0.02065*273 = 5.637."""
    res = compute_field_emissions(
        n_applied_kg=1.0,
        climate_zone="temperate_default",
        fertilizer_form="ammonium_nitrate",
    )
    assert res.total_n2o_kg == pytest.approx(0.02065, rel=TOL)
    assert res.nh3_kg == pytest.approx(0.0608, rel=TOL)
    assert res.nitrate_water_kg == pytest.approx(1.0624, rel=TOL)
    assert res.total_n2o_kg * AR6_N2O_GWP100 == pytest.approx(5.637, rel=TOL)


def test_one_kg_n_urea_wet_climate() -> None:
    """Wet: EF1 0.016, EF4 0.014 -> N2O = 0.025135 + 0.15*0.014*1.570964 + 0.004147 = 0.032582 -> 0.03259
    NH3 and NO3- are climate-independent here (same FracGASF / FracLEACH) ; CO2e = 0.03259*273 = 8.897."""
    res = compute_field_emissions(
        n_applied_kg=1.0,
        climate_zone="wet",
        fertilizer_form="urea",
    )
    assert res.total_n2o_kg == pytest.approx(0.03259, rel=TOL)
    assert res.nh3_kg == pytest.approx(0.1824, rel=TOL)
    assert res.nitrate_water_kg == pytest.approx(1.0624, rel=TOL)
    assert res.total_n2o_kg * AR6_N2O_GWP100 == pytest.approx(8.897, rel=TOL)


def test_one_tonne_urea_field_application() -> None:
    """1 t granular urea = 460 kg N (46-0-0), temperate, no inhibitor:
    N2O = 460*0.0222134 = 10.218 -> 10.221 ; NH3 = 460*0.15*1.215892 = 83.90 ;
    NO3- = 460*0.24*4.426644 = 488.7 ; N2O CO2e = 10.221*273 = 2,790.4 ;
    plus soil hydrolysis CO2 733.33 -> 3,523.7 kg CO2e/t urea cradle-to-grave."""
    res = compute_field_emissions(
        n_applied_kg=460.0,
        urea_applied_kg=1000.0,
        climate_zone="temperate_default",
        fertilizer_form="urea",
    )
    assert res.total_n2o_kg == pytest.approx(10.221, rel=TOL)
    assert res.nh3_kg == pytest.approx(83.90, rel=TOL)
    assert res.nitrate_water_kg == pytest.approx(488.7, rel=TOL)
    n2o_co2e = res.total_n2o_kg * AR6_N2O_GWP100
    assert n2o_co2e == pytest.approx(2790.4, rel=TOL)
    assert n2o_co2e + res.urea_hydrolysis_co2_kg == pytest.approx(3523.7, rel=TOL)


def test_150_kg_n_per_hectare_urea() -> None:
    """150 kg N/ha as urea, temperate: N2O = 150*0.0222134 = 3.332 -> 3.333 ;
    NH3 = 150*0.15*1.215892 = 27.36 ; NO3- = 150*0.24*4.426644 = 159.4 ;
    CO2e = 3.333*273 = 909.9 kg CO2e/ha."""
    res = compute_field_emissions(
        n_applied_kg=150.0,
        climate_zone="temperate_default",
        fertilizer_form="urea",
    )
    assert res.total_n2o_kg == pytest.approx(3.333, rel=TOL)
    assert res.nh3_kg == pytest.approx(27.36, rel=TOL)
    assert res.nitrate_water_kg == pytest.approx(159.4, rel=TOL)
    assert res.total_n2o_kg * AR6_N2O_GWP100 == pytest.approx(909.9, rel=TOL)


def test_urea_soil_hydrolysis_co2_is_ipcc_eq_11_13() -> None:
    """0.20 t C/t urea * 44/12 = 733.33 kg CO2/t; fossil-tagged unless biogenic CO2 was used."""
    assert UREA_HYDROLYSIS_CO2_KG_PER_T == pytest.approx(733.33, rel=TOL)
    res = compute_field_emissions(n_applied_kg=0.0, urea_applied_kg=1000.0)
    assert res.urea_hydrolysis_co2_kg == pytest.approx(733.33, rel=TOL)
    assert res.urea_co2_flow_id == "co2_fossil"
