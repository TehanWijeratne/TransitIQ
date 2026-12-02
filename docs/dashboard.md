# Dashboard (Phase 9)

**Run it** from the project root, with the venv active:

```powershell
streamlit run dashboard/app.py
```

It opens at http://localhost:8501. It reads Parquet and saved result files, so SQL Server isn't needed. Setup from a fresh clone is described in [README.md](../README.md).

## Pages
| Page | Purpose | KPI cards | Main visuals |
|---|---|---|---|
| Executive Overview | The network in one screen, plus the six prioritised findings | Incidents/day, delay-minutes/day, severe (30+ min) share with extreme (60+) share, P90 delay. Each card also shows the figure under the other diversion scope. | Monthly trend by mode; frequency vs severity by mode; key-finding cards linking to the detail pages |
| Route Intelligence | Recurring (frequency) vs severe (> 30 min) disruption, kept separate | Rankable routes, clearly frequent, clearly severe, "exactly 30" flag | Frequency vs severity scatter (Phase 7 quartiles); separate "most frequent" and "most severe" tables; route profile and comparison; subway stations |
| Weather & External Causes | Day-level associations with weather; causes; event-coded incidents | Heavy-snow IRR (model estimate), heavy-snow days, days ≥ 32 °C, largest cause group | Incidents/day by weather band; Phase 4 IRR chart; cause share of incidents vs minutes; event-coded incidents; "traffic: not available" |
| Temporal Intelligence | When incidents happen vs when they're severe | Weekday, weekend and holiday incidents/day; bus overnight severe share | Hour × weekday heatmap; bus severity by service period (Phase 4); incidents/day by day type and mode |
| Scenario Explorer | The four Phase 8 scenarios | One tab per scenario | Snow uncertainty ladder, storm days and "N storms" calculator; heat observed data only; route historical ranges with the 2025→2026 coverage check; diversion burden and reporting scope |
| Data Quality & Methodology | Credibility for technical readers | Raw/clean counts, days, stations | Sources and attribution, cleaning log, definitions, data-quality table, model validation, limitations, reproducibility |

## Design rules
- **Evidence labels everywhere.** Every KPI card, section and scenario carries **Observed**, **Model estimate** or **Hypothetical arithmetic**, plus an evidence grade where one exists. A test fails if any KPI card is unlabelled.
- **Live vs fixed results:**
  - The filter-bar controls (date range, mode pills, exclude diversions) change **descriptive** figures only. These are recalculated with the existing functions `kpi_table`, `daily_rate_by`, `build_daily_mode` and `route_profiles`.
  - **Fixed** results are read from `reports/metrics/` and marked "Fixed analysis: Jan 2025 - Oct 2026". They are never refitted on a filtered subset:
    - Phase 4 effects
    - Phase 6 metrics
    - Phase 7 classifications
    - all Phase 8 scenarios
- **Diversions:**
  - **Included** in headline KPIs by default.
  - The toggle excludes them, and each card shows the figure under the other scope.
  - The wording everywhere says this changes the reporting scope, not the amount of disruption.
  - Route profiles exclude diversions by Phase 7 method, regardless of the toggle.
- **Data sufficiency, not reliability:**
  - Rankable: 200+ incidents
  - Provisional: 50–199
  - Insufficient data: under 50
  - These are display labels for the Phase 7 `reliability` column. The method and saved results are unchanged.
- **Route ranges** are presented as historical estimates. The 2025→2026 coverage results (80 % ranges: bus 64 %, streetcar 54 %) are shown prominently, together with each route's own coverage.
- **Events:** uses TTC cause codes MFPR/MTPR only. This is stated wherever the analysis appears.
- **Station measures:** Phase 7's `route_profiles()` applied with the station as the unit:
  - incidents per calendar day
  - % of incidents > 30 min (Wilson CI)
  - P90 of incidents with delay > 0 (exact CI)
  - same sufficiency classes
  - no high/low classification
- **No typed-in numbers.** Key-finding text is filled from `sources.headline_values()`, which reads each figure from its result file or recomputes it from the processed data.

## Visual design (redesign, 2026-12-02)
The look follows a reference dashboard design I chose:
- **Frame:** grey-green canvas (#E9EBE8) with one white rounded frame (14 px radius, soft shadow).
- **Top bar:** replaces the sidebar. Logo on the left, underlined page tabs, and an outlined "Evidence labels" button on the right.
- **Filter sub-bar:** a light-grey strip holding the period (date range), mode pills, the diversion toggle and the data snapshot.
- **Panels:** separated by hairline borders, with no gaps. Each has a 16.5 px semibold title, evidence chips and a ⋮ menu where there are technical notes.
- **KPI blocks:**
  - small uppercase labels and compact values
  - mini charts (monthly bars, line with fill, segmented share bars) drawn as inline SVG from the same filtered data
  - vertical hairlines between blocks
- **Segmented share headers and category lists:** used for mode, cause, sufficiency, back-test and diversion shares.
- **Pill tabs, segmented controls and row-ruled HTML tables:** tables have icon tiles and "Show by / page" pagination.
- **Chart legends:** interactive Plotly legends under each multi-series chart, styled as the reference's square swatches. Click an item to hide or show that series; double-click to show it alone.
- **Page titles:** each page keeps its title and one-line description in a header strip between the filter bar and the panel grid.
- **Screenshots:** full-page captures at 1440 px width are in `reports/screenshots/` (`01_overview` ... `06_methodology`).
- **Data colours:** green #21C45D, pink #E5486A, near-black #111, lime #C8E13F. Bus = green, streetcar = pink, subway = black.
- **Typography:** Inter, loaded from Google Fonts, with the system sans-serif as fallback.

**Analytical code untouched by the redesign:** `src/`, `reports/metrics/`, `data/processed/`, the models, notebooks and SQL.
Only `dashboard/` and `.streamlit/config.toml` changed. Additions to `sources.py` are display aggregations only: monthly network totals for the mini charts, and the share of incidents in each Phase 2 severity band.

## Architecture
```
dashboard/
├── app.py                 hidden st.navigation + custom top bar, filter sub-bar, content frame
├── views/                 1_overview … 6_methodology (layout only; no calculations)
└── components/
    ├── sources.py         pure-pandas data access + KPI assembly (testable, no Streamlit)
    ├── data.py            cached wrappers (st.cache_data / st.cache_resource)
    ├── ui.py              top bar, sub-bar filters, panels, KPI blocks, SVG mini charts, share headers, tables, chips
    ├── charts.py          Plotly builders (one template)
    ├── content.py         key findings, definitions, limitations, sources
    └── theme.py           colours, CSS, Plotly template
.streamlit/config.toml     canvas and ink colours (the rest is in theme.CSS)
```

**Data preparation added for Phase 9.** No existing result changed:
- **Notebook 04** gained one export cell, saving tables it already computed:
  - `04_weather_irr.csv`
  - `04_heavy_snow_sensitivity.csv`
  - `04_bus_severe_rate_by_period.csv`
  - `04_overnight_odds_ratio.csv`

  After re-running, every existing output is identical.
- **`src/scenarios/build.py`** also saves the storm-bootstrap draws (`08_snow_boot_log_irr.csv`). `weather.load_snow_uncertainty()` reads them back, so the snow scenario runs in about 2 s with identical results. All other `08_*` files are byte-identical.

**Optional SQL backend:** `TRANSITIQ_DATA_BACKEND=sql` reads the by-mode KPI table from `kpi.vw_mode_kpis` (full period only). A test checks that it matches the Parquet results.

## Tests (`tests/test_dashboard.py`, 18 tests)
- All six pages render through the real navigation with no exceptions or errors.
- Headline KPIs equal an independent recomputation from the processed data. The displayed Overview, Route and Scenario card values equal their sources.
- Key-finding values match their result files and the published findings (e.g. +162, 41.5 %, 72.8 %, 2.61, 64 %).
- Changing the date and diversion filters changes the descriptive cards but not the fixed route and scenario results.
- Every KPI card carries an evidence label. Sufficiency wording is used, and route names such as "07" keep their leading zero.
- Station measures follow the Phase 7 method.
- The SQL backend matches Parquet (skipped if the database is unreachable).
