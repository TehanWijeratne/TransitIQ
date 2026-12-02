"""Scenario 4: diversion-related delay-minute burden. DESCRIPTIVE ONLY.

A diversion's 'minutes' measure how long a route was diverted, not the delay a passenger felt,
and the data can't separate planned from emergency diversions. So nothing here is forecast.
The only calculation offered is a REPORTING choice: what headline numbers look like when
diversions are reported separately. That is accounting, not a reduction in disruption.

Reuses Phase 2/3 KPIs (kpi_table) and the Phase 7 diversion profile.
"""

from __future__ import annotations

import pandas as pd

from src.analytics.kpis import kpi_table
from src.analytics.vulnerability import NOT_ROUTES, diversion_profile
from src.scenarios.common import DESCRIPTIVE, OBSERVED, ScenarioResult

ASSUMPTIONS = ["Diversions = TTC codes MFDV / MTDV (Phase 2 flag is_diversion).",
               "Reporting diversions separately changes how numbers are presented, not how much disruption occurred."]
LIMITATIONS = ["Diversion 'minutes' measure how long a route was diverted, not passenger delay.",
               "Planned (construction, events) and emergency diversions can't be told apart.",
               "No forecast: the data contains nothing that explains when diversions happen."]


def reporting_comparison(inc: pd.DataFrame) -> pd.DataFrame:
    """Headline KPIs per mode with diversions included vs reported separately."""
    n_days = inc["date"].nunique()
    a = kpi_table(inc, by="mode", n_days=n_days)
    b = kpi_table(inc, by="mode", exclude_diversions=True, n_days=n_days)
    cols = ["incidents", "delay_minutes", "mean_delay", "p90_delay", "severe_rate_pct"]
    out = a[cols].add_suffix("_incl_div").join(b[cols].add_suffix("_excl_div"))
    out["diversion_share_of_minutes_pct"] = (1 - out["delay_minutes_excl_div"] / out["delay_minutes_incl_div"]) * 100
    return out.reset_index().assign(evidence_type=OBSERVED)


def network_diversion_summary(inc: pd.DataFrame) -> pd.DataFrame:
    d = inc[inc["is_diversion"]]
    g = d.groupby("mode")["min_delay"]
    out = pd.DataFrame({"diversion_records": g.size(), "diversion_minutes": g.sum(), "median_minutes": g.median(),
                        "p90_minutes": g.quantile(.9), "routes_with_diversions": d.groupby("mode")["line"].nunique()})
    out["share_of_records_pct"] = out["diversion_records"] / inc.groupby("mode").size().reindex(out.index) * 100
    out["share_of_minutes_pct"] = out["diversion_minutes"] / inc.groupby("mode")["min_delay"].sum().reindex(out.index) * 100
    return out.reset_index().assign(evidence_type=OBSERVED)


def route_monthly_split(inc: pd.DataFrame, mode: str, line: str) -> pd.DataFrame:
    """Monthly delay-minutes on one route, split into incident and diversion minutes."""
    r = inc[(inc["mode"] == mode) & (inc["line"] == line)]
    if r.empty:
        raise ValueError(f"no records for {mode} {line}")
    t = r.groupby(["year_month", "is_diversion"])["min_delay"].sum().unstack(fill_value=0)
    t = t.reindex(columns=[False, True], fill_value=0)
    t.columns = ["incident_minutes", "diversion_minutes"]
    t["diversion_share_pct"] = t["diversion_minutes"] / (t.sum(axis=1)).where(lambda x: x > 0) * 100
    return t.reset_index().assign(evidence_type=OBSERVED)


def diversion_scenario(inc: pd.DataFrame, mode: str | None = None, line: str | None = None, top_n: int = 15) -> ScenarioResult:
    """Network view, top routes by diversion minutes and (optionally) one route's monthly split."""
    n_days = inc["date"].nunique()
    prof = diversion_profile(inc[~inc["line"].isin(NOT_ROUTES)], n_days)
    prof = prof[prof["diversions"] > 0].sort_values("diversion_minutes", ascending=False)
    prof["share_of_mode_diversion_minutes_pct"] = prof["diversion_minutes"] / prof.groupby("mode")["diversion_minutes"].transform("sum") * 100
    tables = {"network": network_diversion_summary(inc), "reporting": reporting_comparison(inc),
              "top_routes": prof.groupby("mode").head(top_n).assign(evidence_type=OBSERVED)}
    if mode and line:
        tables["route_monthly"] = route_monthly_split(inc, mode, line)
    return ScenarioResult(scenario="Diversion delay-minute burden" + (f" - {mode} {line}" if line else ""),
                          evidence_grade=DESCRIPTIVE, tables=tables, assumptions=ASSUMPTIONS, limitations=LIMITATIONS)
