# Revised Roadmap (TTC-based)

**Status:** this was my plan after switching to the TTC data (1 Dec 2026). I kept it as written. The finished project follows it with two main changes: the route "vulnerability index" became two separate measures (frequency and severity) with no weighted score, and the scenario explorer labels every number as observed, modelled or hypothetical. See `docs/PROJECT_PROGRESS.md`.
**Principle:** the original vision stays the same. Each feature is adapted to what an **incident log + daily citywide weather** can honestly support.

## Revised analytical questions
| Original question | Revised, answerable version |
|---|---|
| How reliable is the network? | How many disruptions occur, how many minutes do they cost, and how severe are they, by mode and over time? |
| Which routes have the highest delays? | Which lines have the most frequent and most severe incidents? (Counts carry a service-volume caveat; severity doesn't.) |
| Worst times of day? | When do incidents occur, and when are they most severe (hour × weekday × mode)? |
| Is weather associated with delays? | On days with more rain or snow, or extreme temperatures, are there more incidents and more lost minutes, after controlling for weekday and season? |
| Do events and holidays matter? | How do statutory holidays differ? What share of delay comes from parade, police or security causes? |
| Which routes are vulnerable? | A transparent Line Vulnerability Index (frequency, severity, variability, trend), with a sensitivity analysis on its weights |
| Can history flag high-risk conditions? | Can calendar + weather forecast **daily** incident volume better than a naive baseline? (Tested, not assumed.) |
| *(new)* Why do delays happen? | Cause-family breakdown: which causes are controllable (equipment, operator) and which are external (security, medical, weather)? |

## KPIs (incident-based)
| KPI | Definition |
|---|---|
| Incident count | Number of logged incidents, and incidents per day |
| Delay-minutes lost | Sum of `Min Delay` |
| Median and P90 delay per incident | Typical and bad-case severity. Robust to the extreme tail. |
| Severe-incident rate | % of incidents ≥ X min. X is configurable; I'll pick it from the distribution in Phase 2. |
| Zero-delay incident share | % of logged incidents with 0 min delay |
| Median service gap | Median `Min Gap`: the wait riders experience |
| Cause-family share | % of incidents and % of minutes by E / M / P / S / T |

**Dropped:** on-time performance %, because the data has no on-time trips to count.

## Phases
| # | Phase | Main outputs | Change from the original |
|---|---|---|---|
| 1 | Data understanding | Full-file assessment, data dictionary, cause-code taxonomy check, business problem, hypotheses | Same |
| 2 | Cleaning & preparation | Unified 3-mode incident table, line mapping, code families, encoding fixes, time features, daily weather + holiday calendar, a date×mode daily table | Adds a weather/holiday join at daily grain |
| 3 | EDA | Mode comparison, line rankings, hour×weekday heatmaps, cause breakdowns, monthly trends, weather vs daily incidents | Station analysis mostly limited to the subway |
| 4 | Statistics | Kruskal–Wallis / Mann–Whitney with effect sizes, bootstrap CIs, **count regression** (Poisson / negative binomial) of daily incidents on weather + calendar | Count models replace per-trip tests |
| 5 | SQL Server | Star schema: `fact_incident`, `dim_date` (with weather and holiday), `dim_line`, `dim_cause`, `dim_mode`. Views; CTE / window-function KPI queries. | Proper dimensional model (the real data has real dimensions) |
| 6 | Modelling | Daily incident-volume forecast: naive baseline → GLM → tree ensemble. **Chronological split** (train 2025, test 2026). | Daily grain, not per-trip. Kept only if it beats the baseline. |
| 7 | Line Vulnerability Index | Min-max components, documented weights, a minimum-incident threshold, and rank stability under alternative weights | Adds sensitivity analysis |
| 8 | Scenario explorer | "A January Monday with 15 cm snow": similar historical days + model estimate with a prediction interval, clearly labelled | Uses historical analogue days |
| 9 | Streamlit app | 6 sections as briefed. "Weather & Events" becomes "Weather & External Causes". | Minor |
| 10 | Portfolio | README, executive summary, Kaggle rejection case study | Adds the case study |

## Scope decisions
1. **Study period:**
   - 2025-01 to 2026-10 only (recommended: one schema, documented codes, 22 months, ~189k incidents)
   - or also the 2014–2024 history (more seasons, but schema and code changes, plus COVID distortion)
2. **Exposure normalisation:** incident-only KPIs for now (recommended), with TTC GTFS service volumes as a possible later improvement.

## Technical challenges
- **Cleaning free text:** bus and streetcar "stations" have thousands of variants. I avoid station-level analysis for those modes rather than fuzzy-matching thousands of names.
- **Line labels:** subway-file line variants, and bus routes appearing in the subway file.
- **Ecological inference:** citywide daily weather can't be attributed to individual incidents. Every weather finding will be described at day level.
- **Confounding:** snow is seasonal, so weather effects must control for month and weekday.
- **Multiple testing:** many groups and many tests. I'll report effect sizes and use corrections where needed.
- **Data refresh:** data is published monthly. I'll pin a snapshot date (data to 2026-10-31) for reproducibility.
- **Encoding:** mojibake in code descriptions.
- **SQL Server Express:** 10 GB limit, which isn't a problem at ~190k rows.
