# Forecasting Findings (Phase 6)

**Question:** can daily TTC incident volumes be forecast one day ahead better than simple rules?

**Short answer:**
- **Yes for the network and buses:** about 20 % lower error than the best simple rule, and statistically clear.
- **Only marginally for the streetcar.**
- **Not clearly for the subway** against a well-chosen simple rule.
- Weather barely changes *average* accuracy but roughly halves the error on **heavy-snow days**.

Methodology: `docs/forecasting_methodology.md`. Analysis: `notebooks/06_forecasting.ipynb`.

## 1. Results on the 2026 out-of-time test (304 days)
| Series (mean/day) | Selected by 2025 CV | Test MAE | Best simple rule (MAE) | Improvement [95 % CI of MAE difference] | Verdict |
|---|---|---|---|---|---|
| Network (283) | NB GLM | **27.9** | 2025 weekday average (34.6) | −6.7 [−11.6, −1.8] | **Clear improvement (−19 %)** |
| Bus (163) | NB GLM | **24.1** | Same weekday, last 4 weeks (28.4)* | −4.3 [−8.3, −0.6] | **Clear improvement (−15 %)** |
| Streetcar (38) | Baseline: same weekday, last 4 weeks | 7.66 | (itself) | NB GLM would have been −0.9 [−2.1, −0.1] | **Marginal** |
| Subway (82) | NB GLM | **11.1** | Same weekday, last 4 weeks (12.1)* | −1.0 [−2.3, +0.0] | **Insufficient evidence** vs a good simple rule |

\*Hindsight-best baseline on 2026 (the toughest comparison). Against the baseline that was best in 2025 cross-validation, NB is 21 % (bus) and 25 % (subway) better.

- **RMSE** (which penalises large misses) improves more than MAE: network 36.5 vs 51.0, because the model handles high-incident days better.
- **Tree models (random forest, gradient boosting) never won.**
  - On network and bus they beat the CV-best baseline by 11–16 %, but they were always worse than the GLM.
  - On the subway they failed (MAE about 13.5–14): trees can't forecast above the levels seen in training, and subway incidents rose in 2026.
  - **One year of training data doesn't support complex ML here.**

## 2. Uncertainty
- **Negative binomial prediction intervals are well calibrated.** 80 % intervals cover 81–84 % of days (network, bus, subway), and 95 % intervals cover 94.7–97 %. Streetcar intervals are slightly too wide (89.5 % for 80 %).
- **Record events exceed the intervals:** 15 Jan 2026 (699 incidents) is above the 95 % upper limit of 667. Treat storm forecasts as **lower bounds**.

## 3. Weather and heat
| Condition (network, 2026) | Days | MAE: NB with weather | NB without weather | Same weekday, 4 weeks |
|---|---|---|---|---|
| Heavy snow (≥ 10 cm) | 2 | **140** | 336 | 374 |
| Storm aftermath | 4 | 31 | 45 | 150 |
| Extreme cold (< −10 °C) | 15 | 48 | **25** | 46 |
| Heat (max ≥ 30 °C) | 13 | **24** | 29 | 36 |
| Normal | 270 | 26 | 27 | 31 |

- **Heavy snow:** weather information is decisive. On 15 Jan 2026 it gave 526 vs 298 without it (actual 699). Two days is little evidence, but it agrees with Phase 4.
- **Extreme cold did not generalise.** In 2025, deep cold coincided with the February storm aftermath, so the model learned an inflated cold effect that over-forecast 2026's cold days. **Recommendation:** drop or rework the cold input for forecasting until more winters are available.
- **Heat is strongly associated with bus air-conditioning incidents.**
  - Bus air-conditioning (`EFHVA`) incidents rose from about 3 to **about 82 per day** in the 22–24 June 2025 heat wave.
  - Across summers they rise steeply with temperature: 1/day at ≤ 25 °C → 9/day at 30–32 °C → **28/day above 32 °C**.
  - Forecasting IRR for heat days on buses: 1.14 [1.06–1.22].
  - The out-of-sample forecasting gain is modest (network), and none for buses, because the effect is concentrated above about 32 °C.
- **Same-day weather overall:** no significant change in average MAE for any series (all bootstrap CIs include 0).

## 4. Bias and limitations
- The model **lags level changes**, because it anchors on the 28-day average:
  - Network over-forecast in Jun–Aug 2026 (+11 to +19/day), when bus incidents fell to about 140/day from about 175 in 2025.
  - Under-forecast in Sep–Oct 2026.
  - The subway was under-forecast by about 5/day on average, as its level kept rising.
- **Limitations:**
  - Only one training year (each season seen once).
  - Perfect-forecast weather assumption.
  - Only 2 heavy-snow test days.
  - No service-volume data.

## 5. What drives the forecasts, and why that isn't causation
- The recent level (`roll_28`, `lag_7`, `same_weekday_4w`) and the weekday dominate both the GLM and the permutation importance of gradient boosting.
- These are **predictive summaries**, not causes: past incidents don't cause future ones.
- The cold example shows that predictive coefficients can encode coincidences in the training year. **Causal or explanatory questions belong to Phase 4.**

## 6. Recommendations
1. **Use the NB GLM for network and bus daily planning forecasts**, with its intervals. Typical error is ±25–28 incidents/day (about 10 %).
2. **For subway and streetcar, the "same weekday over the last 4 weeks" rule is a defensible, transparent alternative.**
3. **Feed heavy-snow forecasts into the model**, and treat storm-day forecasts as lower bounds.
4. **Rework or drop extreme cold as a forecasting input** until more winters of data exist.
5. **Model heat for buses specifically:** a ≥ 32 °C threshold, or bus-HVAC incidents as their own target. **Operationally, check the bus fleet's air-conditioning before summer** (a hypothesis to evaluate with maintenance data).
6. **Refit monthly** to reduce the lag at turning points.
7. **Revisit tree ensembles** once 3+ years of data are available.
