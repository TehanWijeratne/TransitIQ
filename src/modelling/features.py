"""Feature engineering for daily incident forecasting, built to prevent target leakage.

Forecast setting
----------------
A forecast for day t is made at the end of day t-1. So, for target y_t:
  - incident history: only days <= t-1          (lags, rolling means)
  - calendar for day t: known in advance        (weekday, holiday, month)
  - weather for day t: NOT observed at t-1. We use the observed value as a
    stand-in for a weather FORECAST ("perfect-forecast" assumption). Results
    with weather are therefore an optimistic upper bound. Every model is also
    evaluated without same-day weather, so the value of weather can be judged
    honestly.
  - snowfall on days t-1 and t-2 IS known at t-1 (storm aftermath).

Every lag/rolling feature is built with .shift(1) or more, so the value of
y_t can never enter its own features. tests/test_modelling.py checks this by
changing y_t and confirming no feature on day t changes.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src import config

HEAVY_SNOW_CM = 10        # Phase 4 threshold
EXTREME_COLD_C = -10      # mean daily temperature, Phase 4
HEAVY_RAIN_MM = 15
HEAT_MAX_C = 30           # max daily temperature; candidate tested in Phase 6

CALENDAR_FEATURES = ["weekday_num", "is_holiday", "month"]
LAG_FEATURES = ["lag_1", "lag_7", "roll_7", "roll_28", "same_weekday_4w"]
WEATHER_FEATURES = ["heavy_snow", "snow_cm", "extreme_cold", "temp_mean_c", "heavy_rain", "rain_mm", "heat", "temp_max_c"]
KNOWN_WEATHER_FEATURES = ["aftermath", "snow_prev2"]     # past snowfall: known at forecast time


def load_series(level: str = "network") -> pd.DataFrame:
    """Daily incident series with calendar + weather. level = 'network' or a mode name."""
    daily = pd.read_parquet(config.PROCESSED_DIR / "daily_mode.parquet")
    keep = ["date", "weekday_num", "is_holiday", "month", "temp_max_c", "temp_mean_c", "rain_mm", "snow_cm"]
    if level == "network":
        y = daily.groupby("date", as_index=False)["incidents"].sum()
        base = daily.drop_duplicates("date")[keep]
        df = base.merge(y, on="date")
    else:
        df = daily.loc[daily["mode"] == level, keep + ["incidents"]].copy()
    return df.sort_values("date").reset_index(drop=True)


def add_features(df: pd.DataFrame, target: str = "incidents") -> pd.DataFrame:
    """Add lag, rolling, calendar and weather features. Input must be one row per consecutive day."""
    out = df.sort_values("date").reset_index(drop=True).copy()
    assert out["date"].diff().dropna().eq(pd.Timedelta(days=1)).all(), "series must be daily without gaps"
    y = out[target].astype(float)

    # --- incident history: everything shifted by >= 1 day ---
    out["lag_1"] = y.shift(1)                                  # yesterday
    out["lag_7"] = y.shift(7)                                  # same weekday last week
    out["roll_7"] = y.shift(1).rolling(7).mean()               # last week's level
    out["roll_28"] = y.shift(1).rolling(28).mean()             # last 4 weeks' level
    out["same_weekday_4w"] = pd.concat([y.shift(k) for k in (7, 14, 21, 28)], axis=1).mean(axis=1)

    # --- calendar (known in advance) ---
    out["is_holiday"] = out["is_holiday"].astype(int)

    # --- weather for day t (perfect-forecast stand-in) ---
    out["heavy_snow"] = (out["snow_cm"] >= HEAVY_SNOW_CM).astype(int)
    out["extreme_cold"] = (out["temp_mean_c"] < EXTREME_COLD_C).astype(int)
    out["heavy_rain"] = (out["rain_mm"] >= HEAVY_RAIN_MM).astype(int)
    out["heat"] = (out["temp_max_c"] >= HEAT_MAX_C).astype(int)

    # --- past weather (known at forecast time) ---
    out["snow_prev2"] = out["snow_cm"].shift(1).fillna(0) + out["snow_cm"].shift(2).fillna(0)
    out["aftermath"] = (out["snow_prev2"] >= HEAVY_SNOW_CM).astype(int)
    return out


def feature_sets() -> dict[str, list[str]]:
    """Named feature sets, so we can measure what each group of features adds."""
    return {
        "calendar+history": CALENDAR_FEATURES + LAG_FEATURES + KNOWN_WEATHER_FEATURES,
        "calendar+history+weather": CALENDAR_FEATURES + LAG_FEATURES + KNOWN_WEATHER_FEATURES + WEATHER_FEATURES,
    }


def split(df: pd.DataFrame, valid_start: str = "2025-10-01", test_start: str = "2026-01-01") -> dict[str, pd.DataFrame]:
    """Chronological split. Rows without full lag history (first 28 days) are dropped.

    train : 2025-01-29 .. 2025-09-30   fit candidate models
    valid : 2025-10-01 .. 2025-12-31   choose settings / compare models
    test  : 2026-01-01 .. 2026-10-31   final out-of-time evaluation (refit on all of 2025 first)
    """
    usable = df.dropna(subset=LAG_FEATURES)
    return {
        "train": usable[usable["date"] < valid_start],
        "valid": usable[(usable["date"] >= valid_start) & (usable["date"] < test_start)],
        "train_full": usable[usable["date"] < test_start],
        "test": usable[usable["date"] >= test_start],
    }
