/* =============================================================================
   TransitIQ — reusable KPI views (schema kpi)
   -----------------------------------------------------------------------------
   KPI definitions match src/analytics/kpis.py exactly:
     incidents_per_day  = incidents / days in the study period (dim.date)
     mean_delay         = average over ALL incidents (zeros included)
     median/p90/p95     = PERCENTILE_CONT over incidents WITH delay (> 0)
                          (PERCENTILE_CONT interpolates linearly, like pandas .quantile)
     severe_rate_pct    = % of incidents with is_severe = 1 (>= 30 min, set in Phase 2)
   Diversion handling (Phase 3 decision): KPIs are given for both scopes,
   'All incidents' and 'Excluding diversions'.
   ============================================================================= */
USE TransitIQ;
GO

/* ---- 1. Enriched incident view: the fact table with readable dimension attributes ---- */
CREATE OR ALTER VIEW kpi.vw_incident AS
SELECT  f.incident_key, d.full_date, f.incident_ts, d.[year], d.[month], d.year_month, d.weekday_num, d.weekday_name,
        d.is_weekend, d.is_holiday, d.holiday_name, d.day_type, d.season, f.[hour], f.service_period, f.is_peak,
        m.mode_name, l.line_name, l.route_id, l.route_type, s.station_name, f.location_raw, f.bound, f.vehicle,
        c.code, c.cause_description, c.cause_family, c.code_documented,
        f.min_delay, f.min_gap, f.severity, f.is_zero_delay, f.is_severe, f.is_diversion,
        f.is_weather_cause, f.is_event_cause, f.is_replacement_bus, f.flag_gap_lt_delay
FROM fact.incident f
JOIN dim.[date] d     ON d.date_key  = f.date_key
JOIN dim.mode m       ON m.mode_key  = f.mode_key
JOIN dim.cause c      ON c.cause_key = f.cause_key
LEFT JOIN dim.line l    ON l.line_key    = f.line_key       -- LEFT: line can be unknown
LEFT JOIN dim.station s ON s.station_key = f.station_key;   -- LEFT: only subway rows have a station
GO

/* ---- 2. Headline KPIs by mode (plus a 'Network' row), both diversion scopes ---- */
CREATE OR ALTER VIEW kpi.vw_mode_kpis AS
WITH base AS (
    SELECT g.mode_name, sc.scope, f.min_delay, f.is_severe, f.is_zero_delay
    FROM fact.incident f
    JOIN dim.mode m ON m.mode_key = f.mode_key
    CROSS APPLY (VALUES (m.mode_name), ('Network')) AS g(mode_name)                 -- each row counts for its mode AND the network
    CROSS APPLY (VALUES ('All incidents'), ('Excluding diversions')) AS sc(scope)
    WHERE sc.scope = 'All incidents' OR f.is_diversion = 0
),
agg AS (
    SELECT mode_name, scope,
           COUNT(*)                                  AS incidents,
           SUM(CAST(min_delay AS BIGINT))            AS delay_minutes,
           AVG(CAST(min_delay AS FLOAT))             AS mean_delay,
           MAX(min_delay)                            AS max_delay,
           100.0 * AVG(CAST(is_severe AS FLOAT))     AS severe_rate_pct,
           100.0 * AVG(CAST(is_zero_delay AS FLOAT)) AS zero_delay_pct
    FROM base GROUP BY mode_name, scope
),
pct AS (   -- PERCENTILE_CONT is a window function in SQL Server, so DISTINCT collapses it to one row per group
    SELECT DISTINCT mode_name, scope,
           PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY min_delay) OVER (PARTITION BY mode_name, scope) AS median_delay,
           PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY min_delay) OVER (PARTITION BY mode_name, scope) AS p90_delay,
           PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY min_delay) OVER (PARTITION BY mode_name, scope) AS p95_delay
    FROM base WHERE min_delay > 0
)
SELECT a.mode_name, a.scope, a.incidents,
       CAST(a.incidents AS FLOAT) / (SELECT COUNT(*) FROM dim.[date]) AS incidents_per_day,
       a.delay_minutes, a.mean_delay, p.median_delay, p.p90_delay, p.p95_delay, a.max_delay,
       a.severe_rate_pct, a.zero_delay_pct
FROM agg a JOIN pct p ON p.mode_name = a.mode_name AND p.scope = a.scope;
GO

/* ---- 3. Route / line KPIs: frequency and severity side by side (kept separate, as agreed) ---- */
CREATE OR ALTER VIEW kpi.vw_line_kpis AS
WITH base AS (
    SELECT m.mode_name, l.line_key, l.line_name, l.route_type, sc.scope, f.min_delay, f.is_severe, f.is_zero_delay
    FROM fact.incident f
    JOIN dim.mode m ON m.mode_key = f.mode_key
    JOIN dim.line l ON l.line_key = f.line_key                     -- INNER: incidents with unknown line excluded
    CROSS APPLY (VALUES ('All incidents'), ('Excluding diversions')) AS sc(scope)
    WHERE sc.scope = 'All incidents' OR f.is_diversion = 0
),
agg AS (
    SELECT mode_name, line_key, line_name, route_type, scope,
           COUNT(*) AS incidents, SUM(CAST(min_delay AS BIGINT)) AS delay_minutes,
           AVG(CAST(min_delay AS FLOAT)) AS mean_delay, MAX(min_delay) AS max_delay,
           100.0 * AVG(CAST(is_severe AS FLOAT)) AS severe_rate_pct,
           100.0 * AVG(CAST(is_zero_delay AS FLOAT)) AS zero_delay_pct,
           100.0 * AVG(CASE WHEN min_delay = 30 THEN 1.0 ELSE 0 END) AS pct_exactly_30   -- recording-quality check (Phase 3)
    FROM base GROUP BY mode_name, line_key, line_name, route_type, scope
),
pct AS (
    SELECT DISTINCT line_key, scope,
           PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY min_delay) OVER (PARTITION BY line_key, scope) AS median_delay,
           PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY min_delay) OVER (PARTITION BY line_key, scope) AS p90_delay,
           PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY min_delay) OVER (PARTITION BY line_key, scope) AS p95_delay
    FROM base WHERE min_delay > 0
)
SELECT a.mode_name, a.line_name, a.route_type, a.scope, a.incidents,
       CAST(a.incidents AS FLOAT) / (SELECT COUNT(*) FROM dim.[date]) AS incidents_per_day,
       a.delay_minutes, a.mean_delay, p.median_delay, p.p90_delay, p.p95_delay, a.max_delay,
       a.severe_rate_pct, a.zero_delay_pct, a.pct_exactly_30
FROM agg a LEFT JOIN pct p ON p.line_key = a.line_key AND p.scope = a.scope;   -- LEFT: a line may have no delayed incident
GO

/* ---- 4. Daily x mode with calendar and weather (the grain used for weather statistics) ---- */
CREATE OR ALTER VIEW kpi.vw_daily_mode AS
SELECT d.full_date, d.year_month, d.weekday_name, d.day_type, d.season, d.holiday_name, m.mode_name,
       f.incidents, f.incidents_with_delay, f.severe_incidents, f.diversion_incidents, f.weather_cause_incidents,
       f.delay_minutes, f.delay_minutes_excl_diversions, f.median_delay_nonzero, f.p90_delay_nonzero,
       w.temp_mean_c, w.temp_min_c, w.temp_max_c, w.rain_mm, w.snow_cm, w.precip_mm, w.snow_on_ground_cm,
       w.snow_band, w.rain_band, w.temp_band, w.weather_severity
FROM fact.daily_mode f
JOIN dim.[date] d  ON d.date_key = f.date_key
JOIN dim.mode m    ON m.mode_key = f.mode_key
JOIN dim.weather w ON w.date_key = f.date_key;
GO

/* ---- 5. Network totals per day ---- */
CREATE OR ALTER VIEW kpi.vw_daily_network AS
SELECT d.full_date, d.year_month, d.weekday_name, d.day_type, d.season,
       SUM(f.incidents) AS incidents, SUM(f.severe_incidents) AS severe_incidents,
       SUM(f.weather_cause_incidents) AS weather_cause_incidents,
       SUM(CAST(f.delay_minutes AS BIGINT)) AS delay_minutes,
       SUM(CAST(f.delay_minutes_excl_diversions AS BIGINT)) AS delay_minutes_excl_diversions,
       MAX(w.snow_cm) AS snow_cm, MAX(w.precip_mm) AS precip_mm, MAX(w.temp_mean_c) AS temp_mean_c, MAX(w.weather_severity) AS weather_severity
FROM fact.daily_mode f
JOIN dim.[date] d  ON d.date_key = f.date_key
JOIN dim.weather w ON w.date_key = f.date_key
GROUP BY d.full_date, d.year_month, d.weekday_name, d.day_type, d.season;
GO

/* ---- 6. Monthly trend per mode, including the diversion share of minutes ---- */
CREATE OR ALTER VIEW kpi.vw_monthly_mode AS
SELECT d.year_month, m.mode_name,
       COUNT(*) AS days,
       SUM(f.incidents) AS incidents,
       CAST(SUM(f.incidents) AS FLOAT) / COUNT(*) AS incidents_per_day,
       SUM(CAST(f.delay_minutes AS BIGINT)) AS delay_minutes,
       SUM(CAST(f.delay_minutes_excl_diversions AS BIGINT)) AS delay_minutes_excl_diversions,
       100.0 * SUM(f.severe_incidents) / NULLIF(SUM(f.incidents), 0) AS severe_rate_pct,
       100.0 * (SUM(CAST(f.delay_minutes AS BIGINT)) - SUM(CAST(f.delay_minutes_excl_diversions AS BIGINT)))
             / NULLIF(SUM(CAST(f.delay_minutes AS BIGINT)), 0) AS diversion_share_of_minutes_pct
FROM fact.daily_mode f
JOIN dim.[date] d ON d.date_key = f.date_key
JOIN dim.mode m   ON m.mode_key = f.mode_key
GROUP BY d.year_month, m.mode_name;
GO

/* ---- 7. Cause contribution (excluding diversions, as in Phase 3) with shares via window SUM ---- */
CREATE OR ALTER VIEW kpi.vw_cause_contribution AS
WITH by_code AS (
    SELECT m.mode_name, c.code, c.cause_description, c.cause_family,
           COUNT(*) AS incidents, SUM(CAST(f.min_delay AS BIGINT)) AS delay_minutes
    FROM fact.incident f
    JOIN dim.mode m  ON m.mode_key  = f.mode_key
    JOIN dim.cause c ON c.cause_key = f.cause_key
    WHERE f.is_diversion = 0
    GROUP BY m.mode_name, c.code, c.cause_description, c.cause_family
)
SELECT *,
       100.0 * incidents     / SUM(incidents)     OVER (PARTITION BY mode_name) AS pct_of_mode_incidents,
       100.0 * delay_minutes / NULLIF(SUM(delay_minutes) OVER (PARTITION BY mode_name), 0) AS pct_of_mode_minutes
FROM by_code;
GO

/* ---- 8. Subway station KPIs with cause-family mix ---- */
CREATE OR ALTER VIEW kpi.vw_station_kpis AS
WITH base AS (
    SELECT s.station_name, c.cause_family, f.min_delay, f.is_zero_delay
    FROM fact.incident f
    JOIN dim.station s ON s.station_key = f.station_key
    JOIN dim.cause c   ON c.cause_key   = f.cause_key
),
pct AS (
    SELECT DISTINCT station_name,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY min_delay) OVER (PARTITION BY station_name) AS median_delay,
           PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY min_delay) OVER (PARTITION BY station_name) AS p90_delay
    FROM base WHERE min_delay > 0
)
SELECT b.station_name,
       COUNT(*) AS incidents,
       CAST(COUNT(*) AS FLOAT) / (SELECT COUNT(*) FROM dim.[date]) AS incidents_per_day,
       SUM(CAST(b.min_delay AS BIGINT)) AS delay_minutes,
       p.median_delay, p.p90_delay,
       100.0 * AVG(CAST(b.is_zero_delay AS FLOAT)) AS zero_delay_pct,
       100.0 * AVG(CASE WHEN b.cause_family = 'Security' THEN 1.0 ELSE 0 END)      AS security_pct,
       100.0 * AVG(CASE WHEN b.cause_family = 'Miscellaneous' THEN 1.0 ELSE 0 END) AS miscellaneous_pct,
       100.0 * AVG(CASE WHEN b.cause_family = 'Plant & infrastructure' THEN 1.0 ELSE 0 END) AS plant_infrastructure_pct
FROM base b LEFT JOIN pct p ON p.station_name = b.station_name
GROUP BY b.station_name, p.median_delay, p.p90_delay;
GO

/* ---- 9. Hour x weekday profile: incidents per hour per occurrence of that weekday ---- */
CREATE OR ALTER VIEW kpi.vw_hourly_profile AS
WITH weekday_days AS (SELECT weekday_num, COUNT(*) AS n_days FROM dim.[date] GROUP BY weekday_num)
SELECT m.mode_name, d.weekday_num, d.weekday_name, f.[hour],
       COUNT(*) AS incidents,
       CAST(COUNT(*) AS FLOAT) / MAX(wd.n_days) AS incidents_per_day,
       100.0 * AVG(CAST(f.is_severe AS FLOAT)) AS severe_rate_pct
FROM fact.incident f
JOIN dim.[date] d     ON d.date_key = f.date_key
JOIN dim.mode m       ON m.mode_key = f.mode_key
JOIN weekday_days wd  ON wd.weekday_num = d.weekday_num
GROUP BY m.mode_name, d.weekday_num, d.weekday_name, f.[hour];
GO
