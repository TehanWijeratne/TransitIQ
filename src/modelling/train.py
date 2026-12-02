"""Phase 6 forecasting pipeline: cross-validate, select, test out-of-time, save artefacts.

    python -m src.modelling.train

Design
------
1. Model SELECTION uses only 2025: rolling-origin cross-validation. Each month from
   June to December 2025 is forecast by models trained on all earlier 2025 data.
2. Selection rule (declared before looking at 2026): the simplest model whose CV MAE
   is within 5 % of the best. Simplicity order: baselines < count GLM < random forest < GBM.
   Within the GLMs we use negative binomial (overdispersion, Phase 4), so intervals are honest.
3. TEST: refit every candidate on all of 2025, forecast each day of 2026 one day ahead
   (lags use actual history up to the previous day). The test year is used once,
   for reporting, never for choosing.
"""

from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance

from src import config
from src.modelling.evaluate import block_bootstrap_mae_diff, coverage, mase_scale, metrics
from src.modelling.features import LAG_FEATURES, add_features, feature_sets, load_series, split
from src.modelling.models import Baseline, CountGLM, TreeModel

LEVELS = ["network", "bus", "streetcar", "subway"]
METRICS_DIR = config.PROJECT_ROOT / "reports" / "metrics"
MODELS_DIR = config.PROJECT_ROOT / "models"
RF_PARAMS = dict(min_samples_leaf=3, max_features=0.3)                                    # tuned on Oct-Dec 2025
GBM_PARAMS = dict(max_depth=3, learning_rate=0.03, max_iter=100, min_samples_leaf=10)    # tuned on Oct-Dec 2025
COMPLEXITY = {"baseline": 0, "glm": 1, "rf": 2, "gbm": 3}
TOLERANCE = 0.05


def candidates() -> list:
    w = feature_sets()["calendar+history+weather"]
    nw = feature_sets()["calendar+history"]
    models = [Baseline("previous_day"), Baseline("seasonal_naive_7"), Baseline("same_weekday_4w"), Baseline("train_weekday_mean"),
              CountGLM("poisson"), CountGLM("negbin", weather=False), CountGLM("negbin"),
              TreeModel("rf", nw, name="Random forest (no same-day weather)", **RF_PARAMS), TreeModel("rf", w, **RF_PARAMS),
              TreeModel("gbm", nw, name="Gradient boosting (no same-day weather)", **GBM_PARAMS), TreeModel("gbm", w, **GBM_PARAMS)]
    for m in models:
        m.complexity = COMPLEXITY["baseline" if isinstance(m, Baseline) else "glm" if isinstance(m, CountGLM) else m.kind]
    return models


def rolling_cv(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    """Expanding-window CV over Jun-Dec 2025. Returns CV MAE per model and the CV residuals."""
    f = df.dropna(subset=LAG_FEATURES)
    f = f[f["date"] < "2026-01-01"]
    resid = {m.name: [] for m in candidates()}
    for month in range(6, 13):
        start = pd.Timestamp(2025, month, 1)
        tr, va = f[f["date"] < start], f[(f["date"] >= start) & (f["date"] < start + pd.offsets.MonthBegin(1))]
        for m in candidates():
            resid[m.name] += list(va["incidents"].to_numpy() - m.fit(tr).predict(va))
    resid = {k: np.asarray(v) for k, v in resid.items()}
    cx = {m.name: m.complexity for m in candidates()}
    table = pd.DataFrame({"cv_MAE": {k: np.mean(np.abs(v)) for k, v in resid.items()},
                          "cv_RMSE": {k: np.sqrt(np.mean(v ** 2)) for k, v in resid.items()},
                          "complexity": cx})
    return table, resid


def select(cv: pd.DataFrame) -> str:
    """Simplest model within TOLERANCE of the best CV MAE. NB preferred over Poisson within the GLMs."""
    ok = cv[cv["cv_MAE"] <= cv["cv_MAE"].min() * (1 + TOLERANCE)].copy()
    ok["nb_pref"] = ~ok.index.str.startswith("Neg. binomial")          # within the same complexity, NB first
    ok["weather_pref"] = ok.index.str.contains("no same-day weather")   # then the version WITH weather (storm use case)
    return ok.sort_values(["complexity", "nb_pref", "weather_pref", "cv_MAE"]).index[0]


def run_level(level: str) -> dict:
    df = add_features(load_series(level))
    s = split(df)
    cv, cv_resid = rolling_cv(df)
    chosen = select(cv)
    best_baseline = cv[cv["complexity"] == 0]["cv_MAE"].idxmin()
    scale = mase_scale(s["train_full"])
    test = s["test"][["date", "incidents", "heavy_snow", "extreme_cold", "heat", "aftermath", "month", "weekday_num"]].copy()
    rows, fitted = [], {}
    for m in candidates():
        m.fit(s["train_full"])
        fitted[m.name] = m
        pred = m.predict(s["test"])
        test[m.name] = pred
        rows.append({"model": m.name, **metrics(s["test"]["incidents"], pred, scale)})
    res = pd.DataFrame(rows).set_index("model").join(cv)
    res["MAE_skill_vs_best_baseline_%"] = (1 - res["MAE"] / res.loc[best_baseline, "MAE"]) * 100

    # Is the improvement over the best baseline real? (block bootstrap on test days)
    y = s["test"]["incidents"].to_numpy()
    comps = {}
    for name in [chosen, "Neg. binomial GLM", "Neg. binomial GLM (no same-day weather)"]:
        if name != best_baseline:
            comps[f"{name} vs {best_baseline}"] = block_bootstrap_mae_diff(y, test[name], test[best_baseline])
    comps["NB with vs without same-day weather"] = block_bootstrap_mae_diff(y, test["Neg. binomial GLM"], test["Neg. binomial GLM (no same-day weather)"])

    # Uncertainty: NB parametric intervals; empirical (CV-residual) interval for the chosen model
    nb = fitted["Neg. binomial GLM"]
    intervals = {}
    for level_ in (0.8, 0.95):
        lo, hi = nb.interval(s["test"], level_)
        test[f"nb_lo_{int(level_*100)}"], test[f"nb_hi_{int(level_*100)}"] = lo, hi
        intervals[f"NB {int(level_*100)}% interval coverage"] = coverage(y, lo, hi)
    q = np.quantile(np.abs(cv_resid[chosen]), 0.8)
    test["chosen_lo_80"], test["chosen_hi_80"] = np.clip(test[chosen] - q, 0, None), test[chosen] + q
    intervals["chosen model 80% empirical interval coverage"] = coverage(y, test["chosen_lo_80"], test["chosen_hi_80"])
    intervals["chosen model 80% empirical half-width"] = float(q)

    # Permutation importance (on the test set) for the weather-aware gradient boosting model
    gbm = fitted["Gradient boosting (Poisson loss)"]
    pi = permutation_importance(gbm.model_, s["test"][gbm.features], y, scoring="neg_mean_absolute_error", n_repeats=20, random_state=42)
    importance = pd.Series(pi.importances_mean, index=gbm.features).sort_values(ascending=False)

    MODELS_DIR.mkdir(exist_ok=True)
    joblib.dump({"model": fitted[chosen], "level": level, "features_built_by": "src.modelling.features.add_features"},
                MODELS_DIR / f"06_{level}_selected.joblib")
    joblib.dump(nb, MODELS_DIR / f"06_{level}_negbin.joblib")
    test.insert(0, "level", level)
    return {"level": level, "chosen": chosen, "best_baseline": best_baseline, "results": res, "test": test,
            "comparisons": comps, "intervals": intervals, "nb_irr": nb.irr(), "gbm_importance": importance,
            "nb_dropped": nb.dropped_}


def run_all() -> dict[str, dict]:
    out = {lvl: run_level(lvl) for lvl in LEVELS}
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    pd.concat([o["results"].assign(level=l) for l, o in out.items()]).to_csv(METRICS_DIR / "06_model_metrics.csv")
    pd.concat([o["test"] for o in out.values()]).to_parquet(METRICS_DIR / "06_test_predictions.parquet", index=False)
    summary = {l: {"selected_model": o["chosen"], "best_baseline": o["best_baseline"],
                   "comparisons_MAE_diff_[est, ci_low, ci_high]": o["comparisons"], "intervals": o["intervals"]}
               for l, o in out.items()}
    (METRICS_DIR / "06_selection_summary.json").write_text(json.dumps(summary, indent=2, default=float))
    return out


if __name__ == "__main__":
    res = run_all()
    for lvl, o in res.items():
        r = o["results"]
        print(f"\n=== {lvl}: selected = {o['chosen']} | best baseline = {o['best_baseline']}")
        print(r[["cv_MAE", "MAE", "RMSE", "MASE", "bias", "MAE_skill_vs_best_baseline_%"]].round(2).to_string())
        for k, v in o["comparisons"].items():
            print(f"  MAE diff {k}: {v[0]:+.2f} [{v[1]:+.2f}, {v[2]:+.2f}]")
        print("  ", {k: round(v, 3) for k, v in o["intervals"].items()})
