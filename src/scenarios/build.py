"""Phase 8: compute every scenario table and save it, reproducibly.

    python -m src.scenarios.build

Outputs reports/metrics/08_*.csv. Fixed seeds throughout (common.SEED), so re-running
gives identical numbers. The dashboard reads these files and calls the same functions,
so it doesn't re-implement any calculation.
"""

from __future__ import annotations

import json

import pandas as pd

from src import config
from src.analytics.vulnerability import route_profiles
from src.scenarios import diversions, routes, weather
from src.scenarios.common import SEED

OUT = config.PROJECT_ROOT / "reports" / "metrics"
N_BOOT_STORMS = 1000
N_BOOT_ROUTES = 2000


def load():
    inc = pd.read_parquet(config.PROCESSED_DIR / "incidents_clean.parquet")
    dates = pd.date_range(config.STUDY_START, config.STUDY_END)
    return inc, dates


def run_all(write: bool = True) -> dict:
    inc, dates = load()
    res: dict = {}

    # ---- scenario 1: heavy snow (bus model; streetcar / subway observed only) ----
    data = weather.snow_data("bus")
    unc = weather.snow_irr_uncertainty(data, n_boot=N_BOOT_STORMS, seed=SEED)
    snow = {dt: weather.snow_scenario("bus", day_type=dt, data=data, uncertainty=unc, seed=SEED) for dt in ("weekday", "weekend")}
    res["snow"] = snow
    res["snow_summary"] = pd.concat([s.tables["summary"].assign(day_type=dt) for dt, s in snow.items()], ignore_index=True)
    res["snow_irr"] = snow["weekday"].tables["irr"]
    res["snow_aftermath"] = pd.concat([s.tables["aftermath"].assign(day_type=dt) for dt, s in snow.items()], ignore_index=True)
    res["snow_storm_days"] = snow["weekday"].tables["storm_days"]
    res["snow_loo"] = unc["loo_irr"].rename_axis("storm_left_out").reset_index().assign(evidence_type="Model estimate")
    # Saved so the dashboard can rebuild the snow scenario without 1,000 refits (weather.load_snow_uncertainty)
    res["snow_boot_log_irr"] = pd.DataFrame({"boot_log_irr": unc["boot_log_irr"], "evidence_type": "Model estimate"})
    res["snow_observed_other_modes"] = pd.concat([weather.observed_storm_comparison(m) for m in ("streetcar", "subway")],
                                                 ignore_index=True)

    # ---- scenario 2: heat ----
    daily = weather.hvac_daily(inc)
    sel = weather.heat_model_selection(daily)
    res["heat_selection"] = sel
    res["temperature_bands"] = weather.temperature_band_table(daily)
    res["heat_rules"] = sel["rules"]
    res["heat_cross_year"] = sel["cross_year"]
    res["heat_coefficients"] = sel["coefficients"]
    res["heat_first_spell_days"] = daily[daily["first_spell"] == 1][["date", "temp_max_c", "hvac"]].assign(evidence_type="Observed")
    res["heat_examples"] = {t: weather.heat_scenario(t, daily=daily, selection=sel) for t in (30.0, 32.0, 35.0)}

    # ---- scenario 3: routes ----
    prof = route_profiles(inc, dates)
    rows = []
    for _, p in prof[(prof["mode"].isin(["bus", "streetcar"])) & (prof["reliability"] != "insufficient")].iterrows():
        r = routes.route_period_scenario(inc, dates, p["mode"], p["line"], horizon_days=30, n_boot=N_BOOT_ROUTES,
                                         seed=SEED, profiles=prof)
        f = r.tables["frequency"].set_index("quantity")
        sev = r.tables["severity_profile"].iloc[0]
        rows.append({"evidence_type_frequency": "Model estimate", "evidence_type_severity": "Observed",
                     "evidence_type": "Model estimate", "mode": p["mode"], "line": p["line"], "reliability": p["reliability"],
                     "incidents_30d_median": f.iloc[0]["median"], "incidents_30d_low_80": f.iloc[0]["low_80"],
                     "incidents_30d_high_80": f.iloc[0]["high_80"], "incidents_30d_low_95": f.iloc[0]["low_95"],
                     "incidents_30d_high_95": f.iloc[0]["high_95"],
                     "long_30d_median": f.iloc[1]["median"], "long_30d_low_80": f.iloc[1]["low_80"], "long_30d_high_80": f.iloc[1]["high_80"],
                     "over30_rate_pct": sev["over30_rate_pct"], "over30_ci_low": sev["over30_ci_low"], "over30_ci_high": sev["over30_ci_high"],
                     "p90_delay": sev["p90_delay"], "profile": sev["profile"], "flag_30_recording": sev["flag_30_recording"]})
    res["route_scenarios"] = pd.DataFrame(rows)
    res["route_backtest"] = pd.concat([routes.route_backtest(inc, m, n_boot=1000, seed=SEED) for m in ("bus", "streetcar")],
                                      ignore_index=True)

    # ---- scenario 4: diversions ----
    dv = diversions.diversion_scenario(inc, top_n=15)
    res["diversions"] = dv
    res["diversion_network"] = dv.tables["network"]
    res["diversion_reporting"] = dv.tables["reporting"]
    res["diversion_top_routes"] = dv.tables["top_routes"]

    if write:
        for k, v in res.items():
            if isinstance(v, pd.DataFrame):
                v.to_csv(OUT / f"08_{k}.csv", index=False)
        bt = res["route_backtest"]
        summary = {
            "seed": SEED,
            "heat_decision": sel["decision"], "heat_rules_passed": dict(zip(sel["rules"]["rule"], sel["rules"]["passed"])),
            "heat_first_spell_lr_p": sel["lr_p"], "heat_first_spell_delta_aic": sel["delta_aic"],
            "snow_storm_bootstrap_refits": int(len(unc["boot_log_irr"])), "snow_storm_bootstrap_failed": int(unc["boot_failed"]),
            "route_backtest_mean_cov80": bt.groupby("mode")["cov80"].mean().round(3).to_dict(),
            "route_backtest_mean_cov95": bt.groupby("mode")["cov95"].mean().round(3).to_dict(),
        }
        (OUT / "08_scenario_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return res


if __name__ == "__main__":
    r = run_all()
    print("heat decision:", r["heat_selection"]["decision"])
    print(r["snow_summary"].round(1).to_string())
