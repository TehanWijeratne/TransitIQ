# Business Problem, Objectives, KPIs & Hypotheses

## 1. Business problem
Toronto's transit network (TTC) logged **189,335 delay incidents** in 22 months across buses, streetcars and the subway: roughly **280 per day**.

Each incident delays riders. Transit managers have limited budgets for maintenance, staffing, security and winter readiness, so it helps to know **where, when and under what conditions disruption concentrates**.

In TransitIQ I use the TTC's incident log to answer:
- *What* disrupts service
- *Where* disruption concentrates
- *When* disruption occurs
- *How severe* it is
- *How it relates to weather and the calendar*

It clearly separates observed patterns, statistical associations and model estimates.

## 2. Stakeholders and decisions supported
| Stakeholder | Decision | TransitIQ output |
|---|---|---|
| Service planning | Which routes need attention or extra resilience | Route frequency and severity profiles (I planned a single index at first, then kept the two measures separate) |
| Fleet / maintenance | Which equipment failures cost the most minutes | Cause-family and cause-code breakdowns (E family) |
| Operations / staffing | When crew shortages bite | "No operator available" incidents by time and mode |
| Security / customer safety | Where security and medical incidents concentrate | S- and M-family analysis by line, station and hour |
| Winter readiness | How much snow and cold raise disruption | Weather–incident association, controlling for season |

## 3. Analytical objectives
1. **Measure** network disruption with consistent, incident-based KPIs by mode, line, time and cause.
2. **Diagnose** which causes account for the most incidents and the most delay-minutes, and which are controllable.
3. **Profile** temporal patterns: hour × weekday, weekday vs weekend, holidays, month.
4. **Test** whether weather conditions are associated with daily incident volume and severity, controlling for calendar effects.
5. **Profile** routes on frequency and severity separately, with a sensitivity check on the minimum number of incidents.
6. **Evaluate** whether calendar + weather can forecast daily incident volume better than a naive baseline.
7. **Deliver** a Streamlit application and a SQL Server analytical database that make these results explorable.

## 4. KPIs
All KPIs are **incident-based**. The data has no on-time trips, so on-time performance can't be computed.

| KPI | Definition | Why it matters |
|---|---|---|
| Incident count / incidents per day | Logged incidents | Frequency of disruption |
| Delay-minutes | Σ `Min Delay` | Total vehicle-delay burden. Reported **with and without** long diversions. |
| Median delay per incident | Median `Min Delay` (non-zero delays) | Typical severity. Robust to the extreme tail. |
| P90 delay | 90th percentile `Min Delay` (non-zero delays) | Bad-case severity |
| Severe-incident rate | % of incidents with delay ≥ threshold. Threshold set in Phase 2 with a sensitivity check, because of rounding at 10/15/30. | Share of disruptive events |
| Zero-delay share | % of incidents with 0 min delay | Incidents that were logged but absorbed |
| Median service gap | Median `Min Gap` | Rider-experienced wait |
| Cause-family share | % of incidents and of minutes by E / M / P / S / T | Where to intervene |

**Caveat:** counts depend on how much service runs (exposure). Severity KPIs don't.

## 5. Research questions and hypotheses
Each hypothesis is stated in testable form. The tests are chosen in Phase 4 after checking their assumptions. **H0** is the null hypothesis (no difference or association); **H1** is the alternative I'm testing for.

| # | Question | H0 | H1 | Planned method |
|---|---|---|---|---|
| H1 | Does severity differ by mode? | Median non-zero delay is the same across bus, streetcar and subway | At least one mode differs | Kruskal–Wallis + effect size (ε²), pairwise Mann–Whitney with correction |
| H2 | Do causes differ in severity? | Delay distribution is the same across cause families | Families differ | Kruskal–Wallis + effect size |
| H3 | Is disruption higher in peak periods? | Incidents per hour (and severity) are equal in peak and off-peak hours | Peak differs | Rate comparison; Mann–Whitney for severity. Exposure caveat applies. |
| H4 | Weekday vs weekend | Daily incident counts are equal on weekdays and weekends | They differ | Mann–Whitney / count regression |
| H5 | Snowfall | Daily incidents don't increase with snowfall, controlling for month and weekday | Incidents increase with snowfall | Negative binomial regression |
| H6 | Rain / precipitation | As for H5, with precipitation | | Negative binomial regression |
| H7 | Temperature extremes | Very cold or very hot days have the same incident levels as moderate days | They differ | Regression with temperature bands |
| H8 | Holidays | Holiday incident levels equal comparable non-holiday days | They differ | Count regression with holiday indicator |
| H9 | Predictability | A calendar + weather model doesn't beat a seasonal-naive forecast of daily incidents | The model beats the baseline | Chronological train (2025) / test (2026). MAE, RMSE. |

**Principles:**
- Report **effect sizes and confidence intervals**, not just p-values. With about 190k rows, tiny differences become "significant".
- Correct for multiple testing where many comparisons are made.
- Describe associations as associations; this observational data can't establish causation.

## 6. Scope
- **In scope:** TTC bus, streetcar and subway incidents from 2025-01-01 to 2026-10-31; Pearson daily weather; Ontario statutory holidays.
- **Out of scope (for now):** pre-2025 history, GTFS-based exposure normalisation, an external events calendar, and station-level analysis for bus and streetcar.
