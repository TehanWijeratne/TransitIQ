/* =============================================================================
   TransitIQ — Analytical database schema (SQL Server 2022)
   -----------------------------------------------------------------------------
   Star schema:
     fact.incident     one row per TTC delay incident (grain: incident)
     fact.daily_mode   one row per date x mode (grain: day x mode), aggregate fact
     dim.date          calendar: weekday, season, holidays
     dim.weather       daily Toronto Pearson weather (1:1 with dim.date)
     dim.mode          bus / streetcar / subway
     dim.line          route or subway line (belongs to one mode)
     dim.cause         TTC delay cause code, description, family
     dim.station       standardised subway station

   Re-runnable: drops and recreates all TransitIQ objects. Run it through
   `python -m src.database.build` (which also loads the data), or in SSMS.
   The database itself is created by the build script, so this file only
   needs USE TransitIQ.
   ============================================================================= */
USE TransitIQ;
GO

/* ---------- drop in dependency order (views -> facts -> dimensions) ---------- */
IF SCHEMA_ID('kpi') IS NOT NULL
BEGIN
    DECLARE @sql NVARCHAR(MAX) = N'';
    SELECT @sql += N'DROP VIEW kpi.' + QUOTENAME(name) + N';' FROM sys.views WHERE schema_id = SCHEMA_ID('kpi');
    EXEC sp_executesql @sql;
END
GO
DROP TABLE IF EXISTS fact.incident;
DROP TABLE IF EXISTS fact.daily_mode;
DROP TABLE IF EXISTS dim.weather;
DROP TABLE IF EXISTS dim.station;
DROP TABLE IF EXISTS dim.line;
DROP TABLE IF EXISTS dim.cause;
DROP TABLE IF EXISTS dim.mode;
DROP TABLE IF EXISTS dim.[date];
GO

/* ---------- schemas: separate what tables ARE (dim/fact) from how they're used (kpi) ---------- */
IF SCHEMA_ID('dim')  IS NULL EXEC('CREATE SCHEMA dim');
IF SCHEMA_ID('fact') IS NULL EXEC('CREATE SCHEMA fact');
IF SCHEMA_ID('kpi')  IS NULL EXEC('CREATE SCHEMA kpi');
GO

/* =============================== DIMENSIONS =============================== */

-- Date: one row per calendar day of the study period.
-- date_key is a "smart key" (YYYYMMDD integer): readable, and it sorts like the date.
CREATE TABLE dim.[date] (
    date_key        INT          NOT NULL CONSTRAINT PK_dim_date PRIMARY KEY,
    full_date       DATE         NOT NULL CONSTRAINT UQ_dim_date_full_date UNIQUE,
    [year]          SMALLINT     NOT NULL,
    [month]         TINYINT      NOT NULL CONSTRAINT CK_dim_date_month CHECK ([month] BETWEEN 1 AND 12),
    year_month      CHAR(7)      NOT NULL,                      -- 'YYYY-MM'
    weekday_num     TINYINT      NOT NULL CONSTRAINT CK_dim_date_weekday CHECK (weekday_num BETWEEN 0 AND 6),  -- Mon = 0
    weekday_name    VARCHAR(9)   NOT NULL,
    is_weekend      BIT          NOT NULL,
    season          VARCHAR(6)   NOT NULL CONSTRAINT CK_dim_date_season CHECK (season IN ('Winter','Spring','Summer','Autumn')),
    is_holiday      BIT          NOT NULL,
    holiday_name    VARCHAR(20)  NULL,
    is_statutory    BIT          NOT NULL,
    day_type        VARCHAR(7)   NOT NULL CONSTRAINT CK_dim_date_day_type CHECK (day_type IN ('Weekday','Weekend','Holiday')),
    CONSTRAINT CK_dim_date_key_matches CHECK (date_key = YEAR(full_date) * 10000 + MONTH(full_date) * 100 + DAY(full_date)),
    CONSTRAINT CK_dim_date_holiday_name CHECK ((is_holiday = 1 AND holiday_name IS NOT NULL) OR (is_holiday = 0 AND holiday_name IS NULL))
);

-- Weather: daily, citywide (one station). It describes the DAY, not the incident,
-- so it's keyed by date_key (1:1 with dim.date), not repeated on every incident row.
CREATE TABLE dim.weather (
    date_key            INT           NOT NULL CONSTRAINT PK_dim_weather PRIMARY KEY
                                      CONSTRAINT FK_dim_weather_date REFERENCES dim.[date](date_key),
    temp_max_c          DECIMAL(4,1)  NOT NULL,
    temp_min_c          DECIMAL(4,1)  NOT NULL,
    temp_mean_c         DECIMAL(4,1)  NOT NULL,
    rain_mm             DECIMAL(5,1)  NOT NULL CONSTRAINT CK_dim_weather_rain CHECK (rain_mm >= 0),
    snow_cm             DECIMAL(5,1)  NOT NULL CONSTRAINT CK_dim_weather_snow CHECK (snow_cm >= 0),
    precip_mm           DECIMAL(5,1)  NOT NULL CONSTRAINT CK_dim_weather_precip CHECK (precip_mm >= 0),
    snow_on_ground_cm   DECIMAL(5,1)  NULL,     -- structurally missing in winter gaps (Phase 2)
    gust_max_kmh        DECIMAL(5,1)  NULL,     -- only reported above ~31 km/h (Phase 2)
    rain_trace          BIT           NOT NULL,
    snow_trace          BIT           NOT NULL,
    gusty_day           BIT           NOT NULL,
    weather_imputed     BIT           NOT NULL,
    snow_band           VARCHAR(20)   NOT NULL,
    rain_band           VARCHAR(20)   NOT NULL,
    temp_band           VARCHAR(20)   NOT NULL,
    weather_severity    VARCHAR(8)    NOT NULL CONSTRAINT CK_dim_weather_severity CHECK (weather_severity IN ('Normal','Adverse','Severe')),
    CONSTRAINT CK_dim_weather_temp_order CHECK (temp_min_c <= temp_mean_c AND temp_mean_c <= temp_max_c)
);

-- Mode: tiny, but a dimension of its own so every other table refers to a key, not free text.
CREATE TABLE dim.mode (
    mode_key    TINYINT      NOT NULL CONSTRAINT PK_dim_mode PRIMARY KEY,
    mode_name   VARCHAR(10)  NOT NULL CONSTRAINT UQ_dim_mode_name UNIQUE
);

-- Line: a route (bus/streetcar) or subway line. The same label can exist in two modes
-- (e.g. '501 QUEEN' streetcar and its replacement bus), so uniqueness is (mode, line).
CREATE TABLE dim.line (
    line_key    SMALLINT     NOT NULL CONSTRAINT PK_dim_line PRIMARY KEY,
    mode_key    TINYINT      NOT NULL CONSTRAINT FK_dim_line_mode REFERENCES dim.mode(mode_key),
    line_name   VARCHAR(30)  NOT NULL,
    route_id    VARCHAR(3)   NULL,          -- NULL for subway lines
    route_type  VARCHAR(8)   NOT NULL CONSTRAINT CK_dim_line_route_type CHECK (route_type IN ('Regular','Night','Express','Subway')),
    CONSTRAINT UQ_dim_line_mode_name UNIQUE (mode_key, line_name)
);

-- Cause: one row per TTC code. Descriptions contain en dashes -> NVARCHAR (Unicode).
-- One incident has no code at all; it gets a row with code = NULL (a UNIQUE constraint allows one NULL).
CREATE TABLE dim.cause (
    cause_key           SMALLINT      NOT NULL CONSTRAINT PK_dim_cause PRIMARY KEY,
    code                VARCHAR(6)    NULL CONSTRAINT UQ_dim_cause_code UNIQUE,
    cause_description   NVARCHAR(80)  NOT NULL,
    cause_family        VARCHAR(30)   NOT NULL CONSTRAINT CK_dim_cause_family CHECK (cause_family IN
                        ('Equipment','Miscellaneous','Plant & infrastructure','Security','Transportation & operator','Unknown')),
    code_documented     BIT           NOT NULL
);

-- Station: standardised subway stations (Phase 2). Bus/streetcar locations are free text
-- and stay on the fact row (location_raw), because they can't be standardised reliably.
CREATE TABLE dim.station (
    station_key     SMALLINT     NOT NULL CONSTRAINT PK_dim_station PRIMARY KEY,
    station_name    VARCHAR(30)  NOT NULL CONSTRAINT UQ_dim_station_name UNIQUE
);
GO

/* ================================= FACTS ================================== */

-- Incident: the central fact. Measures = min_delay, min_gap. Everything else is a key or a flag.
-- Derived fields (hour, service_period, is_peak, severity, flags) are loaded exactly as computed in
-- Phase 2 (src/data/clean.py), not recomputed here, so Python and SQL can never disagree.
CREATE TABLE fact.incident (
    incident_key        INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_fact_incident PRIMARY KEY,
    date_key            INT          NOT NULL CONSTRAINT FK_fact_incident_date    REFERENCES dim.[date](date_key),
    mode_key            TINYINT      NOT NULL CONSTRAINT FK_fact_incident_mode    REFERENCES dim.mode(mode_key),
    line_key            SMALLINT     NULL     CONSTRAINT FK_fact_incident_line    REFERENCES dim.line(line_key),     -- NULL = line unknown (Phase 2)
    cause_key           SMALLINT     NOT NULL CONSTRAINT FK_fact_incident_cause   REFERENCES dim.cause(cause_key),
    station_key         SMALLINT     NULL     CONSTRAINT FK_fact_incident_station REFERENCES dim.station(station_key), -- subway only
    incident_ts         DATETIME2(0) NOT NULL,
    [hour]              TINYINT      NOT NULL CONSTRAINT CK_fact_incident_hour CHECK ([hour] BETWEEN 0 AND 23),
    service_period      VARCHAR(9)   NOT NULL CONSTRAINT CK_fact_incident_period CHECK (service_period IN ('Overnight','AM peak','Midday','PM peak','Evening')),
    is_peak             BIT          NOT NULL,
    location_raw        VARCHAR(30)  NOT NULL,
    bound               CHAR(1)      NULL     CONSTRAINT CK_fact_incident_bound CHECK (bound IN ('N','S','E','W','B')),
    vehicle             VARCHAR(6)   NOT NULL,
    min_delay           INT          NOT NULL CONSTRAINT CK_fact_incident_delay CHECK (min_delay >= 0),
    min_gap             INT          NOT NULL CONSTRAINT CK_fact_incident_gap   CHECK (min_gap >= 0),
    severity            VARCHAR(16)  NOT NULL,
    is_zero_delay       BIT          NOT NULL,
    is_severe           BIT          NOT NULL,
    is_diversion        BIT          NOT NULL,
    is_weather_cause    BIT          NOT NULL,
    is_event_cause      BIT          NOT NULL,
    is_replacement_bus  BIT          NOT NULL,
    flag_gap_lt_delay   BIT          NOT NULL,
    -- definitional consistency (not thresholds, which live in src/config.py)
    CONSTRAINT CK_fact_incident_zero  CHECK (is_zero_delay = CASE WHEN min_delay = 0 THEN 1 ELSE 0 END),
    CONSTRAINT CK_fact_incident_gapfl CHECK (flag_gap_lt_delay = CASE WHEN min_gap < min_delay THEN 1 ELSE 0 END),
    CONSTRAINT CK_fact_incident_ts    CHECK (DATEPART(HOUR, incident_ts) = [hour])
);

-- Indexes for the access paths the KPIs and dashboard use most.
-- The clustered PK keeps inserts cheap; these nonclustered indexes serve filters and joins.
CREATE INDEX IX_fact_incident_date        ON fact.incident(date_key)               INCLUDE (mode_key, min_delay, is_severe, is_diversion);
CREATE INDEX IX_fact_incident_mode_line   ON fact.incident(mode_key, line_key)     INCLUDE (min_delay, is_severe, is_diversion, is_zero_delay);
CREATE INDEX IX_fact_incident_cause       ON fact.incident(cause_key)              INCLUDE (mode_key, min_delay, is_diversion);
CREATE INDEX IX_fact_incident_station     ON fact.incident(station_key)            INCLUDE (cause_key, min_delay) WHERE station_key IS NOT NULL;  -- filtered: subway rows only
CREATE INDEX IX_fact_incident_hour        ON fact.incident(mode_key, [hour])       INCLUDE (min_delay, is_severe);

-- Daily x mode: the aggregate fact built in Phase 2 (one row per date and mode, zeros included).
-- Stored, not recomputed, so the weather models and SQL use identical daily numbers.
CREATE TABLE fact.daily_mode (
    date_key                        INT           NOT NULL CONSTRAINT FK_fact_daily_date REFERENCES dim.[date](date_key),
    mode_key                        TINYINT       NOT NULL CONSTRAINT FK_fact_daily_mode REFERENCES dim.mode(mode_key),
    incidents                       INT           NOT NULL CONSTRAINT CK_fact_daily_incidents CHECK (incidents >= 0),
    incidents_with_delay            INT           NOT NULL,
    severe_incidents                INT           NOT NULL,
    diversion_incidents             INT           NOT NULL,
    weather_cause_incidents         INT           NOT NULL,
    delay_minutes                   INT           NOT NULL,
    delay_minutes_excl_diversions   INT           NOT NULL,
    median_delay_nonzero            DECIMAL(7,2)  NULL,      -- NULL when a day has no delayed incident
    p90_delay_nonzero               DECIMAL(7,2)  NULL,
    CONSTRAINT PK_fact_daily_mode PRIMARY KEY (date_key, mode_key),
    CONSTRAINT CK_fact_daily_subsets CHECK (incidents_with_delay <= incidents AND severe_incidents <= incidents
                                            AND diversion_incidents <= incidents AND delay_minutes_excl_diversions <= delay_minutes)
);
GO
