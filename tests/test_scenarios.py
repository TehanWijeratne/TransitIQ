"""Tests for the Phase 8 scenario explorer."""

import numpy as np
import pandas as pd
import pytest

from src import config
from src.modelling.evaluate import moving_block_indices
from src.scenarios import common, diversions, routes, weather
from src.scenarios.common import HYPOTHETICAL, MODEL, OBSERVED, OutOfRangeError, ScenarioResult


# ------------------------------------------------------------------ common
def test_result_requires_valid_evidence_labels():
    with pytest.raises(ValueError):
        ScenarioResult("x", common.STRONG, {"t": pd.DataFrame({"a": [1]})})
    with pytest.raises(ValueError):
        ScenarioResult("x", common.STRONG, {"t": pd.DataFrame({"evidence_type": ["Guess"]})})
    ScenarioResult("x", common.STRONG, {"t": pd.DataFrame({"evidence_type": [OBSERVED, MODEL, HYPOTHETICAL]})})


def test_inputs_outside_observed_range_are_refused():
    with pytest.raises(OutOfRangeError):
        common.check_range("t", 40, 10, 36.8)
    with pytest.raises(OutOfRangeError):
        weather.storm_season_arithmetic((100, 80, 120), 31)


def test_storm_arithmetic_is_labelled_hypothetical():
    t = weather.storm_season_arithmetic((100, 80, 120), 5)
    assert t["evidence_type"].iloc[0] == HYPOTHETICAL and t["extra_incidents"].iloc[0] == 500


def test_moving_block_indices_are_consecutive_runs():
    idx = moving_block_indices(100, 30, 7, np.random.default_rng(0))
    assert len(idx) == 30 and idx.max() < 100
    for b in range(4):                                   # 4 full blocks of 7
        assert (np.diff(idx[b * 7:(b + 1) * 7]) == 1).all()


# ------------------------------------------------------------------ snow (real data, small settings)
@pytest.fixture(scope="module")
def bus_data():
    try:
        return weather.snow_data("bus")
    except FileNotFoundError:
        pytest.skip("processed data not available")


@pytest.fixture(scope="module")
def snow_small(bus_data):
    unc = weather.snow_irr_uncertainty(bus_data, n_boot=20, seed=1)
    return unc, weather.snow_scenario("bus", data=bus_data, uncertainty=unc, n_sim=500, seed=1)


def test_snow_off_reproduces_the_model(bus_data, snow_small):
    _, r = snow_small
    m = weather.fit_snow_model(bus_data)
    comp = weather.comparable_days(bus_data)               # these days already have every weather flag = 0
    base = r.tables["summary"].set_index("quantity").loc["Expected incidents, comparable ordinary day", "estimate"]
    assert base == pytest.approx(m.predict(comp).mean())
    on = r.tables["summary"].set_index("quantity").loc["Expected incidents, same days with heavy snow", "estimate"]
    assert on / base == pytest.approx(m.irr().loc["heavy_snow", "IRR"])


def test_snow_layers_widen_and_labels(snow_small):
    _, r = snow_small
    s = r.tables["summary"]
    assert set(s["evidence_type"]) == {MODEL} and set(r.tables["storm_days"]["evidence_type"]) == {OBSERVED}
    width = (s["high_95"] - s["low_95"]).to_numpy()
    assert width[3] > width[1]                            # one day (day-to-day) is wider than the expected value
    assert len(r.tables["storm_days"]) == 8


def test_snow_is_reproducible(bus_data, snow_small):
    unc, r = snow_small
    r2 = weather.snow_scenario("bus", data=bus_data, uncertainty=unc, n_sim=500, seed=1)
    pd.testing.assert_frame_equal(r.tables["summary"], r2.tables["summary"])
    unc2 = weather.snow_irr_uncertainty(bus_data, n_boot=20, seed=1)
    np.testing.assert_array_equal(unc["boot_log_irr"], unc2["boot_log_irr"])


# ------------------------------------------------------------------ heat
def _season(years=(2025, 2026), seed=0, beta=0.15, spell=2.0):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({"date": pd.concat([pd.Series(pd.date_range(f"{y}-05-01", f"{y}-09-30")) for y in years], ignore_index=True)})
    d["temp_max_c"] = np.clip(rng.normal(26, 4, len(d)), 12, 37).round(1)
    d["year"], d["month"] = d["date"].dt.year, d["date"].dt.month
    d["weekend"] = (d["date"].dt.day_of_week >= 5).astype(int)
    d["first_spell"] = weather.first_spell_flag(d)
    mu = np.exp(-3 + beta * d["temp_max_c"] + spell * d["first_spell"])
    d["hvac"] = rng.poisson(mu)
    return d


def test_first_spell_flags_only_first_run_each_year():
    d = pd.DataFrame({"date": pd.date_range("2025-06-01", periods=8).append(pd.date_range("2026-06-01", periods=3)),
                      "temp_max_c": [30, 33, 34, 25, 33, 33, 20, 35, 33, 20, 33]})
    assert weather.first_spell_flag(d).tolist() == [0, 1, 1, 0, 0, 0, 0, 0, 1, 0, 0]


def test_temperature_bands_cover_every_day():
    d = _season()
    t = weather.temperature_band_table(d).set_index("daily_max_band_C")
    assert t.loc["Total", "days"] == len(d)
    assert t.drop(["Total", "Missing temperature"])["days"].sum() + t.loc["Missing temperature", "days"] == len(d)
    assert t.loc["Total", "hvac_incidents"] == d["hvac"].sum()


def test_temperature_bands_real_data_reconcile():
    try:
        d = weather.hvac_daily()
    except FileNotFoundError:
        pytest.skip("processed data not available")
    t = weather.temperature_band_table(d).set_index("daily_max_band_C")
    n_days = (pd.Timestamp(config.STUDY_END) - pd.Timestamp(config.STUDY_START)).days + 1
    assert t.loc["Total", "days"] == n_days == 669
    assert t.drop("Total")["days"].sum() == n_days


def test_heat_selection_keeps_a_strong_consistent_signal():
    sel = weather.heat_model_selection(_season(seed=3, beta=0.2, spell=2.0))
    assert sel["decision"] in {"first_spell", "temperature_only"}
    assert sel["rules"].set_index("rule").loc["T1", "passed"]


def test_heat_selection_falls_back_when_no_signal():
    sel = weather.heat_model_selection(_season(seed=4, beta=0.0, spell=0.0))
    assert sel["decision"] == "observed_only"


def test_heat_scenario_observed_only_and_range():
    d = _season(seed=4, beta=0.0, spell=0.0)
    sel = weather.heat_model_selection(d)
    r = weather.heat_scenario(30, daily=d, selection=sel)
    assert "model" not in r.tables and r.evidence_grade == common.DESCRIPTIVE
    with pytest.raises(OutOfRangeError):
        weather.heat_scenario(45, daily=d, selection=sel)


# ------------------------------------------------------------------ routes
DATES = pd.date_range("2025-01-01", "2025-03-31")


def _route_inc(n_per_day=2, line="R1", long_every=3):
    rows = []
    for k, day in enumerate(DATES):
        for j in range(n_per_day):
            rows.append({"mode": "bus", "line": line, "date": day, "min_delay": 45 if (k + j) % long_every == 0 else 10,
                         "is_diversion": False, "is_replacement_bus": False, "route_type": "Regular"})
    return pd.DataFrame(rows)


def test_route_totals_constant_series_are_exact():
    days = routes.route_day_matrix(_route_inc(), DATES, "bus", "R1")
    sims = routes.period_totals(days, 28, n_boot=50, seed=0)
    assert (sims["incidents"] == 56).all()


def test_route_day_matrix_includes_zero_days_and_excludes_diversions():
    inc = _route_inc().iloc[::5].copy()
    inc.loc[inc.index[:3], "is_diversion"] = True
    m = routes.route_day_matrix(inc, DATES, "bus", "R1")
    assert len(m) == len(DATES) and (m["incidents"] == 0).any()
    assert m["incidents"].sum() == len(inc) - 3


def test_route_scenario_labels_reproducible_and_guards():
    inc = pd.concat([_route_inc(), _route_inc(n_per_day=1, line="TINY").iloc[:10]])
    r1 = routes.route_period_scenario(inc, DATES, "bus", "R1", horizon_days=30, n_boot=200, seed=7)
    r2 = routes.route_period_scenario(inc, DATES, "bus", "R1", horizon_days=30, n_boot=200, seed=7)
    pd.testing.assert_frame_equal(r1.tables["frequency"], r2.tables["frequency"])
    assert r1.tables["frequency"]["evidence_type"].eq(MODEL).all()
    assert r1.tables["severity_profile"]["evidence_type"].eq(OBSERVED).all()
    with pytest.raises(ValueError):
        routes.route_period_scenario(inc, DATES, "bus", "TINY")          # < 50 incidents
    with pytest.raises(ValueError):
        routes.route_period_scenario(inc, DATES, "bus", "Unmapped")      # pseudo-route
    with pytest.raises(OutOfRangeError):
        routes.route_period_scenario(inc, DATES, "bus", "R1", horizon_days=1000)


# ------------------------------------------------------------------ diversions
def _div_inc():
    return pd.DataFrame({"mode": ["bus"] * 4, "line": ["A", "A", "A", "B"],
                         "date": pd.to_datetime(["2025-01-01", "2025-01-02", "2025-02-01", "2025-02-01"]),
                         "year_month": ["2025-01", "2025-01", "2025-02", "2025-02"],
                         "min_delay": [10, 200, 30, 60], "is_diversion": [False, True, False, True]})


def test_reporting_comparison_shares():
    t = diversions.reporting_comparison(_div_inc()).set_index("mode")
    assert t.loc["bus", "delay_minutes_incl_div"] == 300 and t.loc["bus", "delay_minutes_excl_div"] == 40
    assert t.loc["bus", "diversion_share_of_minutes_pct"] == pytest.approx(260 / 300 * 100)
    assert t["evidence_type"].eq(OBSERVED).all()


def test_route_monthly_split_adds_up():
    t = diversions.route_monthly_split(_div_inc(), "bus", "A")
    assert (t["incident_minutes"] + t["diversion_minutes"]).sum() == 240
    assert t.set_index("year_month").loc["2025-01", "diversion_minutes"] == 200
