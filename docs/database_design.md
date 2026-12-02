# Database Design (Phase 5)

- **Platform:** SQL Server 2022 Express. The code connects to the local `.\SQLEXPRESS` instance; set the `TRANSITIQ_SQL_SERVER` environment variable to use another one. Database `TransitIQ`, SIMPLE recovery.
- **Build:** `python -m src.database.build` (about 25 s, re-runnable).
- **Validate:** `python -m src.database.validate` (46 checks → `reports/metrics/05_sql_validation.csv`).

## 1. Why a star schema?
- Analytical questions all have the same shape: *measure* (delay minutes, incident counts) *by* some context (date, mode, line, cause, station, weather).
- A **star schema** puts the measures in a central **fact** table and each kind of context in its own **dimension** table, linked by keys:
  - **Simple joins:** every question is "fact JOIN the dimensions I need".
  - **No repetition:** a cause description is stored once, not 188,939 times. Correcting it means changing one row.
  - **Integrity:** foreign keys make it impossible to record an incident with a cause that doesn't exist.
  - **BI-tool friendly:** Power BI, Tableau and Streamlit all work naturally with this shape.

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_INCIDENT : "date_key"
    DIM_DATE ||--|| DIM_WEATHER : "date_key (1:1)"
    DIM_DATE ||--o{ FACT_DAILY_MODE : "date_key"
    DIM_MODE ||--o{ FACT_INCIDENT : "mode_key"
    DIM_MODE ||--o{ FACT_DAILY_MODE : "mode_key"
    DIM_MODE ||--o{ DIM_LINE : "mode_key"
    DIM_LINE |o--o{ FACT_INCIDENT : "line_key (nullable)"
    DIM_CAUSE ||--o{ FACT_INCIDENT : "cause_key"
    DIM_STATION |o--o{ FACT_INCIDENT : "station_key (subway only)"
```

## 2. Tables and the reasoning behind each

| Table | Grain (one row per…) | Rows | Why it exists |
|---|---|---|---|
| `fact.incident` | logged incident | 188,939 | The central fact. Measures: `min_delay`, `min_gap`. Plus Phase 2 flags. |
| `fact.daily_mode` | date × mode | 2,007 | **Aggregate fact.** Weather is daily, so weather analysis happens at this grain. Stored (not recomputed) so SQL and the Phase 4 models use identical numbers, including days with zero incidents. |
| `dim.date` | calendar day | 669 | Weekday, season, holidays, day type. Key `YYYYMMDD` is readable and sorts like a date. |
| `dim.weather` | calendar day | 669 | Pearson weather + bands. **1:1 with `dim.date`**, see below. |
| `dim.mode` | mode | 3 | Keeps "bus/streetcar/subway" as a key, not repeated free text |
| `dim.line` | mode × line | 283 | Route or subway line, with route number and type |
| `dim.cause` | cause code | 307 | Code → description → family (306 codes + 1 row for the single incident with no code) |
| `dim.station` | subway station | 77 | The standardised stations from Phase 2 |

### Design decisions
1. **Weather is keyed by date, not stored on each incident.**
   - Weather describes the *day for the whole city*, not an individual incident.
   - Repeating it on 188,939 rows would duplicate each day's values about 280 times, and would wrongly suggest incident-level weather measurement.
   - It's a 1:1 extension of `dim.date` (sometimes called an "outrigger"). Incidents reach it through `date_key`.
2. **Line belongs to a mode; uniqueness is (mode, line).** "501 QUEEN" exists both as a streetcar route and as a bus label (replacement buses). They're different things operationally.
3. **Nullable foreign keys instead of "Unknown" rows.**
   - `line_key` is NULL for the 2,650 incidents with no identifiable line. `station_key` is NULL for non-subway incidents.
   - Phase 2 defined these as *missing*, and a NULL preserves that exactly. Validation checks that SQL NULL counts equal the Parquet missing counts.
   - The alternative, an "Unknown" dimension row, is common in data warehouses. It would have added a value the cleaned data doesn't have.
4. **Bus and streetcar locations stay as text on the fact row** (`location_raw`). Phase 2 showed they can't be reliably standardised (17,752 bus spellings). A station dimension for them would give false precision.
5. **No new cleaning in SQL.** Derived fields (`hour`, `service_period`, `is_peak`, `severity`, flags) are loaded exactly as Phase 2 computed them. SQL never recomputes them, so Python and SQL can't drift apart.
6. **Constraints enforce definitions, not analyst choices.**
   - Examples: `is_zero_delay ⇔ min_delay = 0`, `flag_gap_lt_delay ⇔ min_gap < min_delay`, `hour` = the hour of `incident_ts`, valid directions, `temp_min ≤ temp_mean ≤ temp_max`.
   - The 30-minute severe threshold is **not** a constraint, because it's a configurable decision in `src/config.py`.
7. **Data types sized to the data:**
   - `TINYINT`/`SMALLINT` keys
   - `DATETIME2(0)` timestamps (to the second)
   - `DECIMAL(5,1)` weather (ECCC reports one decimal place)
   - `NVARCHAR` only for cause descriptions, which contain Unicode en dashes
8. **Indexes follow the queries:**
   - Nonclustered indexes on `date_key`, `(mode_key, line_key)`, `cause_key`, `(mode_key, hour)`. Each **INCLUDEs** the measures so common KPIs can be answered from the index alone.
   - A **filtered** index on `station_key` covers only the subway rows that have a station.
9. **Loading via Python, not BULK INSERT.**
   - Parquet preserves types (CSV wouldn't).
   - Keys are assigned deterministically from sorted values.
   - The whole build is one command. `sql/data_loading.sql` handles post-load index rebuild and statistics.
10. **SIMPLE recovery model:** the database is rebuildable from Parquet, so point-in-time restore isn't needed.

## 3. KPI views (`kpi` schema)
Definitions are identical to `src/analytics/kpis.py`, validated to within 10⁻⁶:
- percentiles via `PERCENTILE_CONT`, the same linear interpolation as pandas
- median, P90 and P95 over delayed incidents only

| View | Purpose |
|---|---|
| `kpi.vw_incident` | Fact + all dimension attributes, readable |
| `kpi.vw_mode_kpis` | Headline KPIs per mode + network, scopes *All incidents* / *Excluding diversions* |
| `kpi.vw_line_kpis` | Frequency and severity per line (both scopes), plus `pct_exactly_30` recording check |
| `kpi.vw_daily_mode` | Daily × mode KPIs with calendar and weather |
| `kpi.vw_daily_network` | Daily network totals with weather |
| `kpi.vw_monthly_mode` | Monthly trend, severe rate, diversion share of minutes |
| `kpi.vw_cause_contribution` | Incidents and minutes by code with shares (excl. diversions) |
| `kpi.vw_station_kpis` | Subway station KPIs with cause-family mix |
| `kpi.vw_hourly_profile` | Hour × weekday incidents per day and severe rate |

## 4. Analytical queries (`sql/analytical_queries.sql`)
| Query | Question | Techniques |
|---|---|---|
| Q1 | Frequency vs severity ranks of bus routes | CTE, `RANK()`, `CASE` profiles, data-quality flag |
| Q2 | 7-day rolling network incidents | `AVG() OVER (ROWS 6 PRECEDING)`, `LAG` |
| Q3 | Month-over-month change by mode | `LAG() OVER (PARTITION BY …)` |
| Q4 | Cause Pareto to 80 % of minutes | Running `SUM() OVER`, `ROW_NUMBER` |
| Q5 | Winter snow bands vs no-snow baseline | CTE, weather join, ratio via windowed `MAX(CASE…)` |
| Q6 | Bus hour × weekday matrix | `PIVOT` |
| Q7 | Worst day of each month + weather | `ROW_NUMBER` top-N per group |
| Q8 | Top 5 stations per subway line | Multi-join, `DENSE_RANK` per partition |
| Q9 | Overnight vs other-period severity by cause | Conditional aggregation, `NULLIF` |
| Q10 | Diversion hotspots | Two-level aggregation, window share |

These run from Python with `src.database.queries.run_query("Q5_snow_bands_winter")`.

## 5. Validation (46/46 passed)
| Group | What's checked |
|---|---|
| Row counts (8) | Every table vs its Parquet source |
| Relationships (9) | Orphans for every foreign key; FKs trusted; line mode = incident mode; stations only on subway incidents |
| NULLs (8) | Line, station, direction, cause code, holiday name, weather gaps, daily medians: SQL NULLs = pandas missing |
| Aggregates (13) | Delay and gap sums; all flag counts; severity bands; per-line and per-day counts; daily total = incident total; weather sums |
| KPI views (6) | Mode, line, station and monthly views vs the Python KPI module (max difference 0) |

`tests/test_database.py` runs this suite automatically whenever the database is reachable.
