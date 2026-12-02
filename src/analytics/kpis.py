"""Reusable KPI calculations for TransitIQ.

The EDA notebook, the statistics notebook and the Streamlit app all compute the
same KPIs, so they live here once. That guarantees a number on the dashboard
matches the number in the report.

KPI definitions
--------------------------------------
- incidents                : number of logged incidents
- incidents_per_day        : incidents / number of calendar days in the period
- delay_minutes            : total Min Delay (optionally excluding diversions)
- mean_delay               : average Min Delay over *all* incidents (zeros included)
- median/p90/p95_delay     : percentiles over incidents *with* delay (Min Delay > 0).
                             Excluding zeros matters for the subway, where 66 % of
                             incidents have 0 min delay and the plain median would be 0.
- max_delay                : largest single delay
- severe_rate_pct          : % of all incidents with delay >= SEVERE_DELAY_MIN (30)
- zero_delay_pct           : % of incidents with 0 min delay
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from src import config


def kpi_table(inc: pd.DataFrame, by: str | list[str] | None = None,
              exclude_diversions: bool = False, n_days: int | None = None) -> pd.DataFrame:
    """Incident-level KPIs, overall or per group (e.g. by='mode' or by=['mode', 'line'])."""
    df = inc[~inc["is_diversion"]] if exclude_diversions else inc
    n_days = n_days or inc["date"].nunique()

    def summarise(g: pd.DataFrame) -> pd.Series:
        delayed = g.loc[g["min_delay"] > 0, "min_delay"]
        q = delayed.quantile([0.5, 0.9, 0.95]) if len(delayed) else pd.Series([np.nan] * 3, index=[0.5, 0.9, 0.95])
        return pd.Series({
            "incidents": len(g),
            "incidents_per_day": len(g) / n_days,
            "delay_minutes": g["min_delay"].sum(),
            "mean_delay": g["min_delay"].mean(),
            "median_delay": q[0.5], "p90_delay": q[0.9], "p95_delay": q[0.95],
            "max_delay": g["min_delay"].max(),
            "severe_rate_pct": (g["min_delay"] >= config.SEVERE_DELAY_MIN).mean() * 100,
            "zero_delay_pct": (g["min_delay"] == 0).mean() * 100,
        })

    if by is None:
        return summarise(df).to_frame("network").T
    out = df.groupby(by, observed=True).apply(summarise, include_groups=False)
    out["incidents"] = out["incidents"].astype(int)
    return out


def bootstrap_mean_ci(values: pd.Series, confidence: float = 0.95, n_resamples: int = 2000,
                      seed: int = 42) -> tuple[float, float, float]:
    """Mean with a bootstrap percentile confidence interval.

    Why bootstrap? Daily incident counts are skewed and some groups are small
    (e.g. 8 heavy-snow days). The bootstrap resamples the observed days many
    times and reads the CI from the spread of the resampled means. It doesn't
    assume a normal distribution.
    """
    x = np.asarray(values.dropna(), dtype=float)
    if len(x) < 2:
        return (float(x.mean()) if len(x) else np.nan, np.nan, np.nan)
    res = stats.bootstrap((x,), np.mean, confidence_level=confidence, n_resamples=n_resamples,
                          method="percentile", random_state=seed)
    return float(x.mean()), float(res.confidence_interval.low), float(res.confidence_interval.high)


def daily_rate_by(daily: pd.DataFrame, by: str | list[str], value: str = "incidents") -> pd.DataFrame:
    """Average daily `value` per group, with n days and a 95 % bootstrap CI.

    Uses the daily table (one row per date x mode), so groups with different
    numbers of days (e.g. 478 weekdays vs 191 weekend days) are compared fairly.
    """
    rows = []
    for key, g in daily.groupby(by, observed=True):
        mean, lo, hi = bootstrap_mean_ci(g[value])
        rows.append({**dict(zip([by] if isinstance(by, str) else by, key if isinstance(key, tuple) else (key,))),
                     "days": len(g), "mean": mean, "ci_low": lo, "ci_high": hi})
    return pd.DataFrame(rows)
