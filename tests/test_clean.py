"""Tests for the Phase 2 cleaning pipeline.

Two kinds of test:
1. **Unit tests** check small functions on hand-made inputs whose correct answer
   we know (e.g. "KENENDY STATION" must become "KENNEDY").
2. **Data tests** run the full pipeline on the real files and check *invariants*:
   properties that must always hold (no duplicate rows, one weather row per day, ...).

Run from the project root:  python -m pytest -q
"""

import datetime as dt

import pandas as pd
import pytest

from src import config
from src.data.clean import (_parse_station, build_calendar, clean_subway_stations, map_subway_line,
                            ontario_holidays, run_pipeline)


# ------------------------------------------------------------------ unit tests
@pytest.mark.parametrize("label, expected", [
    ("YU", "Line 1"), ("YUS", "Line 1"), ("BD", "Line 2"), ("SHP", "Line 4"),
    ("YU/BD", "Multiple lines"), ("YU / BD", "Multiple lines"), ("LINE1/2", "Multiple lines"),
    ("LINE 2 BLOOR-DANFORTH", "Line 2"), ("504 KING", "Unmapped"), (None, "Unmapped"),
])
def test_map_subway_line(label, expected):
    assert map_subway_line(label) == expected


@pytest.mark.parametrize("label, expected", [
    ("KENNEDY BD STATION", "KENNEDY"),          # platform suffix removed
    ("BLOOR STATION", "BLOOR-YONGE"),           # interchange halves merged
    ("YONGE BD STATION", "BLOOR-YONGE"),
    ("PIONEER VILLAGE STATIO", "PIONEER VILLAGE"),   # truncated label
    ("APPROACHING FINCH STATION", "FINCH"),     # positional prefix
    ("UNION STATION (LEAVING", "UNION"),
    ("SHEPPARD - YONGE STATION", "SHEPPARD-YONGE"),
    ("EGLINTON WEST STATION", "CEDARVALE"),     # renamed station
    ("UNION TO KING STATION", None),            # segment, not a station
    ("GREENWOOD YARD", None),                   # not a station
])
def test_parse_station(label, expected):
    result = _parse_station(label)
    assert (pd.isna(result) if expected is None else result == expected)


def test_fuzzy_station_matching_fixes_rare_typos_only():
    labels = pd.Series(["KENNEDY STATION"] * 30 + ["KENENDY STATION"] + ["WARDEN STATION"] * 30)
    out = clean_subway_stations(labels, min_count=20)
    assert set(out.unique()) == {"KENNEDY", "WARDEN"}


def test_holidays_known_dates():
    hol = ontario_holidays([2025, 2026]).set_index("holiday_name")["date"]
    assert dt.date(2025, 4, 18) in hol.dt.date.values          # Good Friday 2025
    assert dt.date(2026, 5, 18) in hol.dt.date.values          # Victoria Day 2026 (May 25 is a Monday)
    assert dt.date(2025, 2, 17) in hol.dt.date.values          # Family Day 2025


def test_calendar_is_complete_and_consistent():
    cal = build_calendar()
    assert len(cal) == 669 and cal["date"].is_unique
    assert (cal.loc[cal["month"].isin([12, 1, 2]), "season"] == "Winter").all()
    assert (cal["is_weekend"] == cal["date"].dt.weekday.ge(5)).all()


# ------------------------------------------------------------------ data tests
@pytest.fixture(scope="module")
def outputs():
    return run_pipeline(write=False)


def test_no_duplicates_remain(outputs):
    inc = outputs["incidents_clean"]
    key = ["mode", "timestamp", "line", "location_raw", "code", "min_delay", "min_gap", "bound", "vehicle"]
    assert not inc.duplicated(subset=key).any()


def test_row_accounting(outputs):
    """Rows out = rows in - rows removed. Nothing disappears silently."""
    log = outputs["log"].set_index("step")
    removed = log.loc[["remove_exact_duplicates", "remove_near_duplicates"], "rows_affected"].sum()
    assert len(outputs["incidents_clean"]) == 189_335 - removed


def test_dates_in_study_period_and_weekday_derived(outputs):
    inc = outputs["incidents_clean"]
    assert inc["date"].between(config.STUDY_START, config.STUDY_END).all()
    assert (inc["weekday"] == inc["date"].dt.day_name()).all()


def test_severity_and_flags_consistent(outputs):
    inc = outputs["incidents_clean"]
    assert inc["severity"].notna().all()
    assert (inc["is_severe"] == (inc["min_delay"] >= config.SEVERE_DELAY_MIN)).all()
    assert (inc.loc[inc["is_zero_delay"], "severity"] == "No delay").all()
    assert inc["is_peak"].le(inc["day_type"].eq("Weekday")).all()    # peak only on weekdays


def test_daily_table_grid_and_totals(outputs):
    daily, inc = outputs["daily_mode"], outputs["incidents_clean"]
    assert len(daily) == 669 * 3                                     # every date x mode present
    assert daily["incidents"].sum() == len(inc)                      # totals reconcile
    assert daily["delay_minutes"].sum() == inc["min_delay"].sum()
    assert daily[["temp_mean_c", "precip_mm", "snow_cm", "rain_mm"]].notna().all().all()


def test_weather_one_row_per_day(outputs):
    w = outputs["weather_daily"]
    assert len(w) == 669 and w["date"].is_unique
