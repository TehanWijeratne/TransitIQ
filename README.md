# TransitIQ: Toronto transit delay analysis

TransitIQ is an end-to-end data science project built on the City of Toronto's open TTC delay data. I took 22 months of real bus, streetcar and subway incident records (January 2025 to October 2026), joined them with daily weather, and worked through cleaning, exploratory analysis, statistical testing, a SQL Server database, forecasting, route-level analysis, a scenario explorer and a Streamlit dashboard.

The question behind it is simple: **when, where and under what conditions does the TTC log the most disruption, and how severe is it?** I wanted to answer that honestly, which meant being clear about what this kind of data can and can't support.

![Executive Overview page](reports/screenshots/01_overview.png)

## Contents
1. [The problem](#the-problem)
2. [Objectives and scope](#objectives-and-scope)
3. [Data](#data)
4. [Why I didn't use the original Kaggle dataset](#why-i-didnt-use-the-original-kaggle-dataset)
5. [Tools](#tools)
6. [How the project fits together](#how-the-project-fits-together)
7. [Cleaning](#cleaning)
8. [Exploratory analysis](#exploratory-analysis)
9. [Statistical analysis](#statistical-analysis)
10. [Forecasting](#forecasting)
11. [Route vulnerability](#route-vulnerability)
12. [Scenario Explorer](#scenario-explorer)
13. [SQL Server database](#sql-server-database)
14. [Dashboard](#dashboard)
15. [Setup](#setup)
16. [Reproducing the results](#reproducing-the-results)
17. [Limitations and assumptions](#limitations-and-assumptions)
18. [What I learned](#what-i-learned)
19. [Future improvements](#future-improvements)
20. [Sources and acknowledgements](#sources-and-acknowledgements)

## The problem
Delays are part of running any transit network, but they aren't all the same. A two-minute hold at a subway station and a two-hour bus diversion are both "incidents" in the TTC log. Some routes log incidents almost every day; others log very few, but those few last a long time. Weather, time of day and the cause of an incident all seem to matter.

A transit operator needs to know which of these patterns are real and stable, and which are noise or recording quirks, before using them to plan anything.

## Objectives and scope
- Build a clean, documented dataset from the raw TTC files and daily weather.
- Describe how often incidents happen and how severe they are, by mode, route, station, cause, time and weather.
- Test which differences hold up statistically, with effect sizes and confidence intervals rather than p-values alone.
- Load the data into a proper star schema in SQL Server and write analytical SQL against it.
- Find out whether daily incident counts can be forecast better than simple rules.
- Profile routes on frequency and severity separately.
- Build a scenario explorer that only shows what the evidence supports.
- Present everything in a dashboard that labels every number as observed, modelled or hypothetical.

**Out of scope:** the data is an incident log. It has no ridership, no scheduled trips and no record of on-time trips, so I don't estimate on-time performance, passenger impact or risk per trip anywhere in the project.

## Data
| Source | What it contains | Period used |
|---|---|---|
| [TTC Bus Delay Data](https://open.toronto.ca/dataset/ttc-bus-delay-data/), [Streetcar](https://open.toronto.ca/dataset/ttc-streetcar-delay-data/) and [Subway](https://open.toronto.ca/dataset/ttc-subway-delay-data/) (City of Toronto Open Data) | One row per logged delay incident: date, time, route or station, cause code, delay and gap in minutes, direction, vehicle | 1 Jan 2025 to 31 Oct 2026 |
| TTC delay code descriptions (same datasets) | Cause code to description, for each mode | — |
| Daily climate data, Toronto Pearson (TORONTO INTL A, station 51459), Environment and Climate Change Canada | Daily max/min/mean temperature, rain, snow, precipitation, snow on the ground, gusts | 1 Jan 2025 to 31 Oct 2026 |

After cleaning: **188,939 incidents over 669 days**, about **282 incidents a day** across the network (bus 168, subway 76, streetcar 39). Field-level definitions are in [`docs/data_dictionary.md`](docs/data_dictionary.md).

## Why I didn't use the original Kaggle dataset
I started with a Kaggle dataset called "Public Transport Delays with Weather & Events" (2,000 trips). Before building anything on it, I checked it properly, and it didn't hold up:
- Temperature, humidity, wind, congestion and the category columns were all close to uniform, as if each column had been drawn at random.
- Departure delay and arrival delay were uncorrelated (r = −0.007), which doesn't happen with real trips.
- The `delayed` flag was just "arrival delay over 5 minutes", so using it next to the delay columns would be target leakage.
- A random forest predicting `delayed` reached 75 % accuracy, exactly what you get by always guessing "delayed".

I documented the checks in [`docs/00_initial_dataset_assessment.md`](docs/00_initial_dataset_assessment.md) and switched to the real TTC data. Notebook 01 is the equivalent first assessment of the TTC files. I kept the assessment because it was one of the most useful parts of the project: it taught me to check a dataset before trusting it.

## Tools
| Area | Tools |
|---|---|
| Language | Python 3.12 |
| Data | pandas, NumPy, PyArrow (Parquet) |
| Statistics and models | SciPy, statsmodels, scikit-learn |
| Charts | Matplotlib and seaborn (notebooks), Plotly (dashboard) |
| Database | SQL Server 2022 Express, T-SQL, pyodbc |
| Dashboard | Streamlit |
| Testing and notebooks | pytest, Jupyter |

## How the project fits together

```mermaid
flowchart LR
    A[Toronto Open Data<br/>+ ECCC weather] -->|src/data/download.py| B[data/raw]
    B -->|src/data/clean.py| C[data/processed<br/>Parquet]
    C --> D[Notebooks 01-08<br/>EDA, statistics,<br/>forecasting, routes,<br/>scenarios]
    C -->|src/database/build.py| E[(SQL Server<br/>star schema)]
    C --> F[src/modelling<br/>src/scenarios]
    D --> G[reports/metrics<br/>reports/findings]
    F --> G
    C --> H[Streamlit dashboard]
    G --> H
    E -. optional .-> H
```

The cleaned Parquet files are the single source for everything else. The analysis code lives in `src/` so the notebooks, tests and dashboard all use the same functions. The dashboard reads the Parquet files and the saved results in `reports/metrics/`, so it doesn't need SQL Server.

```
TransitIQ/
├── data/            raw downloads (not committed) and processed Parquet files
├── src/
│   ├── data/        download, loading and cleaning pipeline
│   ├── analytics/   KPIs, statistical tests, route profiles
│   ├── database/    SQL Server build, validation and query runner
│   ├── modelling/   forecasting features, models, training
│   └── scenarios/   Phase 8 scenario calculations
├── notebooks/       01 assessment, 02 cleaning, 03 EDA, 04 statistics,
│                    06 forecasting, 07 route vulnerability, 08 scenarios
├── sql/             schema, loading, views, analytical queries
├── dashboard/       app.py, views/ (six pages), components/
├── reports/         findings/, figures/, metrics/, screenshots/,
│                    executive_summary.md
├── docs/            assessments, data dictionary, cleaning log, design notes,
│                    methodology, development log
├── tests/           95 automated tests
└── models/          saved forecasting models (rebuilt by training, not committed)
```

There's no notebook 05 because the SQL Server work is all in `sql/` and `src/database/`.

## Cleaning
The pipeline in [`src/data/clean.py`](src/data/clean.py) turns the eight raw files into four tables. The full step-by-step record is in [`docs/cleaning_log.md`](docs/cleaning_log.md). The main steps:
- Stacked the three incident files into one table, read as text first so that nothing was silently converted.
- Removed 393 exact duplicates and 3 near-duplicates (the same incident logged with slightly different route text): 189,335 rows down to 188,939.
- Rebuilt the day of the week from the date, because the raw "Day" column was wrong on one date.
- Mapped routes to a numeric route ID and kept streetcar records to genuine streetcar routes.
- Standardised subway location text (typos, platform suffixes, renamed stations) from about 1,280 different labels to 77 stations. About 5 % of labels aren't stations (yards, whole-line entries) and were left blank.
- Repaired cause descriptions that had been double-encoded.
- Added flags rather than deleting rows: diversions, replacement buses, severe delays, rows where the gap is shorter than the delay.
- Built a daily weather table and a date × mode table, including days with zero incidents.

I flagged suspicious records instead of dropping them, so every later analysis can decide what to include and say so.

## Exploratory analysis
Notebook [`03_exploratory_analysis.ipynb`](notebooks/03_exploratory_analysis.ipynb), summary in [`reports/findings/03_eda_findings.md`](reports/findings/03_eda_findings.md).
- **The modes behave differently.** Subway incidents are frequent but short (median 5 minutes, 66 % with no delay at all). Bus and streetcar incidents are fewer but longer.
- **Diversions distort the totals.** They are 7.3 % of bus records but 41.5 % of bus delay-minutes, because a diversion's "delay" is how long the route was diverted. I report the main figures with and without them.
- **Frequent and severe are different things.** The bus routes with the most incidents are not the ones with the longest incidents.
- **Night-time incidents are longer.** About 30 % of bus incidents at 02:00–03:00 last 30 minutes or more, compared with about 8 % in the afternoon peak.
- **Recording conventions show up in the data.** The subway has a spike of zero-delay entries at exactly 22:00, delays are rounded to 5 and 10 minutes, and the largest bus cause code is a catch-all "equipment: other".

## Statistical analysis
Notebook [`04_statistical_analysis.ipynb`](notebooks/04_statistical_analysis.ipynb), summary in [`reports/findings/04_statistical_findings.md`](reports/findings/04_statistical_findings.md).

I used non-parametric tests for delay lengths (Kruskal–Wallis and Mann–Whitney with Holm correction, Cliff's delta for effect size). For daily counts I used negative binomial regression with month, weekday and holiday controls and autocorrelation-robust (HAC) standard errors. I judged results on effect size and confidence intervals, because with 189,000 rows almost everything is "significant".

| Question | Result |
|---|---|
| Do incident lengths differ by mode? | Yes, but only subway vs surface matters (Cliff's δ ≈ 0.75). Bus vs streetcar is negligible. |
| Is heavy snow (10 cm+) linked to more incidents? | **Bus: 1.82× [1.48–2.24]**, consistent across both winters and nine sensitivity checks. Subway 1.42×, moderate evidence. Streetcar counts: not robust. |
| Extreme cold, heavy rain? | Smaller associations: bus 1.34× for extreme cold, about 1.1–1.15× for heavy rain. |
| Are peak-hour incidents more severe? | No. They are slightly shorter. |
| Are overnight bus incidents more severe? | Yes: odds ratio 2.61 [2.00–3.40] of lasting 30+ minutes, after adjusting for cause, route type and day type. |
| Does a longer service gap explain the night effect? | I couldn't test it. The gap field turned out to be mostly calculated as 2 × the delay. |

These are associations. Snow days also differ in traffic, visibility and staffing, and the data can't separate those.

## Forecasting
Notebook [`06_forecasting.ipynb`](notebooks/06_forecasting.ipynb), method in [`docs/forecasting_methodology.md`](docs/forecasting_methodology.md), results in [`reports/findings/06_forecasting_findings.md`](reports/findings/06_forecasting_findings.md).

The task was to forecast tomorrow's incident count. I compared four simple baselines with Poisson and negative binomial models, a random forest and gradient boosting. Every feature only uses information available the day before (a test checks this), except weather: there I used the observed weather in place of a weather forecast, and I also tested every model without it. I chose the model using 2025 data only, with rolling-origin cross-validation and a rule I fixed in advance (the simplest model within 5 % of the best). Then I tested once on Jan–Oct 2026.

| Series | Selected model | 2026 test MAE | Best simple rule (MAE) | Verdict |
|---|---|---|---|---|
| Network | Negative binomial | **27.9** | 2025 weekday average (34.6) | Clearly better, about 19 % lower error |
| Bus | Negative binomial | **24.1** | Same weekday, last 4 weeks (28.4) | Clearly better, about 15 % lower error |
| Streetcar | Same weekday, last 4 weeks | 7.7 | — | The negative binomial was only marginally better, so the rule stayed |
| Subway | Negative binomial | 11.1 | Same weekday, last 4 weeks (12.1) | Not clearly better than a good simple rule |

The tree models never won, which makes sense with only one year of training data. The negative binomial prediction intervals were well calibrated (80 % intervals covered 81–84 % of days). Weather made little difference on average but roughly halved the error on heavy-snow days. Record storms still went above the intervals, so storm-day forecasts should be read as a lower bound.

## Route vulnerability
Notebook [`07_route_vulnerability.ipynb`](notebooks/07_route_vulnerability.ipynb), findings in [`reports/findings/07_route_vulnerability_findings.md`](reports/findings/07_route_vulnerability_findings.md).

I deliberately didn't build a single "vulnerability score". Any weighting would be arbitrary, and it would hide whether a route is often a bit late or rarely very late. Instead each route gets two measures:
- **Frequency:** incidents per calendar day, counting days with no incidents.
- **Severity:** the share of incidents longer than 30 minutes.

I used "longer than 30" rather than "30 or more" for routes because **72.8 % of bus incidents of 30+ minutes are logged as exactly 30**. At route level, "30 or more" mostly measured who types "30". The network-wide KPI stays at 30 or more.

Routes need at least 200 incidents to be ranked; I checked that the results don't depend on this by repeating the analysis at 100 and 300. A route is only called "clearly frequent" or "clearly severe" if its whole 95 % confidence interval sits above its mode's upper quartile.

What came out:
- **An L-shape.** Frequent routes (52 Lawrence West, 32 Eglinton West, 102 Markham Road) have mostly short incidents. Severe routes (109 Ranee, 59 Maple Leaf, 97 Yonge) are mostly infrequent.
- **Frequency is a stable route trait** (rank correlation 0.94 between 2025 and 2026 for buses).
- **Extreme delays (60+ minutes) aren't.** They don't stay on the same routes from one year to the next (0.34), which points to event-like disruption rather than route-specific problems.

## Scenario Explorer
Notebook [`08_scenario_explorer.ipynb`](notebooks/08_scenario_explorer.ipynb), method in [`docs/scenario_methodology.md`](docs/scenario_methodology.md), findings in [`reports/findings/08_scenario_findings.md`](reports/findings/08_scenario_findings.md).

Every number in the scenarios is labelled **Observed**, **Model estimate** or **Hypothetical arithmetic**. I didn't include any "reduce incidents by X %" sliders, because the data contains no interventions to base them on.

| Scenario | What it shows | Label |
|---|---|---|
| Heavy snow and buses | A winter weekday with 10 cm+ of snow: about **+162 incidents [125–205]**. A single storm day could plausibly see 212–511. Only 5 of the 8 real storm days fell inside the model's 95 % interval, so storms vary more than ordinary days. | Model estimate |
| Heat and bus air conditioning | About 3 incidents a day at 28–30 °C rising to about 44 at 34 °C+. I tested a heat model against rules set in advance; it failed on cross-year checks, so the scenario shows observed days only. | Observed |
| Route disruption | Each route's typical 30-day range, resampled from its own history. When I built ranges from 2025 and checked 2026, the 80 % ranges caught only 64 % of bus months, so they're shown as historical ranges, not predictions. | Model estimate |
| Diversions | How much of the logged delay comes from diversions, and how the headline figures change if they are reported separately. | Observed |

## SQL Server database
Design notes in [`docs/database_design.md`](docs/database_design.md), SQL in [`sql/`](sql/).
- A star schema with a central `fact.incident` table, a daily `fact.daily_mode` table, and dimensions for date, weather, mode, line, cause and station: 9 foreign keys, 23 check constraints and 18 indexes.
- Nine KPI views in the `kpi` schema, for example KPIs by mode and line, daily and monthly series, cause contribution and an hourly profile.
- Ten analytical queries using window functions, CTEs, `PERCENTILE_CONT` and `PIVOT`, such as a rolling 7-day count, a cause Pareto and the worst day each month.
- `python -m src.database.validate` runs 46 checks that compare the database with the Parquet files. All 46 pass.

## Dashboard
The Streamlit app has six pages. Filters for the period, transport mode and whether to include diversions sit in the bar under the navigation. They change the observed figures but never the fitted models or scenario results, which always use the full period. Chart legends are clickable to hide or show a series. The visual design follows a reference layout I chose for the project.

| | |
|---|---|
| **Executive Overview**: headline figures, monthly trend, frequency and severity by mode, six key findings ![Overview](reports/screenshots/01_overview.png) | **Route Intelligence**: route classification, frequency vs severity, rankings with search, route comparison, subway stations ![Routes](reports/screenshots/02_routes.png) |
| **Weather & External Causes**: incidents by weather band, model-adjusted weather effects, causes, event-coded incidents ![Weather](reports/screenshots/03_weather_causes.png) | **Temporal Intelligence**: day types, hour × weekday heatmap, severity by time of day ![Temporal](reports/screenshots/04_temporal.png) |
| **Scenario Explorer**: the four scenarios above, each with its uncertainty and limits ![Scenarios](reports/screenshots/05_scenarios.png) | **Data Quality & Methodology**: sources, cleaning log, definitions, data-quality issues, model checks ![Methodology](reports/screenshots/06_methodology.png) |

More detail on how the dashboard is built is in [`docs/dashboard.md`](docs/dashboard.md).

## Setup
You need **Python 3.12** and an internet connection for the data download. SQL Server is optional.

```powershell
git clone https://github.com/TehanWijeratne/TransitIQ.git
cd TransitIQ
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt

python -m src.data.download           # the 8 raw files -> data/raw/
python -m src.data.clean              # cleaned tables -> data/processed/
streamlit run dashboard/app.py        # opens http://localhost:8501
```

The commands above are the Windows (PowerShell) version I used. On macOS or Linux, use `python3.12 -m venv .venv` and the `source` line instead.

**Optional SQL Server.** With SQL Server 2022 (Express is enough) and ODBC Driver 17:

```powershell
python -m src.database.build          # creates the TransitIQ database on .\SQLEXPRESS
python -m src.database.validate       # 46 checks against the Parquet files
```

To use a different instance, set the `TRANSITIQ_SQL_SERVER` environment variable. Setting `TRANSITIQ_DATA_BACKEND=sql` makes the dashboard read its by-mode table from the SQL view instead of Parquet.

**Tests.** `python -m pytest` runs all 95 tests. The SQL Server tests skip themselves if no database is available.

## Reproducing the results
The saved results in `reports/metrics/` are part of the repository, so the dashboard works straight after cleaning. To rebuild them:

| Results | Command |
|---|---|
| Forecasting models and metrics (Phase 6) | `python -m src.modelling.train` |
| Scenario results (Phase 8, fixed seed) | `python -m src.scenarios.build` |
| EDA, statistics and route results (Phases 3, 4, 7) | run the notebooks in `notebooks/` in order |

The TTC files are updated over time. My results come from the files I downloaded on 1 December 2026; when I re-downloaded them on 2 December into a fresh copy of the project, the cleaned tables were identical. A later download could include revised records, so small differences are possible. `data/raw/download_manifest.json` records when the files were downloaded.

## Limitations and assumptions
- **No denominators.** There's no ridership or trip data, so incident counts partly reflect how much service runs. Nothing here is a rate per trip or per passenger, and there's no on-time performance.
- **The log isn't complete.** It records incidents the TTC chose to log, not every late or cancelled trip.
- **One weather station.** Pearson Airport weather stands in for the whole city, and it's daily, so weather is linked to days, never to individual incidents.
- **Associations, not causes.** None of the weather or time-of-day results prove cause and effect.
- **Few extreme events.** There were only 8 heavy-snow days and 20 days at 32 °C or above.
- **Recording conventions.** Delays are rounded, many bus delays are logged as exactly 30 minutes, some cause codes are catch-alls or unknown, and bus and streetcar location text is inconsistent.
- **Diversions.** They dominate delay-minute totals, and planned and emergency diversions can't be told apart.
- **Forecasts.** They were trained on one year, lag behind level changes, and underestimate record storms. Weather inputs use observed weather in place of a real forecast.
- **Route ranges.** These come from history and shouldn't be read as guaranteed future performance.

## What I learned
- **Check the dataset first.** The Kaggle data looked fine at a glance; a few simple checks showed it couldn't answer my questions.
- **Look at how data is recorded.** The "exactly 30" pattern changed how I measure route severity. Without checking it I would have ranked routes by data-entry habits.
- **Simple models can be the right answer.** With one year of training data, a well-specified negative binomial model beat random forests and gradient boosting, and a simple rule was good enough for streetcars.
- **Decide the test before seeing the result.** Fixing the model-selection rule and the heat-model rules in advance stopped me from picking whatever looked best afterwards. The heat model failed its rules, and I reported that.
- **Back-test uncertainty ranges.** My route ranges looked reasonable until I checked them against the next year.

## Future improvements
- Add service volume from the TTC's GTFS schedules to turn counts into rates per scheduled trip.
- Re-estimate the snow and heat effects as more winters and summers are added.
- Use maintenance records to check why the first heat wave of each summer had the most air-conditioning incidents.
- Separate planned and emergency diversions if a source for that becomes available.
- Break the most frequent routes down by cause, to see what their incidents are made of.
- Deploy the dashboard so it can be viewed without a local setup.

## Sources and acknowledgements
- TTC delay data: City of Toronto Open Data. Contains information licensed under the Open Government Licence – Toronto.
- Weather data: Environment and Climate Change Canada, historical climate data for TORONTO INTL A (station 51459). Based on Environment and Climate Change Canada data.
- The dashboard's visual layout was modelled on a reference dashboard design I selected.

A plain-language summary of the results is in [`reports/executive_summary.md`](reports/executive_summary.md). The project's development history, including every analytical decision, is in [`docs/PROJECT_PROGRESS.md`](docs/PROJECT_PROGRESS.md).
