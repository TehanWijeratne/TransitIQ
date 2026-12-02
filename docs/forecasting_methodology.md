# Forecasting Methodology (Phase 6)

- **Run:** `python -m src.modelling.train` (about 3 minutes; deterministic, `random_state = 42`).
- **Notebook:** `notebooks/06_forecasting.ipynb`
- **Tests:** `tests/test_modelling.py`

## 1. Task
- **What:** one-day-ahead forecast of the **daily number of logged incidents**, for the whole network and for each mode (bus, streetcar, subway).
- **When:** the forecast for day *t* is made at the end of day *t − 1*.

## 2. Features (`src/modelling/features.py`)
| Group | Features | Available at t−1? |
|---|---|---|
| History | `lag_1` (yesterday), `lag_7` (same day last week), `roll_7`, `roll_28` (averages of the previous 7/28 days), `same_weekday_4w` (mean of t−7, t−14, t−21, t−28) | Yes, all built with `shift(≥1)` |
| Calendar | `weekday_num`, `is_holiday`, `month` | Yes, known in advance |
| Past weather | `snow_prev2` (snow on t−1 + t−2), `aftermath` (`snow_prev2` ≥ 10 cm) | Yes, observed |
| Same-day weather | `heavy_snow` (≥ 10 cm), `snow_cm`, `extreme_cold` (mean < −10 °C), `temp_mean_c`, `heavy_rain` (≥ 15 mm), `rain_mm`, `heat` (max ≥ 30 °C), `temp_max_c` | Only as a forecast. Observed values are used as a **perfect-forecast stand-in**, so results with weather are an upper bound. Every model is also run without them. |

- **Thresholds:** carried over from Phase 4 (snow, cold, rain). The heat threshold of 30 °C is new and tested here.
- **Leakage guard:** `test_features_do_not_use_same_day_target` adds 10,000 to one day's target and asserts that no history feature on that day changes, while the next day's `lag_1` does.

## 3. Data split
| Period | Use |
|---|---|
| 2025-01-01 → 01-28 | Warm-up for 28-day features |
| 2025-01-29 → 12-31 | Training. **Rolling-origin CV:** each month Jun–Dec 2025 is forecast by a model trained on all earlier data (about 214 forecast days). |
| 2026-01-01 → 10-31 | **Out-of-time test** (304 days). Every model is refit on all of 2025 and forecasts each day one step ahead, with actual history up to the previous day. Used once, for reporting. |

There are no random splits: they would leak future information into training.

## 4. Models (`src/modelling/models.py`)
| Model | Notes |
|---|---|
| Baselines | Previous day; same day last week; mean of the last 4 same weekdays; 2025 weekday average |
| Poisson GLM / negative binomial GLM | `log(1+roll_28)`, `log(1+lag_7)`, `log(1+lag_1)`, weekday dummies, holiday, aftermath (+ heavy snow, extreme cold, heavy rain, heat). A feature that never varies in the training window is dropped for that fit (its effect is neutral). NB prediction intervals come from the fitted NB2 distribution (n = 1/α). |
| Random forest | 500 trees, `min_samples_leaf = 3`, `max_features = 0.3` (tuned on Oct–Dec 2025) |
| Gradient boosting | `HistGradientBoostingRegressor(loss = "poisson")`, depth 3, learning rate 0.03, 100 iterations, `min_samples_leaf = 10` (tuned on Oct–Dec 2025) |

## 5. Selection rule (declared before testing)
**The simplest model whose CV MAE is within 5 % of the best.**
- Order: baseline < GLM < random forest < gradient boosting.
- Among GLMs: negative binomial preferred (overdispersion, Phase 4), and the weather version preferred (storm use case).

## 6. Evaluation (`src/modelling/evaluate.py`)
- **Accuracy:** MAE, RMSE, MAPE, MASE (scaled by the 2025 in-sample error of "same day last week"), bias, mean Poisson deviance.
- **Significance:** moving-block bootstrap (7-day blocks, 2,000 resamples) 95 % CI for the MAE difference against (a) the CV-best baseline and (b) the hindsight-best baseline.
- **Uncertainty:** NB 80 %/95 % interval coverage, plus an empirical 80 % interval for the selected model (from CV residuals).
- **Diagnostics:** bias by month; MAE by weather condition (heavy snow, aftermath, extreme cold, heat, normal); NB rate ratios; permutation importance for gradient boosting.

## 7. Artefacts
| File | Content |
|---|---|
| `models/06_<level>_selected.joblib`, `models/06_<level>_negbin.joblib` | Fitted selected model and NB GLM per series (git-ignored; regenerate with the run command) |
| `reports/metrics/06_model_metrics.csv` | CV and test metrics, every model × series |
| `reports/metrics/06_test_predictions.parquet` | Daily 2026 forecasts from every model, with NB intervals |
| `reports/metrics/06_selection_summary.json` | Selected model, bootstrap comparisons, interval coverage |
| `reports/figures/06_*.png` | Split, forecasts with intervals, bias by month, model interpretation |
