"""Data access and KPI assembly for the dashboard. Pure pandas: no Streamlit here, so it can be tested.

Rules
-----
- Every number comes from the processed data through an existing project function
  (src.analytics.kpis, src.analytics.vulnerability, src.data.clean, src.scenarios.*),
  or from a saved result file in reports/metrics/. Nothing is re-implemented.
- LIVE results respond to the filter-bar controls (descriptive statistics only).
- FIXED results (models, statistical tests, Phase 7 classifications, Phase 8 scenarios)
  are read from their result files and never refitted on a filtered subset.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from src import config
from src.analytics.kpis import kpi_table
from src.analytics.vulnerability import route_profiles
from src.data.clean import build_daily_mode

METRICS = config.PROJECT_ROOT / "reports" / "metrics"
STUDY_START = pd.Timestamp(config.STUDY_START)
STUDY_END = pd.Timestamp(config.STUDY_END)
MODES = ("bus", "streetcar", "subway")
BACKEND = os.environ.get("TRANSITIQ_DATA_BACKEND", "parquet").lower()   # 'parquet' (default) or 'sql'

# Data-sufficiency classes (Phase 7 thresholds). These describe how much data a route has,
# NOT how operationally reliable it is.
SUFFICIENCY = {"reliable": "Rankable", "provisional": "Provisional", "insufficient": "Insufficient data"}
SUFFICIENCY_LONG = {
    "Rankable": f"Rankable: {config.ROUTE_MIN_RELIABLE}+ incidents, ranked and classified",
    "Provisional": f"Provisional: {config.ROUTE_MIN_PROVISIONAL}-{config.ROUTE_MIN_RELIABLE - 1} incidents, shown but not classified",
    "Insufficient data": f"Insufficient data: fewer than {config.ROUTE_MIN_PROVISIONAL} incidents, listed only",
}
PROFILE_DISPLAY = {"Insufficient data (provisional)": "Not classified (provisional)",
                   "Insufficient data (insufficient)": "Not classified (insufficient data)"}


class DataMissingError(FileNotFoundError):
    """The processed data hasn't been built yet (see the setup instructions)."""


# ------------------------------------------------------------------ filters
@dataclass(frozen=True)
class Filters:
    start: date = STUDY_START.date()
    end: date = STUDY_END.date()
    modes: tuple[str, ...] = MODES
    include_diversions: bool = True          # default: headline KPIs INCLUDE diversions

    @property
    def n_days(self) -> int:
        return (pd.Timestamp(self.end) - pd.Timestamp(self.start)).days + 1

    @property
    def full_scope(self) -> bool:
        """Whole study period and all modes (diversion setting aside)."""
        return (self.start, self.end, self.modes) == (STUDY_START.date(), STUDY_END.date(), MODES)

    @property
    def is_default(self) -> bool:
        return self == Filters()

    def scope_label(self, include: bool | None = None) -> str:
        inc = self.include_diversions if include is None else include
        return "including diversions" if inc else "excluding diversions"


def apply_filters(inc: pd.DataFrame, f: Filters, diversions: bool | None = None) -> pd.DataFrame:
    """Date range + modes, then the diversion scope (None = use the filter's setting)."""
    keep = (inc["date"] >= pd.Timestamp(f.start)) & (inc["date"] <= pd.Timestamp(f.end)) & inc["mode"].isin(f.modes)
    out = inc[keep]
    include = f.include_diversions if diversions is None else diversions
    return out if include else out[~out["is_diversion"]]


# ------------------------------------------------------------------ loading
def _parquet(name: str) -> pd.DataFrame:
    p = config.PROCESSED_DIR / f"{name}.parquet"
    if not p.exists():
        raise DataMissingError(f"{p} not found. Build it with: python -m src.data.download, then python -m src.data.clean")
    return pd.read_parquet(p)


def load_incidents() -> pd.DataFrame:
    return _parquet("incidents_clean")


def load_calendar() -> pd.DataFrame:
    return _parquet("calendar")


def load_weather() -> pd.DataFrame:
    return _parquet("weather_daily")


def metric(name: str) -> pd.DataFrame:
    p = METRICS / name
    if not p.exists():
        raise FileNotFoundError(f"{p} not found (re-create with the phase's notebook or `python -m src.scenarios.build`)")
    return pd.read_csv(p, dtype={"line": str})          # route names like "07" must stay text


def metric_json(name: str) -> dict:
    return json.loads((METRICS / name).read_text(encoding="utf-8"))


def cleaning_log() -> dict:
    return json.loads((config.PROCESSED_DIR / "cleaning_log.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ LIVE descriptive results
def headline_kpis(inc: pd.DataFrame, f: Filters, include_diversions: bool) -> dict:
    """Network KPIs for the filtered data via kpi_table (Phase 2/3), for one diversion scope."""
    df = apply_filters(inc, f, diversions=True)
    k = kpi_table(df, exclude_diversions=not include_diversions, n_days=f.n_days).iloc[0]
    scoped = apply_filters(inc, f, diversions=include_diversions)
    return {"incidents": int(k["incidents"]), "incidents_per_day": float(k["incidents_per_day"]),
            "delay_minutes_per_day": float(k["delay_minutes"]) / f.n_days,
            "severe_rate_pct": float(k["severe_rate_pct"]),                          # >= 30 min (network KPI)
            "extreme_rate_pct": float((scoped["min_delay"] >= config.EXTREME_DELAY_MIN).mean() * 100),
            "median_delay": float(k["median_delay"]), "p90_delay": float(k["p90_delay"])}


def mode_table(inc: pd.DataFrame, f: Filters) -> pd.DataFrame:
    """kpi_table by mode, frequency and severity columns kept apart."""
    df = apply_filters(inc, f, diversions=True)
    t = kpi_table(df, by="mode", exclude_diversions=not f.include_diversions, n_days=f.n_days)
    return t[["incidents", "incidents_per_day", "median_delay", "p90_delay", "severe_rate_pct", "zero_delay_pct"]]


def mode_table_sql(include_diversions: bool) -> pd.DataFrame:
    """Same table from the SQL Server view kpi.vw_mode_kpis (full period only). Optional backend."""
    from src.database.connection import read_sql
    scope = "All incidents" if include_diversions else "Excluding diversions"
    t = read_sql("SELECT * FROM kpi.vw_mode_kpis WHERE scope = ?", params=[scope])
    t = t[t["mode_name"] != "Network"].set_index("mode_name").rename_axis("mode")
    return t[["incidents", "incidents_per_day", "median_delay", "p90_delay", "severe_rate_pct", "zero_delay_pct"]]


def daily_table(inc: pd.DataFrame, f: Filters, causes: tuple[str, ...] | None = None) -> pd.DataFrame:
    """Date x mode table rebuilt with the Phase 2 function from the filtered incidents (zero days kept).
    `causes` optionally restricts to cause families."""
    cal = load_calendar()
    cal = cal[(cal["date"] >= pd.Timestamp(f.start)) & (cal["date"] <= pd.Timestamp(f.end))]
    x = apply_filters(inc, f)
    if causes:
        x = x[x["cause_family"].isin(causes)]
    d = build_daily_mode(x, cal, load_weather())
    return d[d["mode"].isin(f.modes)]


def monthly_series(daily: pd.DataFrame) -> pd.DataFrame:
    g = daily.groupby(["year_month", "mode"])
    out = g.agg(days=("date", "size"), incidents=("incidents", "sum"), severe=("severe_incidents", "sum")).reset_index()
    out["incidents_per_day"] = out["incidents"] / out["days"]
    out["severe_share_pct"] = out["severe"] / out["incidents"].replace(0, np.nan) * 100
    return out


# ------------------------------------------------------------------ FIXED results
def route_profiles_fixed() -> pd.DataFrame:
    """Phase 7 classified profiles (full period, diversions excluded by methodology)."""
    p = metric("07_route_profiles.csv")
    p["line"] = p["line"].astype(str)
    p["data_sufficiency"] = p["reliability"].map(SUFFICIENCY)
    p["profile_display"] = p["profile"].replace(PROFILE_DISPLAY)
    return p


def station_profiles(inc: pd.DataFrame) -> pd.DataFrame:
    """Subway stations measured EXACTLY like Phase 7 routes: route_profiles() with station as the unit.

    Frequency = incidents per calendar day (669 days, zero days included); severity = % of incidents
    > 30 min (Wilson CI) and P90 of delayed incidents (exact CI); same 200 / 50 sufficiency classes.
    Full period, fixed. Not classified high/low: Phase 7 didn't classify stations.
    """
    s = inc[(inc["mode"] == "subway") & inc["station"].notna()]
    dates = pd.date_range(STUDY_START, STUDY_END)
    p = route_profiles(s.assign(line=s["station"]), dates)
    p["data_sufficiency"] = p["reliability"].map(SUFFICIENCY)
    return p.rename(columns={"line": "station"})


def exactly_30_share(inc: pd.DataFrame, mode: str = "bus") -> float:
    """% of incidents >= 30 min recorded as exactly 30. Same population as Phase 7 (notebook 07, section 3):
    diversions excluded, records with a route only."""
    x = inc[(inc["mode"] == mode) & ~inc["is_diversion"] & inc["line"].notna() & (inc["min_delay"] >= config.SEVERE_DELAY_MIN)]
    return float((x["min_delay"] == config.SEVERE_DELAY_MIN).mean() * 100)


def headline_values() -> dict:
    """Every number used in the Overview 'key findings' cards, each read from its source file."""
    snow = metric("08_snow_summary.csv").query("day_type == 'weekday'").set_index("quantity")
    extra = snow.loc["Expected EXTRA incidents on a heavy-snow day"]
    one = snow[snow["uncertainty_layer"] == "1+2+3. all sources"].iloc[0]
    irr = metric("08_snow_irr.csv").set_index("method").loc["Model (Wald CI)"]
    storms = metric("08_snow_storm_days.csv")
    rob = metric("07_robustness.csv").query("variant == '2025 vs 2026'").set_index(["mode", "measure"])
    div = metric("08_diversion_network.csv").set_index("mode")
    orr = metric("04_overnight_odds_ratio.csv").set_index("model").loc["+ cause family, route type, day type"]
    per = metric("04_bus_severe_rate_by_period.csv").set_index("period")
    bands = metric("08_temperature_bands.csv").set_index("daily_max_band_C")
    summ = metric_json("08_scenario_summary.json")
    inc = load_incidents()
    bus = inc[(inc["mode"] == "bus") & ~inc["is_diversion"]]
    return {
        "snow_extra": float(extra["estimate"]), "snow_extra_low": float(extra["low_95"]), "snow_extra_high": float(extra["high_95"]),
        "snow_irr": float(irr["IRR"]), "snow_one_day_low": float(one["low_95"]), "snow_one_day_high": float(one["high_95"]),
        "storm_days": int(len(storms)), "storm_days_inside": int(storms["inside_95_interval"].sum()),
        "freq_rho_bus": float(rob.loc[("bus", "incidents_per_day"), "spearman_rho"]),
        "extreme_rho_bus": float(rob.loc[("bus", "extreme_rate_pct"), "spearman_rho"]),
        "div_records_pct_bus": float(div.loc["bus", "share_of_records_pct"]),
        "div_minutes_pct_bus": float(div.loc["bus", "share_of_minutes_pct"]),
        "overnight_or": float(orr["odds_ratio"]), "overnight_or_low": float(orr["ci_low"]), "overnight_or_high": float(orr["ci_high"]),
        "overnight_severe_pct": float(per.loc["Overnight", "severe_%"]),
        "hvac_28_30": float(bands.loc["28-30", "mean_per_day"]), "hvac_34_plus": float(bands.loc[">= 34", "mean_per_day"]),
        "hot_days_32": int(bands.loc["32-34", "days"] + bands.loc[">= 34", "days"]),
        "heat_decision": summ["heat_decision"],
        "exactly_30_pct": exactly_30_share(inc),
        "efo_pct_bus": float((bus["code"] == "EFO").mean() * 100),
        "backtest_cov80_bus": float(summ["route_backtest_mean_cov80"]["bus"]),
        "backtest_cov95_bus": float(summ["route_backtest_mean_cov95"]["bus"]),
        "backtest_cov80_streetcar": float(summ["route_backtest_mean_cov80"]["streetcar"]),
        "backtest_cov95_streetcar": float(summ["route_backtest_mean_cov95"]["streetcar"]),
    }


def monthly_network(daily: pd.DataFrame) -> pd.DataFrame:
    """Monthly totals over the selected modes (for KPI mini charts): per-day rates and severe share."""
    g = daily.groupby("year_month")
    out = g.agg(days=("date", "nunique"), incidents=("incidents", "sum"), minutes=("delay_minutes", "sum"),
                severe=("severe_incidents", "sum")).reset_index()
    out["incidents_per_day"] = out["incidents"] / out["days"]
    out["minutes_per_day"] = out["minutes"] / out["days"]
    out["severe_share_pct"] = out["severe"] / out["incidents"].replace(0, np.nan) * 100
    return out


def severity_mix(inc: pd.DataFrame, f: Filters) -> pd.Series:
    """Share of incidents in each Phase 2 severity band (config.SEVERITY_LABELS), for the selected scope."""
    s = apply_filters(inc, f)["severity"].astype(str).value_counts(normalize=True)
    return s.reindex(config.SEVERITY_LABELS, fill_value=0.0)
