"""Scenario 3: route-level disruption, built on the Phase 7 route profiles.

FREQUENCY over a chosen period is a Model estimate: real days are resampled in 7-day blocks
(the same moving-block bootstrap as Phase 6). That only makes sense because Phase 7 showed route
frequency is stable year to year (rank rho 0.94 bus, 0.99 streetcar). It assumes 2025-26 conditions continue.

SEVERITY is Observed only: the Phase 7 profile (share > 30 min, P90, extreme rate) with its CIs.
Extreme (>= 60 min) delay isn't projected per route, because it didn't persist on the same routes (rho 0.34).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src import config
from src.analytics.vulnerability import NOT_ROUTES, classify, route_profiles
from src.modelling.evaluate import moving_block_indices
from src.scenarios.common import MODEL, MODERATE, OBSERVED, SEED, ScenarioResult, check_range

BLOCK_DAYS = 7
PROFILE_COLS = ["mode", "line", "reliability", "incidents", "incidents_per_day", "ipd_ci_low", "ipd_ci_high",
                "over30_rate_pct", "over30_ci_low", "over30_ci_high", "p90_delay", "p90_ci_low", "p90_ci_high",
                "extreme_rate_pct", "pct_exactly_30", "frequency_level", "severity_level", "profile", "flag_30_recording"]


def route_day_matrix(inc: pd.DataFrame, dates: pd.DatetimeIndex, mode: str, line: str) -> pd.DataFrame:
    """Daily counts for one route over `dates`: all incidents and long (> 30 min) incidents, zero days included.
    Same population as the Phase 7 profiles: diversions excluded."""
    r = inc[(inc["mode"] == mode) & (inc["line"] == line) & ~inc["is_diversion"]]
    out = pd.DataFrame(index=pd.DatetimeIndex(dates, name="date"))
    out["incidents"] = r.groupby("date").size().reindex(out.index, fill_value=0)
    out["long_incidents"] = r[r["min_delay"] > config.SEVERE_DELAY_MIN].groupby("date").size().reindex(out.index, fill_value=0)
    return out


def period_totals(days: pd.DataFrame, horizon_days: int, n_boot: int = 2000, seed: int = SEED) -> pd.DataFrame:
    """Moving-block bootstrap totals over `horizon_days`. The same blocks are used for both counts."""
    rng = np.random.default_rng(seed)
    v = days[["incidents", "long_incidents"]].to_numpy()
    sims = np.array([v[moving_block_indices(len(v), horizon_days, BLOCK_DAYS, rng)].sum(axis=0) for _ in range(n_boot)])
    return pd.DataFrame(sims, columns=["incidents", "long_incidents"])


def route_period_scenario(inc: pd.DataFrame, dates: pd.DatetimeIndex, mode: str, line: str, horizon_days: int = 30,
                          n_boot: int = 2000, seed: int = SEED, profiles: pd.DataFrame | None = None) -> ScenarioResult:
    """What a typical `horizon_days` looks like on one route, if 2025-26 conditions continue."""
    check_range("horizon_days", horizon_days, 7, 365)
    if line in NOT_ROUTES:
        raise ValueError(f"'{line}' is not a route")
    prof = classify(profiles if profiles is not None else route_profiles(inc, dates))
    p = prof[(prof["mode"] == mode) & (prof["line"] == line)]
    if p.empty:
        raise ValueError(f"no incidents for {mode} {line}")
    p = p.iloc[0]
    if p["reliability"] == "insufficient":
        raise ValueError(f"{mode} {line} has only {p['incidents']} incidents (< {config.ROUTE_MIN_PROVISIONAL}); too few for a scenario")

    sims = period_totals(route_day_matrix(inc, dates, mode, line), horizon_days, n_boot, seed)
    freq = pd.DataFrame([{"evidence_type": MODEL, "quantity": f"{q} over {horizon_days} days",
                          "median": sims[c].median(), "low_80": sims[c].quantile(.1), "high_80": sims[c].quantile(.9),
                          "low_95": sims[c].quantile(.025), "high_95": sims[c].quantile(.975)}
                         for c, q in (("incidents", "Incidents"), ("long_incidents", "Long (> 30 min) incidents"))])
    sev = pd.DataFrame([{"evidence_type": OBSERVED, **{c: p[c] for c in PROFILE_COLS if c in p.index}}])

    limitations = ["Incident counts, not risk per trip: busy routes run more service.",
                   "Extreme (>= 60 min) delay isn't projected: it didn't persist on the same routes between years (Phase 7)."]
    if p["reliability"] == "provisional":
        limitations.insert(0, f"PROVISIONAL route ({p['incidents']} incidents, < {config.ROUTE_MIN_RELIABLE}): wide uncertainty.")
    if bool(p.get("flag_30_recording", False)):
        limitations.append("Flagged: at least half of this route's >= 30 min incidents are logged as exactly 30.")
    return ScenarioResult(
        scenario=f"{mode} {line}: a typical {horizon_days} days",
        evidence_grade=MODERATE,
        tables={"frequency": freq, "severity_profile": sev},
        assumptions=[f"Resamples real 2025-26 days in {BLOCK_DAYS}-day blocks (keeps bad weeks together).",
                     "Assumes 2025-26 conditions continue (service, fleet, recording practice).",
                     "Diversions excluded, as in the Phase 7 profiles (see the diversion scenario)."],
        limitations=limitations, seed=seed)


def compare_routes(profiles: pd.DataFrame, routes: list[tuple[str, str]]) -> pd.DataFrame:
    """Observed Phase 7 profiles side by side (no projection)."""
    c = classify(profiles).set_index(["mode", "line"])
    out = c.loc[routes, [x for x in PROFILE_COLS if x not in ("mode", "line")]].reset_index()
    return out.assign(evidence_type=OBSERVED)


def route_backtest(inc: pd.DataFrame, mode: str = "bus", horizon_days: int = 30, n_boot: int = 1000,
                   seed: int = SEED, min_incidents: int = config.ROUTE_MIN_RELIABLE) -> pd.DataFrame:
    """Honest check of the resampling: build intervals from 2025 days only and see how often the
    actual 2026 totals (consecutive 30-day windows, Jan-Oct) fall inside them, route by route."""
    d25 = pd.date_range("2025-01-01", "2025-12-31")
    d26 = pd.date_range("2026-01-01", config.STUDY_END)
    sub = inc[(inc["mode"] == mode) & ~inc["is_diversion"] & ~inc["line"].isin(NOT_ROUTES) & inc["line"].notna()]
    counts = sub.groupby("line").size()
    rows = []
    for line in counts[counts >= min_incidents].index:
        sims = period_totals(route_day_matrix(inc, d25, mode, line), horizon_days, n_boot, seed)
        lo80, hi80, lo95, hi95 = (sims["incidents"].quantile(q) for q in (.1, .9, .025, .975))
        actual = route_day_matrix(inc, d26, mode, line)["incidents"].to_numpy()
        windows = actual[: len(actual) // horizon_days * horizon_days].reshape(-1, horizon_days).sum(axis=1)
        rows.append({"mode": mode, "line": line, "windows": len(windows), "median_2025_based": sims["incidents"].median(),
                     "actual_2026_mean": windows.mean(),
                     "cov80": np.mean((windows >= lo80) & (windows <= hi80)), "cov95": np.mean((windows >= lo95) & (windows <= hi95)),
                     "below_80": np.mean(windows < lo80), "above_80": np.mean(windows > hi80)})
    return pd.DataFrame(rows).assign(evidence_type=MODEL)
