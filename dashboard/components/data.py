"""Cached access to data and results. The only place the dashboard loads anything."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components import sources
from dashboard.components.sources import Filters


@st.cache_data(show_spinner=False)
def incidents() -> pd.DataFrame:
    return sources.load_incidents()


@st.cache_data(show_spinner=False)
def metric(name: str) -> pd.DataFrame:
    return sources.metric(name)


@st.cache_data(show_spinner=False)
def metric_json(name: str) -> dict:
    return sources.metric_json(name)


@st.cache_data(show_spinner=False)
def headline_values() -> dict:
    return sources.headline_values()


@st.cache_data(show_spinner=False)
def headline_kpis(f: Filters, include_diversions: bool) -> dict:
    return sources.headline_kpis(incidents(), f, include_diversions)


@st.cache_data(show_spinner=False)
def mode_table(f: Filters) -> pd.DataFrame:
    if sources.BACKEND == "sql" and f.full_scope:      # the SQL views cover the full period
        return sources.mode_table_sql(f.include_diversions)
    return sources.mode_table(incidents(), f)


@st.cache_data(show_spinner="Building the daily table...")
def daily(f: Filters, causes: tuple[str, ...] | None = None) -> pd.DataFrame:
    return sources.daily_table(incidents(), f, causes)


@st.cache_data(show_spinner="Averaging days...")
def daily_rate(f: Filters, by: tuple[str, ...], causes: tuple[str, ...] | None = None, value: str = "incidents") -> pd.DataFrame:
    from src.analytics.kpis import daily_rate_by
    return daily_rate_by(daily(f, causes), list(by), value)


@st.cache_data(show_spinner="Averaging days...")
def network_daily_rate(f: Filters, by: str) -> pd.DataFrame:
    """Average NETWORK incidents per day (modes summed first) by a calendar column."""
    from src.analytics.kpis import daily_rate_by
    d = daily(f).groupby(["date", by], as_index=False)["incidents"].sum()
    return daily_rate_by(d, by)


@st.cache_data(show_spinner=False)
def route_profiles() -> pd.DataFrame:
    return sources.route_profiles_fixed()


@st.cache_data(show_spinner="Profiling stations...")
def station_profiles() -> pd.DataFrame:
    return sources.station_profiles(incidents())


@st.cache_data(show_spinner=False)
def weather_daily() -> pd.DataFrame:
    return sources.load_weather()


# ------------------------------------------------------------------ Phase 8 scenarios (fixed inputs, cached)
@st.cache_resource(show_spinner="Loading the snow model...")
def snow_inputs():
    from src.scenarios import weather
    return weather.snow_data("bus"), weather.load_snow_uncertainty()


@st.cache_data(show_spinner="Running the snow scenario...")
def snow_scenario(day_type: str, months: tuple[int, ...]):
    from src.scenarios import weather
    data, unc = snow_inputs()
    return weather.snow_scenario("bus", months=months, day_type=day_type, data=data, uncertainty=unc)


@st.cache_resource(show_spinner="Loading heat evidence...")
def heat_inputs():
    from src.scenarios import weather
    daily_hvac = weather.hvac_daily(incidents(), weather_daily())
    return daily_hvac, weather.heat_model_selection(daily_hvac)


@st.cache_data(show_spinner=False)
def route_scenario(mode: str, line: str, horizon_days: int):
    from src.scenarios import routes
    dates = pd.date_range(sources.STUDY_START, sources.STUDY_END)
    return routes.route_period_scenario(incidents(), dates, mode, line, horizon_days=horizon_days)


@st.cache_data(show_spinner=False)
def diversion_scenario(mode: str | None, line: str | None):
    from src.scenarios import diversions
    return diversions.diversion_scenario(incidents(), mode, line)
