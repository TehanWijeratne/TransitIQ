# Development log

This is the record of how I built TransitIQ: what I did in each phase, what I found, and the decisions I made along the way. The project is complete. All ten phases are done and the 95 tests pass.

## Phase 0: the Kaggle dataset (1 Dec 2026)
I started with the Kaggle "Public Transport Delays with Weather & Events" dataset (2,000 trips, 24 columns). Before using it I ran a full assessment (`docs/00_initial_dataset_assessment.md`):
- Only 22 days of data at a fixed 15-minute cadence.
- Near-uniform distributions everywhere; `season`, `holiday` and `peak_hour` contradicted the timestamps; departure and arrival delays were uncorrelated.
- `delayed` was exactly `arrival_delay > 5`, so it leaked the target.
- No feature was associated with delay, and every model did worse than predicting the mean.

I concluded it was synthetic and switched to the real TTC delay data. I kept the assessment as a case study.

## Phase 1: understanding the TTC data (1 Dec 2026)
- Researched the three TTC datasets on Toronto Open Data and the ECCC daily weather for Toronto Pearson (`docs/01_ttc_data_assessment.md`). Chose January 2025 to October 2026 as the study period.
- Wrote `src/data/download.py` (downloads the 8 files and records a manifest) and `src/data/load.py` (reads everything as text first and repairs double-encoded cause descriptions).
- Assessed the full files in `notebooks/01_dataset_assessment.ipynb`, and wrote `docs/data_dictionary.md` and `docs/03_business_requirements.md`.

What I found:
- 189,335 incidents, all 669 days present for every mode, and everything parsed.
- 393 exact duplicates (0.21 %).
- The raw `Day` column was wrong on all 235 rows of 26 April 2026.
- Delays are very right-skewed. 66 % of subway incidents have zero delay, and bus and streetcar delays are heaped on multiples of 5.
- 501 incidents of 8 hours or more, 86 % of them bus diversions.
- 4–7 % of incidents use cause codes missing from the code lists.
- The weather join made sense: incidents coded as weather-related averaged 23.9 a day on snow days and 1.2 on other days.

Because the data is an incident log with no on-time trips, I defined incident-based KPIs instead of on-time performance.

## Phase 2: cleaning (1 Dec 2026)
- Put every threshold in `src/config.py` with the reasoning next to it.
- Built the pipeline in `src/data/clean.py`: incidents, a calendar with Ontario holidays, daily weather, and a date × mode table that keeps days with zero incidents.
- 29 tests in `tests/test_clean.py`; the record of every step is in `docs/cleaning_log.md`.

Results:
- 189,335 → 188,939 incidents (393 exact and 3 near-duplicates removed).
- About 1,280 subway location labels → 77 stations.
- Diversions: 7.3 % of bus incidents but 41.5 % of bus delay-minutes (streetcar 11.1 % and 28.5 %). I kept and flagged them, and report the main figures both ways.
- I set the severe-delay threshold at 30 minutes, the bus 90th percentile. The sensitivity check in notebook 02 showed route rankings are stable from 15 to 30 minutes but change between 30 and 45, so moderate and very long delays affect different routes.

## Phase 3: exploratory analysis (1 Dec 2026)
- `src/analytics/kpis.py` and `notebooks/03_exploratory_analysis.ipynb`, with findings in `reports/findings/03_eda_findings.md`.
- Each section answers three things: what the data shows, why it matters, and what could be done about it (always labelled as a hypothesis).

Highlights:
- Heavy snow (10 cm+) behaves like a threshold.
- The routes with the most incidents aren't the routes with the longest ones (ρ = −0.34).
- A default "30" entry distorts some route severity figures.
- The subway 22:00 spike is a logging artefact.
- Interchange stations are dominated by security incidents, and terminals by passenger and medical incidents.

## Phase 4: statistics (2 Dec 2026)
- `src/analytics/stats_tests.py` (Kruskal–Wallis with ε², Mann–Whitney with Holm correction, Cliff's δ, Wilson intervals, IRR tables) and `notebooks/04_statistical_analysis.ipynb`.
- Findings in `reports/findings/04_statistical_findings.md`.

Results:
- **Heavy snow, buses:** IRR 1.82 [1.48–2.24]. It replicated in both winters, grew with snowfall (1.41 → 1.82 → 2.44) and survived dropping the ten worst days (1.27).
- **Heavy snow, other modes:** moderate evidence for the subway; not robust for streetcar counts, although severe streetcar incidents doubled.
- **Extreme cold and aftermath:** extreme cold has its own association for buses (1.34). The two days after a storm show about +20 %.
- **Overnight bus severity:** odds ratio 2.61 [2.00–3.40]. I wanted to test whether longer gaps between buses explain it, but `Min Gap` turned out to be 2 × the delay for 83.5 % of bus records, so it can't be tested. I corrected notebook 01 and the data dictionary, which had described the gap field as a useful check.
- **Mode and cause:** subway vs surface is a large difference; bus vs streetcar is negligible. Cause only matters for streetcar severity (infrastructure, δ 0.57).
- **Heat:** the heat-wave days of June 2025 were the biggest misses, so I flagged heat for Phase 6.

## Phase 5: SQL Server (2 Dec 2026)
- **Database:** I used my local SQL Server 2022 Express instance with Windows Authentication. The code connects to `.\SQLEXPRESS` by default, or to another instance through `TRANSITIQ_SQL_SERVER`.
- **Schema:**
  - 2 fact tables and 6 dimensions
  - 9 foreign keys, 23 check constraints and 18 indexes
  - 9 KPI views and 10 analytical queries
- **Build and checks:** `python -m src.database.build` builds everything in about 25 seconds and can be re-run. `python -m src.database.validate` runs 46 checks against the Parquet files, and all pass.
- **Design notes:** in `docs/database_design.md`.

## Phase 6: forecasting (2 Dec 2026)
- `src/modelling/` contains:
  - leakage-safe features, with a test
  - four baselines, Poisson and negative binomial GLMs, a random forest and gradient boosting
  - rolling-origin cross-validation on 2025
  - a selection rule fixed in advance, then one test on 2026
- Method in `docs/forecasting_methodology.md`, results in `reports/findings/06_forecasting_findings.md`.

Results on 2026:
- **Network:** MAE 27.9 against 34.6 for the best simple rule (−19 %).
- **Buses:** 24.1 against 28.4 (−15 %).
- **Streetcar:** only a marginal gain, so the simple rule was kept.
- **Subway:** no clear gain over the four-week rule.
- **Trees:** never beat the GLM.
- **Intervals:** well calibrated (80 % intervals covered 81–84 %).
- **Weather:** made no difference on average, but heavy-snow-day error dropped from 336 to 140.
- **Extreme cold:** over-forecast 2026, because the 2025 cold coincided with the February storm.

## Phase 7: route vulnerability (2 Dec 2026)
- `src/analytics/vulnerability.py`: route profiles with confidence intervals, data-sufficiency classes, and a two-dimensional classification. `notebooks/07_route_vulnerability.ipynb` and `reports/findings/07_route_vulnerability_findings.md`.
- **72.8 % of bus incidents of 30+ minutes are logged as exactly 30**, and the "30 or more" rate tracked those entries almost perfectly (ρ 0.95). So I measure route severity as "longer than 30 minutes" and flag routes dominated by "30". The network KPI stays at "30 or more".
- Frequency is stable between years (ρ 0.94 bus, 0.99 streetcar); extreme delays aren't (ρ 0.34).
- The pattern is an L-shape: frequent routes have short incidents, and severe routes are infrequent.
- I set the ranking minimum at 200 incidents, where a route's uncertainty is about the same size as the differences between routes. Repeating the analysis at 100 and 300 left 99 % of bus severity classes unchanged, so I kept 200.
- Bus route "999" is a placeholder, so I excluded it from rankings without changing the data.

## Phase 8: scenario explorer (2 Dec 2026)
- `src/scenarios/` reuses the Phase 4, 6 and 7 code; `python -m src.scenarios.build` writes the results with a fixed seed.
- Every output is labelled Observed, Model estimate or Hypothetical arithmetic. There are no intervention scenarios.
- Method in `docs/scenario_methodology.md`; findings in `reports/findings/08_scenario_findings.md`.

Results:
- **Snow:** +162 [125–205] bus incidents on a winter weekday. I separated three sources of uncertainty, and only 5 of the 8 storm days fell inside the 95 % interval.
- **Heat:**
  - I wrote the model rules before fitting.
  - The "first hot spell" effect was real in both summers, but its size didn't carry over between years, and temperature alone didn't validate either.
  - So the heat scenario shows observed days only.
  - While doing this I also fixed a temperature-band table that left out the 28–30 °C band.
- **Routes:** 30-day ranges from each route's own history. A 2025 → 2026 back-test showed the 80 % ranges caught only 64 % (bus) and 54 % (streetcar) of next-year months, so I present them as historical ranges.

## Phase 9: dashboard (2 Dec 2026)
- A six-page Streamlit app in `dashboard/`, reading the Parquet files and saved results. SQL Server is optional.
- **Diversions:** included in the headline figures by default, with a switch to exclude them. Each figure also shows the alternative.
- **Route labels:** routes are labelled Rankable, Provisional or Insufficient data. This describes how much data a route has, not how reliable it is.
- **Fixed results:** the date, mode and diversion filters never change model or scenario results; a test checks this.
- **Saved tables:** I added an export cell to notebook 04 so the dashboard can read its tables, and saved the storm-bootstrap draws in Phase 8. Every existing output stayed identical.
- **Tests:** 18 dashboard tests, including checks that every headline figure matches its source.
- **Fresh install:** I copied the repository, made a new environment, re-downloaded and cleaned the data, ran the tests and started the app. The cleaned tables were identical to mine.
- **Redesign:** I then restyled the dashboard to follow a reference layout I'd chosen: a top navigation bar, a filter bar, panels divided by thin lines, small charts in the figure cards, and clickable legends. Only `dashboard/` and the Streamlit theme changed.

## Phase 10: presentation (2 Dec 2026)
- Wrote the README and `reports/executive_summary.md`, captured screenshots of all six pages, and rewrote this log.
- Reviewed the wording across the dashboard, notebooks and documentation.
- Removed machine-specific details and cleaned up the repository.

## Decisions
| Decision | Reason |
|---|---|
| Raw data is never edited; all outputs go to `data/processed` | Anyone can rebuild everything from the original files |
| Rejected the Kaggle dataset; used TTC + ECCC data | The Kaggle data was synthetic with no signal (`docs/00`) |
| Study period January 2025 to October 2026 | One consistent file format and documented codes; earlier years change format and include the COVID period |
| Severe incident = delay of 30 minutes or more (network) | Bus 90th percentile; checked in notebook 02 |
| Diversions kept and flagged; figures reported both ways | 41.5 % of bus delay-minutes |
| Route severity = longer than 30 minutes; extreme = 60+ minutes | 72.8 % of bus 30+ incidents are logged as exactly 30 |
| Route ranking needs at least 200 incidents | Uncertainty about equal to the differences between routes; checked at 100 and 300 |
| Frequency and severity kept separate (no combined score) | Any weighting would be arbitrary and hide the type of problem |
| Forecast model chosen by a rule fixed before seeing 2026 | Avoids picking the model that happens to look best on the test year |
| Scenarios labelled Observed / Model estimate / Hypothetical arithmetic | Makes clear how far each number can be trusted |
| Heat scenario shows observed data only | The heat models failed the cross-year rules I set in advance |
| Route ranges presented as historical, with the back-test shown | Next-year coverage was 64 % for an 80 % range |
| Dashboard includes diversions by default, with a switch | Matches the raw totals; the switch changes what's counted, not the disruption |
| Dashboard reads Parquet; SQL Server optional | It runs anywhere Python runs |

## Things still open
- I couldn't open the Toronto Open Data licence page when I checked, so the exact attribution wording is worth confirming.
- The forecasts and the snow and heat estimates should be re-checked as more winters and summers are added.
