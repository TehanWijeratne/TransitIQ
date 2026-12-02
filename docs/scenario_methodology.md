# Scenario Methodology (Phase 8)

- **Code:** `src/scenarios/` (`common.py`, `weather.py`, `routes.py`, `diversions.py`, `build.py`)
- **Tests:** `tests/test_scenarios.py` (18 tests)
- **Reproduce:** `python -m src.scenarios.build`. This writes `reports/metrics/08_*.csv` and `08_scenario_summary.json`. Seed 42 is used everywhere, so re-runs give identical numbers.
- **Analysis and figures:** `notebooks/08_scenario_explorer.ipynb`

## 1. Evidence labels
Every table a scenario returns has an `evidence_type` column. `ScenarioResult` refuses tables without one.

| Label | Meaning |
|---|---|
| Observed | What happened in 2025-01-01 to 2026-10-31 |
| Model estimate | Output of a fitted model (or a resampling of real days), with its uncertainty |
| Hypothetical arithmetic | A calculation on an assumption the user chooses, e.g. a number of storm days. Not a prediction. |

**What is not modelled:**
- Intervention effects (e.g. "if incidents fell by X %"). The data contains no interventions.
- Causal effects. Every weather result is an association: "days like this had…".
- **Extrapolation:** `check_range` refuses inputs outside the observed range:
  - heat: 8.3–36.8 °C (May–Sep)
  - route horizons: 7–365 days
  - hypothetical storm counts: 0–30

## 2. What is reused (no duplicate logic)
| Need | Reused from | Function |
|---|---|---|
| Daily series and leakage-safe features | Phase 6 | `src.modelling.features.load_series`, `add_features` |
| Snow model specification and intervals | Phase 6 | `src.modelling.models.CountGLM` (`fit`, `predict`, `interval`, `irr`) |
| Block bootstrap | Phase 6 | `src.modelling.evaluate.moving_block_indices`. Factored out of `block_bootstrap_mae_diff`; the Phase 6 results are unchanged because the random-number sequence is identical. |
| Route profiles, classification, pseudo-routes | Phase 7 | `src.analytics.vulnerability.route_profiles`, `classify`, `NOT_ROUTES`, `diversion_profile` |
| KPIs with/without diversions | Phase 2/3 | `src.analytics.kpis.kpi_table` |
| Thresholds | config | `SEVERE_DELAY_MIN`, `ROUTE_MIN_RELIABLE`, `ROUTE_MIN_PROVISIONAL`; heavy snow = `features.HEAVY_SNOW_CM` (10 cm) |

The only new model is the bus HVAC count model (scenario 2). Phase 6 recommended it, and no earlier phase had it.

## 3. Scenario 1 — Heavy snow (bus: Model estimate; streetcar and subway: Observed)
1. **Data:** the Phase 6 bus feature table from 2025-01-29 (first day with full lag history) to 2026-10-31.
2. **Model:** `CountGLM("negbin")`, the Phase 6 specification, refitted on all of these days so that all 8 heavy-snow days count. Phase 6 trained on 2025 only to keep 2026 as a test.
3. **Comparable days:** non-holiday days of the chosen day type in Dec–Mar with `heavy_snow = aftermath = extreme_cold = heavy_rain = heat = 0`. That's 102 weekdays.
4. **Counterfactual:**
   - μ₀ = model expectation on each comparable day.
   - μ₁ = the same with `heavy_snow = 1`, so μ₁ = μ₀ × IRR.
   - Extra incidents = mean(μ₁ − μ₀).
5. **Uncertainty layers** (4,000 simulations):

| Layer | How |
|---|---|
| 1. Model (parameter) uncertainty | Coefficients and α drawn from N(β̂, Cov(β̂)) |
| 2. Normal day-to-day variation | A random comparable day, then a negative binomial draw: n = 1/α, p = n/(n+μ) |
| 3. Few observed storms | Heavy-snow coefficient replaced by draws from the **storm bootstrap**: the 8 storm days resampled with replacement and the model refitted 1,000 times (0 failures) |
| Check | **Leave-one-storm-out** refits (8). **Observed storm multipliers** = actual ÷ model expectation without snow, applied to comparable days. Coverage of the 8 storm days by the 95 % interval. |

6. **Aftermath:** the model's `aftermath` term (2 days after ≥ 10 cm).
7. **Hypothetical arithmetic:** `storm_season_arithmetic(extra, N)` = N × extra. It multiplies the CI bounds, which treats storms as perfectly correlated, so the range is deliberately wide.
8. **Streetcar and subway:** observed only. Each storm day's count is compared with the median, P10 and P90 of comparable days of the same day type.

## 4. Scenario 2 — Heat (decided by pre-declared rules)
1. **Data:** all 669 days. Daily bus incidents with code `EFHVA` (heat / vent / AC), with zero days included.
2. **Temperature band table:** bands are [lower, upper) — < 20, 20–25, 25–28, 28–30, 30–32, 32–34, ≥ 34 °C — plus a "Missing temperature" row and a "Total" row that must equal 669 days and 2,238 incidents (tested).
3. **First hot spell:** in each calendar year, the first run of consecutive days with max ≥ 32 °C (2025: 22–24 June; 2026: 30 June – 3 July).
4. **Model (candidate):**
   - NB2 with log μ = β₀ + β₁·temp_max + β₂·weekend [+ β₃·first_spell]
   - fitted on May–September days only (winter HVAC incidents are heating faults)
   - HAC (Newey–West, 7 lags) standard errors
   - Poisson start values
5. **Rules, fixed before fitting:**

| Rule | Requirement |
|---|---|
| F1 | First spell: likelihood-ratio p < 0.05 AND AIC improves by ≥ 4 (pooled) |
| F2 | First spell: IRR > 1 when fitted on 2025 alone AND on 2026 alone |
| F3 | First spell: lower out-of-year MAE on hot days (max ≥ 30 °C) than temperature-only, in both directions |
| T1 | Temperature slope positive in each year; the two years' 95 % CIs overlap |
| T2 | Temperature-only beats the naive baseline (training-year hot-day mean) on out-of-year hot days, in both directions |
| T3 | Temperature-only 80 % interval coverage ≥ 70 % on out-of-year hot days, in both directions |

   **Decision:**
   - `first_spell` if all six rules pass
   - `temperature_only` if T1–T3 pass
   - otherwise **`observed_only`** (the fallback I set in advance)
6. **Result (2026-12-02):** `observed_only`. F1, F2 and T1 pass; F3, T2 and T3 fail (details in the findings report).
7. **Scenario output:** in observed-only mode, the band table plus the real days within ±1 °C of the chosen temperature. In a model mode, it would add the expected count with a parameter CI and an NB predictive interval, at the chosen temperature and at the 32 °C reference.

## 5. Scenario 3 — Routes (frequency: Model estimate; severity: Observed)
1. **Population:** the Phase 7 route population. Diversions excluded; pseudo-routes refused; routes with fewer than 50 incidents refused; routes with 50–199 incidents marked provisional.
2. **Frequency:**
   - Build the daily counts of all incidents and of long (> 30 min) incidents over the 669 days, with zero days included.
   - Take a moving-block bootstrap: 7-day blocks, 2,000 resamples, the same blocks for both series.
   - Sum over the chosen horizon (default 30 days). Report the median plus 80 % and 95 % ranges.
3. **Severity:** the Phase 7 profile row (> 30 min rate, P90 with CIs, extreme rate, profile label, "30"-recording flag). Extreme delay is not projected (Phase 7: ρ 0.34 between years).
4. **Backtest (`route_backtest`):** ranges built from 2025 days only are compared with the ten consecutive 30-day windows of 2026, for each route with ≥ 200 incidents.

## 6. Scenario 4 — Diversions (Observed, descriptive only)
- **Network summary:** records, minutes, median, P90, and shares of records and minutes, per mode.
- **Reporting comparison:** `kpi_table` per mode, with diversions included and excluded.
- **Top routes:** by diversion minutes (from `diversion_profile`), including each route's share of the mode's diversion minutes.
- **Route monthly split:** incident minutes vs diversion minutes per month.
- **No forecast and no reduction scenario.**

## 7. Assumptions and limitations (all scenarios)
- 2025–26 conditions are assumed to continue: fleet, schedules, and how incidents are logged.
- Weather is observed weather standing in for a perfect forecast.
- Few events:
  - 8 heavy-snow days
  - 20 days ≥ 32 °C in two summers
  - one year-to-year comparison
- No trip or ridership data, so nothing is per passenger or per trip.
- Bus "30" recording convention (Phase 7) and rounding limit the bus severity measures.
