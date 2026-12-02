"""Weather scenarios: heavy snow -> bus incidents (scenario 1), heat -> bus HVAC incidents (scenario 2).

Scenario 1 REUSES the Phase 6 negative binomial model (src.modelling.models.CountGLM) and its
leakage-safe features (src.modelling.features). Nothing is re-specified here. The only difference
from Phase 6 is the fitting window: Phase 6 trained on 2025 so 2026 could be an honest test;
the scenario refits the SAME specification on all 22 months so that all 8 heavy-snow days inform it.

Scenario 2 needs a model Phase 6 didn't have (bus HVAC incidents as their own target, which
Phase 6 recommended). It is deliberately small and is only used if it passes the pre-declared
cross-year rules in `heat_model_selection`. Otherwise the scenario shows observed data only.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from src import config
from src.modelling.features import HEAVY_SNOW_CM, LAG_FEATURES, add_features, load_series
from src.modelling.models import CountGLM
from src.scenarios.common import (DESCRIPTIVE, HYPOTHETICAL, MODEL, OBSERVED, ROUGH, SEED, STRONG, ScenarioResult,
                                  check_range)

# Published comparison point (Phase 4, reports/findings/04_statistical_findings.md, section 3):
# bus heavy-snow IRR from the month + weekday NB model with HAC errors over all 669 days.
PHASE4_BUS_SNOW_IRR = (1.82, 1.48, 2.24)

OTHER_WEATHER = ["extreme_cold", "heavy_rain", "heat"]


# =============================================================== scenario 1: heavy snow
def snow_data(level: str = "bus") -> pd.DataFrame:
    """Phase 6 feature table for one series, all days with full lag history (2025-01-29 .. 2026-10-31)."""
    return add_features(load_series(level)).dropna(subset=LAG_FEATURES).reset_index(drop=True)


def fit_snow_model(data: pd.DataFrame) -> CountGLM:
    """The Phase 6 NB specification (calendar + history + weather), fitted on the rows given."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return CountGLM("negbin").fit(data)


def comparable_days(data: pd.DataFrame, months=(12, 1, 2, 3), day_type: str = "weekday") -> pd.DataFrame:
    """Real days that look like a winter storm day except for the snow: chosen months and day type,
    not a holiday, no heavy snow, not in a storm aftermath, and no other weather flag."""
    wk = data["weekday_num"] < 5
    d = data[data["month"].isin(months) & (wk if day_type == "weekday" else ~wk) & (data["is_holiday"] == 0)
             & (data["heavy_snow"] == 0) & (data["aftermath"] == 0) & (data[OTHER_WEATHER].sum(axis=1) == 0)]
    if d.empty:
        raise ValueError("no comparable days for these months / day type")
    return d


def _design(model: CountGLM, df: pd.DataFrame, **overrides) -> np.ndarray:
    d = df.assign(**overrides)
    names = model.res_.params.drop("alpha").index
    return model._X(d)[names].to_numpy()


def snow_irr_uncertainty(data: pd.DataFrame, n_boot: int = 500, seed: int = SEED) -> dict:
    """How much the heavy-snow effect depends on WHICH few storms we happened to observe.

    - leave-one-storm-out: refit 8 times, each time without one storm day.
    - storm bootstrap: resample the storm days with replacement (non-storm days kept),
      refit, and read the heavy-snow IRR. Its spread reflects having only 8 storms.
    """
    storms = data.index[data["heavy_snow"] == 1]
    others = data.drop(index=storms)
    loo = {}
    for i in storms:
        m = fit_snow_model(data.drop(index=i))
        loo[data.loc[i, "date"]] = float(np.exp(m.res_.params["heavy_snow"]))
    rng = np.random.default_rng(seed)
    boot, failed = [], 0
    for _ in range(n_boot):
        sample = pd.concat([others, data.loc[rng.choice(storms, len(storms), replace=True)]], ignore_index=True)
        try:
            m = fit_snow_model(sample)
            b = m.res_.params["heavy_snow"]
            if np.isfinite(b) and m.res_.mle_retvals.get("converged", True):
                boot.append(float(b))
            else:
                failed += 1
        except Exception:      # a rare non-converging resample; counted and reported, never hidden
            failed += 1
    return {"loo_irr": pd.Series(loo, name="IRR without this storm"), "boot_log_irr": np.asarray(boot),
            "boot_failed": failed, "n_storms": len(storms)}


def load_snow_uncertainty(metrics_dir=None) -> dict:
    """Read the storm-bootstrap and leave-one-storm-out results saved by `src.scenarios.build`,
    in the same shape `snow_irr_uncertainty` returns (so `snow_scenario` gives identical numbers)."""
    import json
    d = metrics_dir or (config.PROJECT_ROOT / "reports" / "metrics")
    boot = pd.read_csv(d / "08_snow_boot_log_irr.csv")["boot_log_irr"].to_numpy()
    loo = pd.read_csv(d / "08_snow_loo.csv", parse_dates=["storm_left_out"])
    summary = json.loads((d / "08_scenario_summary.json").read_text(encoding="utf-8"))
    return {"loo_irr": pd.Series(loo["IRR without this storm"].to_numpy(), index=loo["storm_left_out"], name="IRR without this storm"),
            "boot_log_irr": boot, "boot_failed": int(summary["snow_storm_bootstrap_failed"]), "n_storms": len(loo)}


def snow_scenario(level: str = "bus", months=(12, 1, 2, 3), day_type: str = "weekday", n_sim: int = 4000,
                  n_boot: int = 500, seed: int = SEED, data: pd.DataFrame | None = None,
                  uncertainty: dict | None = None) -> ScenarioResult:
    """Expected incidents on a heavy-snow day (>= 10 cm) versus otherwise comparable real days.

    Three sources of uncertainty are shown SEPARATELY, then combined:
      1. model (parameter) uncertainty  - coefficients drawn from their estimated covariance
      2. normal day-to-day variation     - negative binomial draws around the expected count
      3. few observed storms             - heavy-snow effect taken from the storm bootstrap
    """
    rng = np.random.default_rng(seed)
    data = snow_data(level) if data is None else data
    model = fit_snow_model(data)
    unc = uncertainty or snow_irr_uncertainty(data, n_boot=n_boot, seed=seed)
    comp = comparable_days(data, months, day_type)
    calm = dict(heavy_snow=0, aftermath=0, **{c: 0 for c in OTHER_WEATHER})
    X0 = _design(model, comp, **calm)
    names = list(model.res_.params.drop("alpha").index)
    j_snow, j_after = names.index("heavy_snow"), names.index("aftermath")
    p_hat = model.res_.params.to_numpy()
    beta_hat, alpha_hat = p_hat[:-1], p_hat[-1]

    # --- 1. model (parameter) uncertainty: draw all coefficients jointly ---
    draws = rng.multivariate_normal(p_hat, model.res_.cov_params().to_numpy(), size=n_sim)
    beta_d, alpha_d = draws[:, :-1], np.clip(draws[:, -1], 1e-6, None)
    mu0_d = np.exp(X0 @ beta_d.T)                                   # comparable days x draws
    mu1_d = mu0_d * np.exp(beta_d[:, j_snow])
    mu0_hat = np.exp(X0 @ beta_hat)
    irr_hat = float(np.exp(beta_hat[j_snow]))
    mu1_hat = mu0_hat * irr_hat

    # --- 2. day-to-day variation: one random comparable day per draw, then a NB count ---
    day = rng.integers(0, len(comp), n_sim)
    def nb_draw(mu, alpha):
        n = 1 / alpha
        return rng.negative_binomial(n, n / (n + mu))
    y_fixed = nb_draw(mu1_hat[day], np.full(n_sim, alpha_hat))                        # parameters fixed
    y_param = nb_draw(mu1_d[day, np.arange(n_sim)], alpha_d)                          # + parameter uncertainty
    # --- 3. few observed storms: heavy-snow effect from the storm bootstrap ---
    boot = unc["boot_log_irr"]
    b_snow = rng.choice(boot, n_sim, replace=True)
    mu1_storm = mu0_d[day, np.arange(n_sim)] * np.exp(b_snow)
    y_all = nb_draw(mu1_storm, alpha_d)                                               # all three sources

    # --- observed storm days, with what the model says about each ---
    st = data[data["heavy_snow"] == 1]
    mu_st = model.predict(st)
    lo, hi = model.interval(st, level=0.95)
    observed = pd.DataFrame({"evidence_type": OBSERVED, "date": st["date"].dt.date.to_numpy(), "weekday_num": st["weekday_num"].to_numpy(),
                             "snow_cm": st["snow_cm"].to_numpy(), "actual_incidents": st["incidents"].to_numpy(),
                             "model_expected": mu_st.round(1), "model_95_low": lo, "model_95_high": hi,
                             "model_expected_without_snow": np.exp(_design(model, st, heavy_snow=0) @ beta_hat).round(1)})
    observed["inside_95_interval"] = observed["actual_incidents"].between(observed["model_95_low"], observed["model_95_high"])

    # Storm-to-storm variation: each observed storm's multiplier (actual / model expectation WITHOUT snow).
    # NB variation is estimated mostly on ordinary days, so this shows whether storms vary more than that.
    mult = observed["actual_incidents"] / observed["model_expected_without_snow"]
    observed["storm_multiplier"] = mult.round(2)
    storm_range = np.array([mu0_hat.mean() * m for m in mult])

    def row(layer, quantity, est, sample, label=MODEL, note=""):
        q = np.percentile(sample, [2.5, 10, 90, 97.5])
        return {"evidence_type": label, "uncertainty_layer": layer, "quantity": quantity, "estimate": est,
                "low_95": q[0], "low_80": q[1], "high_80": q[2], "high_95": q[3], "note": note}

    extra_d = (mu1_d - mu0_d).mean(axis=0)
    rows = [
        row("1. model uncertainty", "Expected incidents, comparable ordinary day", mu0_hat.mean(), mu0_d.mean(axis=0)),
        row("1. model uncertainty", "Expected incidents, same days with heavy snow", mu1_hat.mean(), mu1_d.mean(axis=0)),
        row("1. model uncertainty", "Expected EXTRA incidents on a heavy-snow day", (mu1_hat - mu0_hat).mean(), extra_d),
        row("2. + day-to-day variation", "Incidents on one heavy-snow day (parameters fixed)", np.median(y_fixed), y_fixed,
            note="Spread from normal daily variation and the range of comparable days only"),
        row("1+2. model + day-to-day", "Incidents on one heavy-snow day", np.median(y_param), y_param),
        row("1+2+3. all sources", "Incidents on one heavy-snow day", np.median(y_all), y_all,
            note=f"Heavy-snow effect resampled over the {unc['n_storms']} observed storm days"),
        {"evidence_type": MODEL, "uncertainty_layer": "Check: storm-to-storm spread", "quantity":
         "Each observed storm's multiplier applied to a comparable day (min / median / max)",
         "estimate": float(np.median(storm_range)), "low_95": float(storm_range.min()), "low_80": np.nan, "high_80": np.nan,
         "high_95": float(storm_range.max()), "note": f"{len(mult)} storms: multipliers {mult.min():.2f} to {mult.max():.2f}; "
         f"{int(observed['inside_95_interval'].sum())} of {len(observed)} storm days inside the model's 95 % interval"},
    ]
    summary = pd.DataFrame(rows)

    # --- the heavy-snow effect itself (IRR), three ways ---
    ci = model.irr().loc["heavy_snow"]
    boot_irr = np.exp(boot)
    irr = pd.DataFrame([
        {"evidence_type": MODEL, "method": "Model (Wald CI)", "IRR": ci["IRR"], "low_95": ci["ci_low"], "high_95": ci["ci_high"]},
        {"evidence_type": MODEL, "method": f"Storm bootstrap ({len(boot)} refits, {unc['boot_failed']} failed)",
         "IRR": float(np.median(boot_irr)), "low_95": float(np.percentile(boot_irr, 2.5)), "high_95": float(np.percentile(boot_irr, 97.5))},
        {"evidence_type": MODEL, "method": "Leave-one-storm-out (min to max)", "IRR": irr_hat,
         "low_95": float(unc["loo_irr"].min()), "high_95": float(unc["loo_irr"].max())},
        {"evidence_type": MODEL, "method": "Observed storm multipliers: actual / model no-snow expectation (median, min to max)",
         "IRR": float(mult.median()), "low_95": float(mult.min()), "high_95": float(mult.max())},
        {"evidence_type": MODEL, "method": "Phase 4 inference model (month + weekday, HAC), for comparison",
         "IRR": PHASE4_BUS_SNOW_IRR[0] if level == "bus" else np.nan,
         "low_95": PHASE4_BUS_SNOW_IRR[1] if level == "bus" else np.nan,
         "high_95": PHASE4_BUS_SNOW_IRR[2] if level == "bus" else np.nan},
    ])

    # --- aftermath: the two days after >= 10 cm ---
    a = model.irr().loc["aftermath"]
    aft_d = (mu0_d * (np.exp(beta_d[:, j_after]) - 1)).mean(axis=0)
    aftermath = pd.DataFrame([{"evidence_type": MODEL, "quantity": "Expected EXTRA incidents on each of the 2 days after",
                               "IRR": a["IRR"], "estimate": float((mu0_hat * (a["IRR"] - 1)).mean()),
                               "low_95": float(np.percentile(aft_d, 2.5)), "high_95": float(np.percentile(aft_d, 97.5))}])

    return ScenarioResult(
        scenario=f"Heavy snow (>= {HEAVY_SNOW_CM} cm) - {level}, months {list(months)}, {day_type}s",
        evidence_grade=STRONG if level == "bus" else DESCRIPTIVE,
        tables={"summary": summary, "irr": irr, "aftermath": aftermath, "storm_days": observed},
        assumptions=[
            "Same model specification as Phase 6 (NB: recent level, weekday, holiday, weather flags), refitted on 2025-01-29 to 2026-10-31.",
            "Snowfall enters as 'heavy snow day (>= 10 cm)': the 8 storm days are too few to model snowfall amount.",
            f"Comparable days: {len(comp)} real non-holiday {day_type}s in months {list(months)} without heavy snow, "
            "storm aftermath, extreme cold, heavy rain or heat.",
            "Observed snowfall is used as a stand-in for a perfect forecast.",
        ],
        limitations=[
            f"Only {unc['n_storms']} heavy-snow days in 22 months.",
            "Association, not cause: snow days also differ in visibility, traffic, staffing and demand.",
            "Record storms can exceed the model's interval (15 Jan 2026); treat estimates as a lower bound for extreme storms.",
            "Incident counts, not risk per trip (no service-volume data).",
        ],
        seed=seed,
    )


def storm_season_arithmetic(extra_per_storm: tuple[float, float, float], n_storm_days: int) -> pd.DataFrame:
    """Hypothetical arithmetic: total extra incidents IF a season had `n_storm_days` heavy-snow days.

    extra_per_storm = (estimate, low_95, high_95) from snow_scenario. Multiplying the CI bounds
    treats the storms' effects as perfectly correlated, so the range is deliberately wide.
    """
    check_range("n_storm_days", n_storm_days, 0, 30)
    est, lo, hi = extra_per_storm
    return pd.DataFrame([{"evidence_type": HYPOTHETICAL, "assumed_storm_days": n_storm_days,
                          "extra_incidents": est * n_storm_days, "low": lo * n_storm_days, "high": hi * n_storm_days,
                          "note": "The number of storm days is your assumption, not a forecast"}])


# ================================================================ scenario 2: heat
HVAC_CODE = "EFHVA"              # bus 'HEAT / VENT / AC' equipment incidents
HEAT_REFERENCE_C = 32            # reference point only, NOT a model threshold
SPELL_THRESHOLD_C = 32           # a 'hot spell' = consecutive days with max >= 32 C
HEAT_SEASON_MONTHS = (5, 6, 7, 8, 9)
HOT_DAY_C = 30                   # days used to judge the heat models (Phase 6 heat flag)
TEMP_BAND_EDGES = [-np.inf, 20, 25, 28, 30, 32, 34, np.inf]
TEMP_BAND_LABELS = ["< 20", "20-25", "25-28", "28-30", "30-32", "32-34", ">= 34"]


def hvac_daily(inc: pd.DataFrame | None = None, weather: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per study day: max temperature and the number of bus HVAC incidents (zeros included)."""
    inc = pd.read_parquet(config.PROCESSED_DIR / "incidents_clean.parquet") if inc is None else inc
    weather = pd.read_parquet(config.PROCESSED_DIR / "weather_daily.parquet") if weather is None else weather
    h = inc[(inc["mode"] == "bus") & (inc["code"] == HVAC_CODE)].groupby("date").size()
    d = weather[["date", "temp_max_c"]].copy()
    d["hvac"] = d["date"].map(h).fillna(0).astype(int)
    d["year"], d["month"] = d["date"].dt.year, d["date"].dt.month
    d["weekend"] = (d["date"].dt.day_of_week >= 5).astype(int)
    d["first_spell"] = first_spell_flag(d)
    return d.sort_values("date").reset_index(drop=True)


def first_spell_flag(d: pd.DataFrame, threshold: float = SPELL_THRESHOLD_C) -> pd.Series:
    """1 on the days of each year's FIRST run of consecutive days with max temperature >= threshold."""
    d = d.sort_values("date")
    hot = d["temp_max_c"] >= threshold
    run_id = (hot != hot.shift()).cumsum()
    flag = pd.Series(0, index=d.index)
    for _, g in d[hot].groupby(d.loc[hot, "date"].dt.year):
        first_run = run_id[g.index[0]]
        flag[g.index[run_id[g.index] == first_run]] = 1
    return flag


def temperature_band_table(daily: pd.DataFrame) -> pd.DataFrame:
    """Observed HVAC incidents by daily-maximum band over ALL study days; bands are [low, high)."""
    band = pd.cut(daily["temp_max_c"], TEMP_BAND_EDGES, right=False, labels=TEMP_BAND_LABELS)
    g = daily.groupby(band, observed=False)
    t = pd.DataFrame({"days": g.size(), "days_2025": g["year"].apply(lambda y: (y == 2025).sum()),
                      "days_2026": g["year"].apply(lambda y: (y == 2026).sum()),
                      "hvac_incidents": g["hvac"].sum(), "mean_per_day": g["hvac"].mean(),
                      "median_per_day": g["hvac"].median(), "min_per_day": g["hvac"].min(), "max_per_day": g["hvac"].max()})
    t.index = t.index.astype(str)
    t.loc["Missing temperature"] = [daily["temp_max_c"].isna().sum(), np.nan, np.nan,
                                    daily.loc[daily["temp_max_c"].isna(), "hvac"].sum(), np.nan, np.nan, np.nan, np.nan]
    t.loc["Total"] = [len(daily), (daily["year"] == 2025).sum(), (daily["year"] == 2026).sum(), daily["hvac"].sum(),
                      daily["hvac"].mean(), daily["hvac"].median(), daily["hvac"].min(), daily["hvac"].max()]
    t.insert(0, "evidence_type", OBSERVED)
    return t.rename_axis("daily_max_band_C").reset_index()


def _heat_X(d: pd.DataFrame, first_spell: bool) -> pd.DataFrame:
    cols = ["temp_max_c", "weekend"] + (["first_spell"] if first_spell else [])
    return sm.add_constant(d[cols].astype(float), has_constant="add")


def fit_heat_model(d: pd.DataFrame, first_spell: bool):
    """NB2 regression of daily HVAC incidents on max temperature (+ weekend, + optional first spell).
    HAC (Newey-West, 7 lags) standard errors, as in Phase 4."""
    X = _heat_X(d, first_spell)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        # Start from the Poisson fit (and alpha = 1): without it, Newton steps from statsmodels'
        # default start can overflow on these spiky counts and return NaN.
        start = np.append(sm.GLM(d["hvac"], X, family=sm.families.Poisson()).fit().params.to_numpy(), 1.0)
        res = sm.NegativeBinomial(d["hvac"], X).fit(start_params=start, disp=0, maxiter=500, method="bfgs",
                                                     cov_type="HAC", cov_kwds={"maxlags": 7})
    if not np.isfinite(res.llf):
        raise RuntimeError("heat model did not converge")
    return res


def _heat_predict(res, d, first_spell):
    p = res.params.drop("alpha")
    mu = np.exp(_heat_X(d, first_spell)[p.index].to_numpy() @ p.to_numpy())
    n = 1 / max(res.params["alpha"], 1e-6)
    return mu, stats.nbinom.ppf(0.1, n, n / (n + mu)), stats.nbinom.ppf(0.9, n, n / (n + mu))


# Pre-declared decision rules (written before the models were fitted; documented in docs/scenario_methodology.md)
RULES = {
    "F1": "First spell: likelihood-ratio p < 0.05 AND AIC improves by >= 4 (both years pooled)",
    "F2": "First spell: effect > 1 (IRR) when fitted on 2025 alone AND on 2026 alone",
    "F3": "First spell: lower out-of-year MAE on hot days (max >= 30 C) than the temperature-only model, in BOTH directions",
    "T1": "Temperature: slope positive in each year, and the two years' 95 % CIs overlap",
    "T2": "Temperature: lower out-of-year MAE on hot days than the naive baseline (training-year hot-day mean), in BOTH directions",
    "T3": "Temperature: out-of-year 80 % interval coverage on hot days >= 70 %, in BOTH directions",
}


def heat_model_selection(daily: pd.DataFrame) -> dict:
    """Apply the pre-declared rules. Returns the decision, per-rule results and the evidence tables.

    Decision: 'first_spell'      if F1-F3 and T1-T3 all pass
              'temperature_only' if F fails but T1-T3 pass
              'observed_only'    otherwise (the fallback set in advance)
    """
    s = daily[daily["month"].isin(HEAT_SEASON_MONTHS)].reset_index(drop=True)
    full = {fs: fit_heat_model(s, fs) for fs in (False, True)}
    lr = 2 * (full[True].llf - full[False].llf)
    lr_p = float(stats.chi2.sf(lr, 1))
    d_aic = float(full[True].aic - full[False].aic)

    per_year, cross = {}, []
    for yr in (2025, 2026):
        per_year[yr] = {fs: fit_heat_model(s[s["year"] == yr], fs) for fs in (False, True)}
    for tr, te in ((2025, 2026), (2026, 2025)):
        test = s[(s["year"] == te) & (s["temp_max_c"] >= HOT_DAY_C)]
        train = s[(s["year"] == tr)]
        naive = train.loc[train["temp_max_c"] >= HOT_DAY_C, "hvac"].mean()
        row = {"train": tr, "test": te, "hot_test_days": len(test),
               "MAE_naive": float(np.mean(np.abs(test["hvac"] - naive)))}
        for fs, tag in ((False, "temp_only"), (True, "first_spell")):
            mu, lo, hi = _heat_predict(per_year[tr][fs], test, fs)
            row[f"MAE_{tag}"] = float(np.mean(np.abs(test["hvac"] - mu)))
            row[f"cov80_{tag}"] = float(np.mean((test["hvac"] >= lo) & (test["hvac"] <= hi)))
        fs_days = test[test["first_spell"] == 1]
        if len(fs_days):
            row["first_spell_days_actual_mean"] = fs_days["hvac"].mean()
            row["first_spell_days_pred_temp_only"] = _heat_predict(per_year[tr][False], fs_days, False)[0].mean()
            row["first_spell_days_pred_first_spell"] = _heat_predict(per_year[tr][True], fs_days, True)[0].mean()
        cross.append(row)
    cross = pd.DataFrame(cross)

    coef = []
    for label, res in [("pooled", full[True]), ("2025", per_year[2025][True]), ("2026", per_year[2026][True]),
                       ("pooled (temp only)", full[False]), ("2025 (temp only)", per_year[2025][False]),
                       ("2026 (temp only)", per_year[2026][False])]:
        ci = res.conf_int()
        for term in [t for t in ("temp_max_c", "first_spell") if t in res.params]:
            coef.append({"fit": label, "term": term, "IRR": np.exp(res.params[term]),
                         "low_95": np.exp(ci.loc[term, 0]), "high_95": np.exp(ci.loc[term, 1]), "p_value": res.pvalues[term]})
    coef = pd.DataFrame(coef)

    def c(fit, term, col):
        return float(coef.loc[(coef["fit"] == fit) & (coef["term"] == term), col].iloc[0])
    t25, t26 = "2025 (temp only)", "2026 (temp only)"
    passed = {
        "F1": lr_p < 0.05 and d_aic <= -4,
        "F2": c("2025", "first_spell", "IRR") > 1 and c("2026", "first_spell", "IRR") > 1,
        "F3": bool((cross["MAE_first_spell"] < cross["MAE_temp_only"]).all()),
        "T1": c(t25, "temp_max_c", "IRR") > 1 and c(t26, "temp_max_c", "IRR") > 1
              and c(t25, "temp_max_c", "low_95") <= c(t26, "temp_max_c", "high_95")
              and c(t26, "temp_max_c", "low_95") <= c(t25, "temp_max_c", "high_95"),
        "T2": bool((cross["MAE_temp_only"] < cross["MAE_naive"]).all()),
        "T3": bool((cross["cov80_temp_only"] >= 0.70).all()),
    }
    t_ok = passed["T1"] and passed["T2"] and passed["T3"]
    decision = ("first_spell" if t_ok and passed["F1"] and passed["F2"] and passed["F3"]
                else "temperature_only" if t_ok else "observed_only")
    rules = pd.DataFrame([{"evidence_type": MODEL, "rule": k, "description": RULES[k], "passed": bool(v)} for k, v in passed.items()])
    return {"decision": decision, "rules": rules, "lr_stat": lr, "lr_p": lr_p, "delta_aic": d_aic,
            "cross_year": cross.assign(evidence_type=MODEL), "coefficients": coef.assign(evidence_type=MODEL),
            "season_days": s, "models": full}


def heat_scenario(temp_max_c: float, weekend: bool = False, first_spell: bool = False, daily: pd.DataFrame | None = None,
                  selection: dict | None = None, n_sim: int = 4000, seed: int = SEED) -> ScenarioResult:
    """Bus HVAC incidents on a day with the given maximum temperature (May-September).

    Observed days within +/- 1 C are always shown. A model estimate is added only if the
    pre-declared rules selected a model; `first_spell` is used only if that variable was retained.
    """
    daily = hvac_daily() if daily is None else daily
    sel = selection or heat_model_selection(daily)
    s = sel["season_days"]
    check_range("temp_max_c", temp_max_c, float(s["temp_max_c"].min()), float(s["temp_max_c"].max()))
    near = s[(s["temp_max_c"] - temp_max_c).abs() <= 1].sort_values("date")
    tables = {
        "observed_nearby_days": near[["date", "temp_max_c", "weekend", "first_spell", "hvac"]].assign(evidence_type=OBSERVED),
        "observed_bands": temperature_band_table(daily),
    }
    use_fs = sel["decision"] == "first_spell"
    if sel["decision"] != "observed_only":
        rng = np.random.default_rng(seed)
        res = sel["models"][use_fs]
        p = res.params
        rows = []
        for t in (temp_max_c, HEAT_REFERENCE_C):
            x = pd.DataFrame({"temp_max_c": [t], "weekend": [int(weekend)], "first_spell": [int(first_spell and use_fs)]})
            X = _heat_X(x, use_fs)[p.drop("alpha").index].to_numpy()
            dr = rng.multivariate_normal(p.to_numpy(), res.cov_params().to_numpy(), size=n_sim)
            mu_d = np.exp(X @ dr[:, :-1].T).ravel()
            n = 1 / np.clip(dr[:, -1], 1e-6, None)
            y = rng.negative_binomial(n, n / (n + mu_d))
            mu_hat = float(np.exp(X @ p.drop("alpha").to_numpy())[0])
            rows.append({"evidence_type": MODEL, "temp_max_c": t, "is_reference_32C": t == HEAT_REFERENCE_C,
                         "expected_hvac": mu_hat, "expected_low_95": np.percentile(mu_d, 2.5), "expected_high_95": np.percentile(mu_d, 97.5),
                         "one_day_low_80": np.percentile(y, 10), "one_day_high_80": np.percentile(y, 90),
                         "one_day_low_95": np.percentile(y, 2.5), "one_day_high_95": np.percentile(y, 97.5)})
        tables["model"] = pd.DataFrame(rows)
    return ScenarioResult(
        scenario=f"Heat: daily max {temp_max_c} C, {'weekend' if weekend else 'weekday'}"
                 + (", first hot spell of the season" if first_spell and use_fs else ""),
        evidence_grade=ROUGH if sel["decision"] != "observed_only" else DESCRIPTIVE,
        tables=tables,
        assumptions=[
            f"Model decision from the pre-declared rules: {sel['decision']}.",
            "Temperature is continuous; 32 C is shown as a reference point, not a threshold.",
            "Fitted on May-September days of 2025 and 2026 (heating faults in winter are a different process).",
            f"'First hot spell' = the first run of consecutive days with max >= {SPELL_THRESHOLD_C} C in a year.",
        ],
        limitations=[
            f"Only {int((s['temp_max_c'] >= 32).sum())} days reached 32 C, in two summers.",
            "Days at the same temperature differ hugely (e.g. 34.7 C: 90 vs 6 incidents); the data can't say why.",
            "Association, not cause. Not a forecast of the next heat wave.",
        ],
        seed=seed,
    )


def observed_storm_comparison(level: str, months=(12, 1, 2, 3)) -> pd.DataFrame:
    """OBSERVED ONLY (used for streetcar and subway, where Phase 4 evidence was insufficient / moderate):
    each heavy-snow day's count next to the median of comparable days of the same day type."""
    data = snow_data(level)
    rows = []
    for _, d in data[data["heavy_snow"] == 1].iterrows():
        day_type = "weekday" if d["weekday_num"] < 5 else "weekend"
        comp = comparable_days(data, months, day_type)["incidents"]
        rows.append({"evidence_type": OBSERVED, "mode": level, "date": d["date"].date(), "day_type": day_type,
                     "snow_cm": d["snow_cm"], "incidents": d["incidents"], "comparable_days_median": comp.median(),
                     "comparable_days_p10": comp.quantile(.1), "comparable_days_p90": comp.quantile(.9),
                     "ratio_to_median": d["incidents"] / comp.median()})
    return pd.DataFrame(rows)
