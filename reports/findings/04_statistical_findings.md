# Statistical Findings (Phase 4)

- **Analysis:** `notebooks/04_statistical_analysis.ipynb`. Code: `src/analytics/stats_tests.py` (unit-tested).
- **Figures:** `reports/figures/04_*.png`
- **Data:** 188,939 TTC incidents (2025-01-01 → 2026-10-31); 669 days of Pearson weather

## How to read this report
- **Effect sizes decide importance; p-values don't.** With more than 100,000 incidents, trivial differences reach p < 0.001.
- Every key estimate has a **95 % confidence interval**.
- **Multiple comparisons** are Holm-corrected.
- **Non-independence** of incidents is handled with day-cluster bootstrapping (severity) and autocorrelation-robust (HAC) standard errors (daily models).
- **All results are associations** from observational data, not proven causes.
- **Verdicts:** *Supported*, *Not supported*, or *Insufficient evidence*.

---

## 1. Delay severity by mode (H1): **Supported, but only subway vs surface matters**
- **Method:** Kruskal–Wallis, with Mann–Whitney pairwise tests (Holm). Effect size: Cliff's δ, with day-cluster bootstrap CIs. 124,893 incidents with delay > 0, excluding diversions.

| Comparison | Medians (min) | Cliff's δ [95 % CI] | Magnitude |
|---|---|---|---|
| Bus vs subway | 12 vs 5 | +0.75 [0.74, 0.75] | **Large** |
| Streetcar vs subway | 10 vs 5 | +0.70 [0.69, 0.71] | **Large** |
| Bus vs streetcar | 12 vs 10 | +0.12 [0.10, 0.13] | Negligible (yet p < 0.001) |

- **Severe rate** (≥ 30 min, excl. diversions): bus 6.3 % [6.2–6.5], **streetcar 9.7 % [9.3–10.1]**, subway 0.7 % [0.7–0.8].
- **Business meaning:** subway incidents are reliably short. Bus and streetcar *typical* incidents are practically the same length, but the streetcar has more severe ones.

## 2. Severity by cause family (H2): **Supported for streetcar only**
| Mode | ε² (variance in delay ranks explained) | Notable pairs |
|---|---|---|
| Bus | **0.003**: negligible, though p ≈ 10⁻⁵² | None non-negligible |
| Streetcar | 0.030 | **Plant & infrastructure** median 22 vs 10 min; δ = 0.57 vs equipment (large), 0.34–0.40 vs others (medium) |
| Subway | 0.020 | Security slightly longer (δ 0.18–0.23, small) |

- Streetcar severe rates: **Plant & infrastructure 22.1 % [18.9–25.6]**, Transportation & operator 18.4 % [17.1–19.7], vs 5–9 % for the other families.
- **Business meaning:**
  - Bus cause categories don't predict how long a delay lasts. Reducing *frequency* matters more there.
  - On the streetcar network, track, switch and overhead failures are the long-delay risk: rare (2.5 % of incidents) but costly.
- **Recommendation (to evaluate):** prioritise streetcar infrastructure reliability for severe-delay reduction. ROI needs cost data.

## 3. Weather and daily incidents (H5–H7): the heavy-snow investigation
- **Model:** negative binomial regression of daily incidents per mode.
- **Predictors:** snow bands (light / moderate / heavy ≥ 10 cm), extreme cold (mean < −10 °C), heavy rain (≥ 15 mm).
- **Controls:** month fixed effects, weekday, holiday, linear trend. HAC (lag 7) standard errors.
- **Why negative binomial:**
  - Poisson dispersion was 2.7–6.6 (should be about 1).
  - NB AIC was lower in all modes.
- **Diagnostics:**
  - Residual autocorrelation is strong (lag-1 ≈ 0.35–0.40; Ljung–Box p < 0.001), which is why HAC errors are used.
  - The largest bus misses are **heat-wave days (22 and 24 June 2025)**: heat is a candidate omitted variable.
  - There are post-storm misses as well.

### 3.1 Baseline estimates (IRR = multiplicative change in daily incidents)
| Term | Bus | Streetcar | Subway |
|---|---|---|---|
| Heavy snow (≥ 10 cm, 8 days) | **1.82 [1.48–2.24]** | 1.34 [1.01–1.78] | **1.42 [1.17–1.72]** |
| Extreme cold (< −10 °C, 26 days) | **1.34 [1.14–1.57]** | 1.36 [1.03–1.79] | 1.18 [1.05–1.34] |
| Heavy rain (≥ 15 mm, 29 days) | 1.15 [1.09–1.21] | 1.13 [1.06–1.20] | 1.10 [1.01–1.19] |

Heavy snow and extreme cold coincide on only **2 days**, which is what allows their effects to be estimated separately.

### 3.2 Sensitivity of the heavy-snow effect
| Specification | Bus | Streetcar | Subway |
|---|---|---|---|
| S1 baseline | 1.82 [1.48–2.24] | 1.34 [1.01–1.78] | 1.42 [1.17–1.72] |
| S2 + storm aftermath | 1.82 [1.47–2.26] | 1.34 [1.01–1.77] | 1.41 [1.17–1.70] |
| S3 year-month fixed effects | 1.71 [1.42–2.04] | **1.15 [0.89–1.48]** | 1.33 [1.12–1.58] |
| S4 drop worst day | 1.69 [1.39–2.05] | 1.34 [0.98–1.85] | 1.43 [1.15–1.79] |
| S5 drop 10 worst network days* | 1.27 [1.12–1.43] | **0.84 [0.61–1.15]** | **1.08 [0.98–1.20]** |
| S6a winter 2024/25 only | 1.65 [1.27–2.13] | 1.39 [0.90–2.15] | 1.57 [1.15–2.15] |
| S6b winter 2025/26 only | 1.99 [1.50–2.65] | 1.29 [0.90–1.86] | 1.27 [1.01–1.60] |
| S7 non-weather-coded incidents | 1.44 [1.22–1.69] | 1.24 [0.95–1.61] | 1.20 [1.02–1.41] |
| S8 severe incidents | 1.86 [1.33–2.60] | **2.12 [1.44–3.14]** | 3.23 [1.52–6.85] |
| S9 ≥ 5 cm / ≥ 15 cm | 1.41 → 2.44 | 1.21 → 1.88 | 1.24 → 1.79 |

\*S5 removes days *because* they had many incidents (selection on the outcome). That biases estimates towards zero, so it's a deliberately harsh test.

### 3.3 Verdicts
- **Bus, heavy snow: supported, with strong and robust evidence.**
  - About +80 % incidents vs a comparable day in the same month.
  - Replicates in **both winters**.
  - **Dose-response** (≥ 5 → ≥ 10 → ≥ 15 cm: ×1.41 → ×1.82 → ×2.44).
  - Survives the harsh S5 test.
  - Raises **non-weather-coded** incidents too (×1.44), so it isn't just relabelling.
  - **In practice:** about **+120 incidents** on a January weekday (143 → 261; 95 % range about 70–180).
- **Subway, heavy snow: moderate evidence.** Robust in most specifications and both winters, but driven by the most extreme storms (S5: 1.08 [0.98–1.20]). About +30 incidents per storm weekday.
- **Streetcar, heavy snow (counts): insufficient evidence.** Not robust to year-month fixed effects or S5. *However*, severe streetcar incidents double (2.12 [1.44–3.14]). *Hypothesis:* storms make streetcar incidents longer rather than more frequent.
- **Extreme cold: an independent association for bus** (1.21–1.34 across all specifications, including with storm aftermath controlled). Mostly robust for streetcar. For subway it exists only for weather-coded incidents (non-weather 1.05 [0.98–1.13]).
- **Storm aftermath:** +20 % bus incidents (1.20 [1.05–1.37]) in the two days after ≥ 10 cm of snow.
- **Rain: a small association** (+10–15 % on heavy-rain days). Operationally minor.
- **Limitations:**
  - 8 heavy-snow days.
  - One weather station for the whole city.
  - No service-volume data. If storms reduce service, per-trip effects are understated.
  - The model can't separate snow from co-occurring factors (visibility, traffic, staff absence).

### 3.4 Recommendation (to evaluate)
A winter readiness protocol **triggered by forecasts of ≥ 10 cm snow or mean temperature < −10 °C**, and **extended two days after** heavy snowfall. These thresholds rest on 8 and 26 events respectively, so they should be revisited as more winters of data accumulate.

## 4. Calendar effects (H4, H8), adjusted for weather and month
- **Bus:**
  - Tuesday–Friday +9 to +16 % vs Monday.
  - **Sunday −26 %** (0.74 [0.70–0.77]).
  - **Holidays −35 %** (0.65 [0.58–0.73]).
- **Subway:** Saturday −18 %, Sunday −28 %, holidays −31 %.
- **Streetcar:**
  - **Friday +8 % and Saturday +12 %** (1.12 [1.04–1.21]).
  - **No holiday effect** (0.92 [0.81–1.04]).
- **Business meaning:** bus and subway patterns mostly mirror service levels. Streetcar disruption doesn't follow the commuter cycle, which is consistent with street-environment causes (a hypothesis).

## 5. Overnight severity and service gaps
- **Association: supported.**
  - Bus overnight (01:00–05:59) severe rate **18.1 % [17.3–18.9]** vs 5.1–7.4 % in other periods.
  - Logistic regression with route-clustered SEs: **OR 2.61 [2.00–3.40]** after adjusting for cause family, route type and day type.
  - Elevated within *every* cause family.
- **Does a longer service gap explain it? Insufficient evidence.**
  - **Data-quality finding:** for **83.5 % of bus incidents, `Min Gap` = exactly 2 × `Min Delay`** (streetcar 60 %, subway 28 %). The gap is mostly *derived from* the delay, so it can't independently explain delay. Doing so would be circular.
  - **Exploratory** check on the 16 % of bus records with a non-formula gap: implied overnight headway is *not* longer (median 7 vs 10–13 min), and adjusting for it barely changes the overnight effect (OR 1.96 → 1.85). This doesn't support the gap hypothesis, but the subset is too selective to reject it.
- **Business meaning:** overnight incidents are reliably more severe. Why remains unknown.
- **Recommendations:**
  - Record service gaps independently (e.g. from vehicle-location data).
  - Evaluate overnight incident response and recovery times.
- **Correction to earlier work:** Phase 1 described the strong gap–delay correlation as consistent with genuine records. It's largely **mechanical**. The notebook and data dictionary have been updated.

## 6. Peak vs off-peak severity (H3): **Not supported**
Peak incidents are slightly *shorter* (Cliff's δ −0.11 to −0.17: negligible to small). Severe delays concentrate overnight, not in peaks.

---

## Summary
| # | Hypothesis | Verdict | Key estimate | Operational importance |
|---|---|---|---|---|
| H1 | Severity differs by mode | Supported (subway vs surface) | δ ≈ 0.75 | High |
| H2 | Severity differs by cause | Supported for streetcar only | Streetcar infrastructure δ ≈ 0.57 | High (streetcar); none (bus) |
| H3 | Peak more severe | Not supported | δ ≈ −0.1 | Low |
| H4 | Weekday/weekend | Supported (bus, subway); streetcar distinct | Bus Sun IRR 0.74 | Reflects service |
| H5 | Heavy snow | **Bus strong; subway moderate; streetcar counts insufficient** | Bus IRR 1.82 [1.48–2.24] | **High** |
| H6 | Rain | Small association | IRR 1.10–1.15 | Low–moderate |
| H7 | Extreme cold (separate from snow) | Supported (bus); partial (others) | Bus IRR 1.34 [1.14–1.57] | Moderate |
| H8 | Holidays | Supported (bus, subway); not streetcar | Bus IRR 0.65 | Reflects service |
| — | Overnight more severe | Supported | OR 2.61 [2.00–3.40] | High for night riders |
| — | Gaps explain overnight severity | **Insufficient evidence** | — | Data recommendation |

## Data-quality findings from Phase 4
1. `Min Gap` is formula-derived (2 × delay) for most bus records.
2. Heat-wave days are under-predicted, so heat should be considered for Phase 6.
