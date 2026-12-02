"""Unit tests for statistical helpers, using inputs with known answers."""

import numpy as np
import pandas as pd
import pytest

from src.analytics.stats_tests import (cliffs_delta, delta_magnitude, kruskal_with_effect,
                                       pairwise_mannwhitney, rate_with_ci)


def test_cliffs_delta_extremes():
    assert cliffs_delta(np.array([5, 6, 7]), np.array([1, 2, 3])) == pytest.approx(1.0)    # every x > every y
    assert cliffs_delta(np.array([1, 2, 3]), np.array([5, 6, 7])) == pytest.approx(-1.0)
    assert cliffs_delta(np.array([1, 2, 3]), np.array([1, 2, 3])) == pytest.approx(0.0)


def test_delta_magnitude_labels():
    assert delta_magnitude(0.1) == "negligible" and delta_magnitude(-0.5) == "large"


def test_kruskal_detects_shift_and_reports_effect():
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"g": ["a"] * 200 + ["b"] * 200,
                       "v": np.r_[rng.normal(0, 1, 200), rng.normal(2, 1, 200)]})
    r = kruskal_with_effect(df, "v", "g")
    assert r["p_value"] < 1e-10 and r["epsilon_sq"] > 0.3


def test_pairwise_holm_adjusts_upwards():
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"g": np.repeat(list("abc"), 50), "v": rng.normal(0, 1, 150)})
    out = pairwise_mannwhitney(df, "v", "g")
    assert len(out) == 3 and (out["p_adj"] >= out["p_raw"]).all()


def test_rate_with_ci():
    rate, lo, hi = rate_with_ci(10, 100)
    assert rate == 10 and lo < 10 < hi
