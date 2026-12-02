"""Central configuration: every analytical threshold lives here.

Why one config file?
    Thresholds like "what counts as a severe delay" are *analyst decisions*, not
    facts in the data. Keeping them in one place makes them visible, documented
    and easy to change. Re-running the pipeline after a change updates every
    downstream output consistently.

Each value has a short rationale. The longer reasoning is in docs/cleaning_log.md.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

# ---------------------------------------------------------------- SQL Server
# SQL Server 2022 Express on the local machine.
# ".\SQLEXPRESS" means "the SQLEXPRESS instance on this machine", so the code also
# works on another computer. Override with the TRANSITIQ_SQL_SERVER environment variable.
import os
SQL_SERVER = os.environ.get("TRANSITIQ_SQL_SERVER", r".\SQLEXPRESS")
SQL_DATABASE = "TransitIQ"
SQL_DRIVER = "ODBC Driver 17 for SQL Server"
SQL_DIR = PROJECT_ROOT / "sql"

# ---------------------------------------------------------------- study period
STUDY_START = "2025-01-01"
STUDY_END = "2026-10-31"      # data snapshot downloaded 2026-12-01

# ------------------------------------------------------------ delay thresholds
# Severe delay: >= 30 min. The headline network-wide KPI (sensitivity check: notebook 02, section 6).
# Rationale: 30 min is the bus 90th percentile (a "bad-case" bus incident) and sits
# at a rounding heap, so values reported as "30" are consistently counted as severe.
SEVERE_DELAY_MIN = 30

# Route-level measures (Phase 7):
#  - Route severity = share of incidents STRICTLY MORE than 30 min (> SEVERE_DELAY_MIN).
#    Reason: 72.8 % of bus incidents >= 30 min are recorded as exactly "30", so ">= 30"
#    mostly measures a recording convention at route level.
#  - Extreme delay = >= 60 min.
#  - Secondary combined measure = long (> 30 min) incidents per day (no weights).
#  - Routes need >= 200 incidents to be ranked (sensitivity to 100 / 300: notebook 07, section 8).
EXTREME_DELAY_MIN = 60
ROUTE_MIN_RELIABLE = 200
ROUTE_MIN_PROVISIONAL = 50

# Delay severity bands, lower bounds inclusive: [0], [1, 10), [10, 30), [30, 60), [60, inf).
# Bounds sit on rounding heaps (10, 30, 60), so rounded values land consistently
# at the start of a band rather than being split across bands.
SEVERITY_BINS = [0, 1, 10, 30, 60, float("inf")]
SEVERITY_LABELS = ["No delay", "Minor (1-9)", "Moderate (10-29)", "Severe (30-59)", "Major (60+)"]

# Diversion codes: a route rerouted, often for hours. Their "delay" measures a
# diversion period, not a vehicle held up, so KPIs are reported with and without them.
DIVERSION_CODES = {"MFDV", "MTDV"}

# Codes describing weather / ice & snow causes (used to validate the weather join).
WEATHER_CAUSE_CODES = {"MFWEA", "MTWEA", "MUWEA", "PUTIS", "PUSIS"}

# Event-related codes (parades, marches, races). The data has no event calendar,
# so "event-related" means the TTC attributed the incident to an event.
EVENT_CAUSE_CODES = {"MFPR", "MTPR"}

# ------------------------------------------------------------- time of day
# Service periods (hour of day, start inclusive). A common transit-planning split,
# not an official TTC definition. Peak periods apply on weekdays only.
SERVICE_PERIODS = [
    ("Overnight", 1, 6),     # 01:00-05:59
    ("AM peak", 6, 9),       # 06:00-08:59
    ("Midday", 9, 15),       # 09:00-14:59
    ("PM peak", 15, 19),     # 15:00-18:59
    ("Evening", 19, 24),     # 19:00-23:59
    ("Overnight", 0, 1),     # 00:00-00:59
]
PEAK_PERIODS = {"AM peak", "PM peak"}

# ------------------------------------------------------------- weather bands
# Analyst-defined rules of thumb for Toronto, NOT official ECCC categories.
SNOW_BINS = [0, 0.1, 2, 10, float("inf")]                 # cm, lower bound inclusive
SNOW_LABELS = ["No snow", "Light (<2 cm)", "Moderate (2-10 cm)", "Heavy (10+ cm)"]
RAIN_BINS = [0, 0.1, 5, 15, float("inf")]                 # mm
RAIN_LABELS = ["No rain", "Light (<5 mm)", "Moderate (5-15 mm)", "Heavy (15+ mm)"]
TEMP_BINS = [float("-inf"), -10, 0, 20, 28, float("inf")]  # mean daily temperature, deg C
TEMP_LABELS = ["Extreme cold (<-10)", "Cold (-10 to 0)", "Mild (0 to 20)", "Warm (20 to 28)", "Hot (28+)"]

# Composite weather severity for a day (checked in order; first match wins)
ADVERSE_WEATHER_RULES = {
    "Severe": {"snow_cm": 10, "precip_mm": 25, "mean_temp_max": -15},
    "Adverse": {"snow_cm": 2, "precip_mm": 10, "mean_temp_max": -10},
}

# ECCC reports max gust only above this speed (inferred: the minimum reported value is 31).
GUST_REPORT_THRESHOLD_KMH = 31
