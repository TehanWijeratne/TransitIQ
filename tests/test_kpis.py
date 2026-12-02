"""Unit tests for KPI calculations on a tiny hand-made dataset with known answers."""

import pandas as pd
import pytest

from src.analytics.kpis import bootstrap_mean_ci, daily_rate_by, kpi_table


@pytest.fixture
def toy():
    return pd.DataFrame({
        "date": pd.to_datetime(["2025-01-01", "2025-01-01", "2025-01-02", "2025-01-02"]),
        "mode": ["bus", "bus", "bus", "subway"],
        "min_delay": [0, 10, 40, 300],
        "is_diversion": [False, False, False, True],
    })


def test_kpi_table_overall(toy):
    k = kpi_table(toy).iloc[0]
    assert k["incidents"] == 4
    assert k["incidents_per_day"] == 2            # 4 incidents / 2 days
    assert k["delay_minutes"] == 350
    assert k["median_delay"] == 40                # median of the non-zero delays 10, 40, 300
    assert k["severe_rate_pct"] == 50             # 40 and 300 are >= 30
    assert k["zero_delay_pct"] == 25
    assert k["max_delay"] == 300


def test_kpi_table_excludes_diversions(toy):
    k = kpi_table(toy, exclude_diversions=True).iloc[0]
    assert k["incidents"] == 3 and k["delay_minutes"] == 50


def test_kpi_table_by_group(toy):
    k = kpi_table(toy, by="mode")
    assert k.loc["bus", "incidents"] == 3 and k.loc["subway", "incidents"] == 1


def test_bootstrap_ci_contains_mean():
    mean, lo, hi = bootstrap_mean_ci(pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]))
    assert mean == 5.5 and lo < mean < hi


def test_daily_rate_by():
    d = pd.DataFrame({"day_type": ["Weekday"] * 3 + ["Weekend"] * 2, "incidents": [10, 12, 14, 5, 7]})
    r = daily_rate_by(d, "day_type").set_index("day_type")
    assert r.loc["Weekday", "mean"] == 12 and r.loc["Weekend", "days"] == 2
