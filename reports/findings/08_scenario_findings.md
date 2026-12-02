# Scenario Explorer Findings (Phase 8)

- **Analysis:** `notebooks/08_scenario_explorer.ipynb`
- **Method and formulas:** `docs/scenario_methodology.md`
- **Code:** `src/scenarios/` (tests: `tests/test_scenarios.py`)
- **Outputs:** `reports/metrics/08_*.csv`, `08_scenario_summary.json`; figures `reports/figures/08_*.png`
- **Reproduce:** `python -m src.scenarios.build` (seed 42)

**Labels:** every number is labelled **Observed**, **Model estimate** or **Hypothetical arithmetic**.
- No intervention effects are modelled.
- No causal claims are made.
- Inputs outside the observed range are refused.

## Summary
| Scenario | Label | Result | Key caveat |
|---|---|---|---|
| Heavy snow, bus | **Model estimate** (strong) | Winter weekday: **+162 [125–205]** incidents (IRR 1.89). A single storm day plausibly about **210–510**. | 8 storms; storms vary more than ordinary days |
| Heavy snow, streetcar / subway | Observed | 0.6–3.0× / 0.65–2.1× of comparable days | Too inconsistent to model |
| Heat, bus HVAC | **Observed only** (pre-declared rules F3, T2, T3 failed) | About 3 per day at 28–30 °C → about 44 per day at ≥ 34 °C. The first ≥ 32 °C spell is worst in both summers. | The size of the effect doesn't transfer between years |
| Route frequency | Model estimate (resampling) | 30-day ranges for 183 bus and 16 streetcar routes | Backtest: 80 % ranges covered 64 % (bus) / 54 % (streetcar) of next-year windows |
| Route severity | Observed | Phase 7 profiles; no extreme-delay projection | Incident counts, not risk per trip |
| Diversions | Observed | **41.5 %** of bus delay-minutes from 7.3 % of records | Planned vs emergency unknown; not passenger delay |

## 1. Heavy snow and bus incidents (Model estimate)
- **Model:** the Phase 6 NB specification (reused), refitted on 2025-01-29 to 2026-10-31.
- **Comparable days:** 102 winter weekdays (Dec–Mar) without snow, aftermath, holiday or other weather flags.

| Winter weekday | Estimate | 95 % range |
|---|---|---|
| Expected incidents, comparable ordinary day | 181 | 178–185 |
| Expected incidents, same days with heavy snow | 343 | 306–386 |
| **Expected extra incidents** | **+162** | **125–205** |
| One storm day, day-to-day variation only | 335 | 229–490 |
| One storm day, + model uncertainty | 338 | 223–498 |
| One storm day, + few-storms uncertainty (all sources) | 336 | **212–511** |
| Check: the 8 observed storm multipliers applied to comparable days | 340 | 234–502 (min–max) |

Winter weekend: 140 → 265 [236–299], extra +125 [96–158], one storm day 155–409.

**The three sources of uncertainty, separately:**
1. **Model uncertainty is small.** The expected count on a storm day is 306–386, and it barely widens the single-day range (229–490 → 223–498).
2. **Normal day-to-day variation dominates a single day's range.**
3. **The small number of storms matters most for the size of the effect itself:**

| Heavy-snow IRR | Estimate | Range |
|---|---|---|
| Model (Wald) | 1.89 | 1.69–2.13 |
| Storm bootstrap (1,000 refits) | 1.88 | **1.54–2.26** |
| Leave-one-storm-out | — | 1.77–1.99 (no single storm drives it) |
| Observed storm multipliers | 1.87 (median) | 1.29–2.77 (min–max) |
| Phase 4 inference model (comparison) | 1.82 | 1.48–2.24 |

**Check against reality:**
- Only **5 of the 8** storm days fell inside the model's 95 % interval: 8 Feb and 10 Dec 2025 were lower, and 15 Jan 2026 (519 bus incidents) was higher.
- **Storms differ from each other more than ordinary days do.** Quote the all-sources range, and treat it as approximate.

**Aftermath:**
- The model shows IRR 1.10 for the 2 days after a storm, with a 95 % range on the extra incidents from about 0 to +35 per day.
- That's weaker than Phase 4 (1.20 [1.05–1.37]). The Phase 6 specification includes yesterday's count, which already carries part of the aftermath.

**Hypothetical arithmetic:** "if a winter had N heavy-snow weekdays" gives N × 162 [125–205] extra incidents. N is the user's assumption, not a forecast.

## 2. Heat and bus HVAC incidents (Observed only)
### 2.1 Temperature bands, reconciled to all 669 days (bands are [lower, upper))
| Daily max (°C) | Days | 2025 | 2026 | HVAC incidents | Mean/day | Median | Max |
|---|---|---|---|---|---|---|---|
| < 20 | 384 | 222 | 162 | 1,100 | 2.9 | 2 | 33 |
| 20–25 | 122 | 62 | 60 | 100 | 0.8 | 0 | 4 |
| 25–28 | 86 | 38 | 48 | 177 | 2.1 | 2 | 10 |
| 28–30 | 40 | 19 | 21 | 138 | 3.4 | 3 | 13 |
| 30–32 | 17 | 10 | 7 | 155 | 9.1 | 8 | 24 |
| 32–34 | 10 | 9 | 1 | 131 | 13.1 | 12.5 | 33 |
| ≥ 34 | 10 | 5 | 5 | 437 | 43.7 | 44 | 90 |
| Missing temperature | 0 | | | 0 | | | |
| **Total** | **669** | 365 | 304 | **2,238** | 3.3 | 2 | 90 |

- **Correction:** the design proposal's table mixed bounds and left out 28–30, so its rows summed to 667 days. The 32 °C reference covers **20 days** (10 + 10), only 6 of them in 2026.
- **Why "< 20" is higher than "20–25":** the < 20 band includes winter, when HVAC incidents are mostly heating faults.

### 2.2 Model test against the pre-declared rules → fallback to observed only
| Rule | Result | Evidence |
|---|---|---|
| F1: first spell improves fit | Pass | LR p ≈ 3 × 10⁻⁹, ΔAIC −33.5; pooled IRR 6.8 [3.3–14.0] |
| F2: same direction in each year | Pass | IRR 6.2 (2025), 7.8 (2026) |
| F3: better out-of-year on hot days, both directions | **Fail** | 2025 → 2026: MAE 19.0 vs 8.6 (temperature only). Predicted 81 incidents per day on 2026's first spell; actual 33. |
| T1: consistent temperature slope | Pass | IRR per °C 1.21 (2025), 1.15 (2026), CIs overlap |
| T2: beats naive baseline, both directions | **Fail** | 2026 → 2025: MAE 15.6 vs naive 14.2 |
| T3: 80 % interval coverage ≥ 70 %, both directions | **Fail** | 2026 → 2025 coverage 54 % |

**Interpretation:**
- **The first ≥ 32 °C spell of each summer had far more HVAC incidents than temperature alone suggests,** and it did so in both years. That *direction* is consistent.
- **Its size isn't stable:** 82 per day in 2025 vs 33 per day in 2026.
- **Temperature alone also didn't predict the other year reliably.**
- **So, under the agreed rule, the heat scenario reports observed data only:** the band table, the scatter, and the real days within ±1 °C of a chosen temperature.
- **No "expected HVAC incidents at X °C" number is published.**

**What the data shows (Observed):**
- HVAC incidents climb steeply above 30 °C.
- **At the same temperature, counts differ hugely:** at 34.7 °C, there were 90 on 24 June 2025 (first spell) and 6 on 12 August 2025.

**Hypothesis (not tested):**
- The pattern is consistent with air-conditioning faults surfacing at the first heat and being repaired afterwards, or with a change in reporting.
- Maintenance records (pre-summer A/C checks, repair dates) would tell these apart.

## 3. Route-level disruption
- **Frequency (Model estimate):** 30-day ranges from a 7-day block bootstrap of real days, for 199 routes:
  - bus: 133 reliable, 50 provisional
  - streetcar: 11 reliable, 5 provisional
- **Severity (Observed):** the Phase 7 profile. Extreme delay is not projected.
- **Examples:**
  - **52 Lawrence West:** a typical 30 days has 112 incidents [84–143 at 95 %], of which about 2 are long.
  - **109 Ranee:** 13 incidents [7–21], of which about 5 are long. Its > 30 min rate is 39 % [34–45 %].
  - These are two different kinds of vulnerability, as in Phase 7.

**Backtest (ranges built from 2025, tested on 2026 30-day windows):**

| Mode | 80 % range covered | 95 % range covered | Below range | Above range |
|---|---|---|---|---|
| Bus (133 routes) | 64 % | 82 % | 23 % | 13 % |
| Streetcar (11 routes) | 54 % | 74 % | 31 % | 15 % |

- **The ranges are too narrow for a new year.** Route *rankings* are stable (Phase 7), but route *levels* shift: service changes, new routes (27 Jane South), and network drift (bus incidents went from 160 to 151 per day).
- **How to use the route ranges:**
  - Treat the 95 % range as roughly an 80 % range for a future period.
  - Read them as "a typical 30 days if 2025–26 conditions continue".
  - The dashboard must show this caveat beside every route range.

## 4. Diversion delay-minute burden (Observed)
| Mode | Diversion records | % of records | Diversion minutes | % of delay-minutes | Median | P90 |
|---|---|---|---|---|---|---|
| Bus | 8,246 | 7.3 % | 1,007,428 | **41.5 %** | 65 min | 317 min |
| Streetcar | 2,865 | 11.1 % | 129,115 | **28.5 %** | 25 min | 91 min |

- **Reporting comparison (bus):** separating diversions changes the presentation, not the amount of disruption:
  - mean delay: 21.6 → 13.6 min
  - severe (≥ 30) share: 11.2 % → 6.3 %
  - P90: 30 → 25 min
- **Bus diversions are spread out:** 223 routes; the largest holds 2.7 % of bus diversion minutes. On several routes diversions are over half of logged minutes (29 Dufferin 54 %, 63 Ossington 59 %).
- **Streetcar diversions are concentrated:** 504 King (21 %) and 501 Queen (17 %).

## 5. Operational considerations (hypotheses, not tested interventions)
1. **Winter:**
   - Plan storm-day incident-response capacity for the upper part of the range, since record storms exceeded the model.
   - Re-estimate the snow effect after each winter.
2. **Summer:** the data can't produce a reliable heat forecast. **Check maintenance records** for whether pre-summer A/C inspection relates to the first-spell spike.
3. **Routes:** use route ranges as a *monitoring signal* (a route running outside its usual range), not as targets.
4. **Diversions:**
   - Report diversion minutes as a separate line in route reviews.
   - Record whether each diversion is planned or emergency.

## 6. Limitations
- **Few events:** 8 heavy-snow days, 20 days ≥ 32 °C, and two summers and two winters.
- **Weather is a perfect-forecast stand-in.**
- **Conditions are assumed to continue,** but the route backtest shows that levels do shift.
- **No ridership or trip data,** so nothing is per passenger.
- **Bus severity is affected by the "30" recording convention** (Phase 7).
- **Diversion minutes measure the duration of the diversion, not passenger delay.**
