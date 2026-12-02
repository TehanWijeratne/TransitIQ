"""Tests for the forecasting pipeline: above all, NO target leakage."""

import numpy as np
import pandas as pd
import pytest

from src.modelling.evaluate import block_bootstrap_mae_diff, coverage, metrics
from src.modelling.features import LAG_FEATURES, add_features, feature_sets, load_series, split
from src.modelling.models import Baseline, CountGLM, TreeModel


@pytest.fixture(scope="module")
def series():
    return load_series("network")


def test_features_do_not_use_same_day_target(series):
    """Change y on one day: no lag/rolling feature on that day may change (it would mean leakage)."""
    base = add_features(series)
    t = 200
    bumped = series.copy()
    bumped.loc[t, "incidents"] += 10_000
    after = add_features(bumped)
    pd.testing.assert_frame_equal(base.loc[t, LAG_FEATURES].to_frame(), after.loc[t, LAG_FEATURES].to_frame())
    # ...but the NEXT day's lag_1 must change (the feature really uses the past)
    assert after.loc[t + 1, "lag_1"] == base.loc[t + 1, "lag_1"] + 10_000


def test_past_snow_features_use_only_previous_days(series):
    f = add_features(series)
    expect = series["snow_cm"].shift(1).fillna(0) + series["snow_cm"].shift(2).fillna(0)
    assert np.allclose(f["snow_prev2"], expect)


def test_split_is_chronological_and_disjoint(series):
    s = split(add_features(series))
    assert s["train"]["date"].max() < s["valid"]["date"].min()
    assert s["valid"]["date"].max() < s["test"]["date"].min()
    assert s["test"]["date"].min() == pd.Timestamp("2026-01-01")
    assert not s["train_full"][LAG_FEATURES].isna().any().any()


def test_baselines_and_models_produce_positive_forecasts(series):
    s = split(add_features(series))
    feats = feature_sets()["calendar+history+weather"]
    for m in [Baseline("previous_day"), Baseline("train_weekday_mean"), CountGLM("negbin"),
              TreeModel("gbm", feats, max_iter=50)]:
        pred = m.fit(s["train"]).predict(s["valid"])
        assert len(pred) == len(s["valid"]) and np.all(pred > 0), m.name


def test_nb_interval_contains_mean(series):
    s = split(add_features(series))
    m = CountGLM("negbin").fit(s["train"])
    lo, hi = m.interval(s["valid"], 0.9)
    mu = m.predict(s["valid"])
    assert np.all(lo <= mu) and np.all(mu <= hi)


def test_metrics_known_values():
    r = metrics(np.array([10, 20]), np.array([12, 18]), scale=2.0)
    assert r["MAE"] == 2 and r["RMSE"] == 2 and r["MASE"] == 1 and r["bias"] == 0


def test_bootstrap_and_coverage():
    y = np.arange(100.0)
    diff, lo, hi = block_bootstrap_mae_diff(y, y, y + 5)
    assert diff == -5 and lo == hi == -5
    assert coverage([1, 2, 3, 4], [0, 0, 0, 5], [2, 2, 2, 6]) == 0.5
