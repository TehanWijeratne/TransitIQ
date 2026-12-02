"""Forecast evaluation metrics and comparison tools."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import mean_poisson_deviance


def metrics(y: np.ndarray, pred: np.ndarray, scale: float) -> dict[str, float]:
    """Forecast accuracy metrics.

    MAE   : average absolute error, in incidents/day. Easy to explain.
    RMSE  : penalises big misses more (squares errors). Sensitive to storm days.
    MAPE  : average % error. Scale-free, but unstable if counts are small.
    MASE  : MAE divided by the in-sample MAE of the seasonal-naive (last-week)
            forecast. < 1 means better than that naive method.
    Bias  : mean(pred − actual). Positive = over-forecasting.
    Poisson deviance : a count-specific error measure (the loss a Poisson model minimises).
    """
    y, pred = np.asarray(y, float), np.clip(np.asarray(pred, float), 1e-6, None)
    err = pred - y
    return {"MAE": np.mean(np.abs(err)), "RMSE": np.sqrt(np.mean(err ** 2)),
            "MAPE_%": np.mean(np.abs(err) / y) * 100, "MASE": np.mean(np.abs(err)) / scale,
            "bias": np.mean(err), "poisson_deviance": mean_poisson_deviance(y, pred)}


def mase_scale(train: pd.DataFrame, target: str = "incidents") -> float:
    """Denominator for MASE: in-sample MAE of the 'same day last week' forecast."""
    return float(np.mean(np.abs(train[target] - train["lag_7"])))


def moving_block_indices(n_source: int, n_out: int, block: int, rng: np.random.Generator) -> np.ndarray:
    """Indices for one moving-block bootstrap sample: n_out positions built from random
    runs of `block` consecutive positions in a series of length n_source.

    Keeping consecutive days together preserves day-to-day dependence (bad weeks).
    Shared by the Phase 6 evaluation and the Phase 8 route scenarios.
    """
    starts = np.arange(n_source - block + 1)
    return np.concatenate([np.arange(s, s + block) for s in rng.choice(starts, int(np.ceil(n_out / block)))])[:n_out]


def block_bootstrap_mae_diff(y, pred_a, pred_b, block: int = 7, n_boot: int = 2000, seed: int = 42):
    """95 % CI for MAE(a) − MAE(b) using a moving-block bootstrap.

    Daily errors are autocorrelated (one bad week affects many days), so we
    resample whole 7-day blocks rather than single days. Negative difference =
    model a is better. If the CI excludes 0, the improvement is unlikely to be luck.
    """
    rng = np.random.default_rng(seed)
    d = np.abs(np.asarray(pred_a) - np.asarray(y)) - np.abs(np.asarray(pred_b) - np.asarray(y))
    n = len(d)
    reps = [d[moving_block_indices(n, n, block, rng)].mean() for _ in range(n_boot)]
    return float(d.mean()), float(np.percentile(reps, 2.5)), float(np.percentile(reps, 97.5))


def coverage(y, lo, hi) -> float:
    """Share of actual values inside the prediction interval (should match the nominal level)."""
    y = np.asarray(y)
    return float(np.mean((y >= np.asarray(lo)) & (y <= np.asarray(hi))))
