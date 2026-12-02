/* =============================================================================
   TransitIQ — analytical queries
   -----------------------------------------------------------------------------
   Each query answers an operational question and demonstrates a SQL technique.
   Run in SSMS against TransitIQ, or via notebooks/05_sql_analytics.ipynb.
   Queries are separated by "-- @query: <name>" markers so Python can run them one by one.
   ============================================================================= */
USE TransitIQ;
GO

-- @query: Q1_route_frequency_vs_severity_ranks
-- Question: which bus routes rank high on FREQUENCY, which on SEVERITY, and are they the same routes?
-- Techniques: CTE, aggregation, RANK() window function, CASE classification.
-- Only routes with >= 200 non-diversion incidents (same rule as Phase 3).
WITH route_stats AS (
    SELECT l.line_name,
           COUNT(*)                                              AS incidents,
           CAST(COUNT(*) AS FLOAT) / (SELECT COUNT(*) FROM dim.[date]) AS incidents_per_day,
           100.0 * AVG(CAST(f.is_severe AS FLOAT))               AS severe_rate_pct,
           100.0 * AVG(CASE WHEN f.min_delay = 30 THEN 1.0 ELSE 0 END) AS pct_exactly_30
    FROM fact.incident f
    JOIN dim.line l ON l.line_key = f.line_key
    JOIN dim.mode m ON m.mode_key = f.mode_key
    WHERE m.mode_name = 'bus' AND f.is_diversion = 0
    GROUP BY l.line_name
    HAVING COUNT(*) >= 200
),
ranked AS (
    SELECT *,
           RANK() OVER (ORDER BY incidents_per_day DESC) AS frequency_rank,
           RANK() OVER (ORDER BY severe_rate_pct DESC)   AS severity_rank,
           COUNT(*) OVER ()                              AS routes_compared
    FROM route_stats
)
SELECT TOP 15 line_name, ROUND(incidents_per_day, 2) AS incidents_per_day, frequency_rank,
       ROUND(severe_rate_pct, 1) AS severe_rate_pct, severity_rank, ROUND(pct_exactly_30, 1) AS pct_exactly_30,
       CASE WHEN frequency_rank <= routes_compared / 4 AND severity_rank <= routes_compared / 4 THEN 'Frequent AND severe'
            WHEN frequency_rank <= routes_compared / 4 THEN 'Frequent, moderate severity'
            WHEN severity_rank  <= routes_compared / 4 THEN 'Infrequent but severe'
            ELSE 'Neither top quartile' END AS profile,
       CASE WHEN pct_exactly_30 > 25 THEN 'Check recording (many "30" entries)' ELSE '' END AS data_quality_note
FROM ranked
ORDER BY LEAST(frequency_rank, severity_rank), frequency_rank;
GO

-- @query: Q2_rolling_7day_incidents
-- Question: how does network disruption evolve, smoothing out day-to-day noise?
-- Techniques: window AVG with a ROWS frame (moving average), LAG for day-over-day change.
SELECT full_date, incidents,
       ROUND(AVG(CAST(incidents AS FLOAT)) OVER (ORDER BY full_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS rolling_7day_avg,
       incidents - LAG(incidents) OVER (ORDER BY full_date) AS change_vs_previous_day,
       snow_cm, temp_mean_c
FROM kpi.vw_daily_network
ORDER BY full_date;
GO

-- @query: Q3_month_over_month_by_mode
-- Question: is disruption rising or falling month to month, per mode?
-- Techniques: LAG partitioned by mode, percentage change, joins to views.
SELECT year_month, mode_name, ROUND(incidents_per_day, 1) AS incidents_per_day,
       ROUND(100.0 * (incidents_per_day - LAG(incidents_per_day) OVER (PARTITION BY mode_name ORDER BY year_month))
             / LAG(incidents_per_day) OVER (PARTITION BY mode_name ORDER BY year_month), 1) AS pct_change_vs_prev_month,
       ROUND(diversion_share_of_minutes_pct, 1) AS diversion_share_of_minutes_pct
FROM kpi.vw_monthly_mode
ORDER BY mode_name, year_month;
GO

-- @query: Q4_cause_pareto
-- Question: how few cause codes account for most delay minutes (Pareto 80/20)?
-- Techniques: running total with SUM() OVER (ORDER BY ... ROWS UNBOUNDED PRECEDING), ROW_NUMBER.
WITH ranked AS (
    SELECT mode_name, code, cause_description, cause_family, incidents, delay_minutes, pct_of_mode_minutes,
           ROW_NUMBER() OVER (PARTITION BY mode_name ORDER BY delay_minutes DESC) AS rank_by_minutes,
           SUM(pct_of_mode_minutes) OVER (PARTITION BY mode_name ORDER BY delay_minutes DESC
                                          ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative_pct
    FROM kpi.vw_cause_contribution
)
SELECT mode_name, rank_by_minutes, code, cause_description, cause_family, incidents, delay_minutes,
       ROUND(pct_of_mode_minutes, 1) AS pct_of_minutes, ROUND(cumulative_pct, 1) AS cumulative_pct
FROM ranked
WHERE cumulative_pct - pct_of_mode_minutes < 80        -- keep codes until 80 % is reached
ORDER BY mode_name, rank_by_minutes;
GO

-- @query: Q5_snow_bands_winter
-- Question: how do daily incidents compare across snowfall bands, within winter months only?
-- Techniques: CTE, join fact to weather dimension, conditional aggregation, ratio to a baseline via window MAX(CASE ...).
WITH winter AS (
    SELECT mode_name, snow_band, incidents, severe_incidents
    FROM kpi.vw_daily_mode
    WHERE MONTH(full_date) IN (12, 1, 2, 3)
),
bands AS (
    SELECT mode_name, snow_band, COUNT(*) AS days,
           AVG(CAST(incidents AS FLOAT)) AS incidents_per_day,
           AVG(CAST(severe_incidents AS FLOAT)) AS severe_per_day
    FROM winter GROUP BY mode_name, snow_band
)
SELECT mode_name, snow_band, days, ROUND(incidents_per_day, 1) AS incidents_per_day, ROUND(severe_per_day, 1) AS severe_per_day,
       ROUND(incidents_per_day / MAX(CASE WHEN snow_band = 'No snow' THEN incidents_per_day END) OVER (PARTITION BY mode_name), 2)
           AS ratio_vs_no_snow
FROM bands
ORDER BY mode_name, CASE snow_band WHEN 'No snow' THEN 0 WHEN 'Light (<2 cm)' THEN 1 WHEN 'Moderate (2-10 cm)' THEN 2 ELSE 3 END;
GO

-- @query: Q6_hour_weekday_pivot_bus
-- Question: what does the bus incident profile look like by hour and weekday?
-- Techniques: PIVOT (rows to columns).
SELECT [hour], [Monday], [Tuesday], [Wednesday], [Thursday], [Friday], [Saturday], [Sunday]
FROM (SELECT [hour], weekday_name, ROUND(incidents_per_day, 2) AS v
      FROM kpi.vw_hourly_profile WHERE mode_name = 'bus') AS src
PIVOT (MAX(v) FOR weekday_name IN ([Monday], [Tuesday], [Wednesday], [Thursday], [Friday], [Saturday], [Sunday])) AS p
ORDER BY [hour];
GO

-- @query: Q7_worst_day_each_month
-- Question: what was the worst day of each month, and what was the weather?
-- Techniques: ROW_NUMBER() to pick the top row per group (a classic "top-N per group" pattern).
WITH ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY year_month ORDER BY incidents DESC) AS rn
    FROM kpi.vw_daily_network
)
SELECT year_month, full_date, weekday_name, incidents, weather_cause_incidents, snow_cm, temp_mean_c, weather_severity
FROM ranked WHERE rn = 1
ORDER BY year_month;
GO

-- @query: Q8_top_stations_per_line
-- Question: which stations have the most incidents on each subway line, and what kind?
-- Techniques: multi-table join, aggregation, DENSE_RANK partitioned by line, conditional percentages.
WITH station_line AS (
    SELECT l.line_name, s.station_name, COUNT(*) AS incidents,
           100.0 * AVG(CASE WHEN c.cause_family = 'Security' THEN 1.0 ELSE 0 END) AS security_pct,
           100.0 * AVG(CASE WHEN c.cause_family = 'Miscellaneous' THEN 1.0 ELSE 0 END) AS passenger_misc_pct
    FROM fact.incident f
    JOIN dim.station s ON s.station_key = f.station_key
    JOIN dim.line l    ON l.line_key    = f.line_key
    JOIN dim.cause c   ON c.cause_key   = f.cause_key
    WHERE l.line_name IN ('Line 1', 'Line 2', 'Line 4')
    GROUP BY l.line_name, s.station_name
)
SELECT line_name, rnk, station_name, incidents, ROUND(security_pct, 0) AS security_pct, ROUND(passenger_misc_pct, 0) AS passenger_misc_pct
FROM (SELECT *, DENSE_RANK() OVER (PARTITION BY line_name ORDER BY incidents DESC) AS rnk FROM station_line) t
WHERE rnk <= 5
ORDER BY line_name, rnk;
GO

-- @query: Q9_overnight_vs_daytime_severity
-- Question: are overnight bus incidents more often severe, within each cause family?
-- Techniques: conditional aggregation (pivoting with CASE), filtering joins, NULLIF to avoid divide-by-zero.
SELECT c.cause_family,
       SUM(CASE WHEN f.service_period = 'Overnight' THEN 1 ELSE 0 END) AS overnight_incidents,
       ROUND(100.0 * SUM(CASE WHEN f.service_period = 'Overnight' AND f.is_severe = 1 THEN 1 ELSE 0 END)
             / NULLIF(SUM(CASE WHEN f.service_period = 'Overnight' THEN 1 ELSE 0 END), 0), 1) AS overnight_severe_pct,
       ROUND(100.0 * SUM(CASE WHEN f.service_period <> 'Overnight' AND f.is_severe = 1 THEN 1 ELSE 0 END)
             / NULLIF(SUM(CASE WHEN f.service_period <> 'Overnight' THEN 1 ELSE 0 END), 0), 1) AS other_periods_severe_pct
FROM fact.incident f
JOIN dim.mode m  ON m.mode_key  = f.mode_key
JOIN dim.cause c ON c.cause_key = f.cause_key
WHERE m.mode_name = 'bus' AND f.is_diversion = 0 AND f.min_delay > 0
  AND c.cause_family IN ('Equipment', 'Miscellaneous', 'Security', 'Transportation & operator')
GROUP BY c.cause_family
ORDER BY c.cause_family;
GO

-- @query: Q10_diversion_hotspots
-- Question: which routes lose the most time to diversions, and what share of their minutes is that?
-- Techniques: CTE with two aggregation levels, window SUM for network share, TOP with ORDER BY.
WITH route AS (
    SELECT m.mode_name, l.line_name,
           SUM(CASE WHEN f.is_diversion = 1 THEN 1 ELSE 0 END) AS diversions,
           SUM(CASE WHEN f.is_diversion = 1 THEN CAST(f.min_delay AS BIGINT) ELSE 0 END) AS diversion_minutes,
           SUM(CAST(f.min_delay AS BIGINT)) AS all_minutes
    FROM fact.incident f
    JOIN dim.line l ON l.line_key = f.line_key
    JOIN dim.mode m ON m.mode_key = f.mode_key
    GROUP BY m.mode_name, l.line_name
)
SELECT TOP 10 mode_name, line_name, diversions, diversion_minutes,
       ROUND(100.0 * diversion_minutes / NULLIF(all_minutes, 0), 1) AS pct_of_route_minutes,
       ROUND(100.0 * diversion_minutes / SUM(diversion_minutes) OVER (), 1) AS pct_of_all_diversion_minutes
FROM route
ORDER BY diversion_minutes DESC;
GO
