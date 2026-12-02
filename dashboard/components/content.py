"""Text content: key findings, definitions and limitations. Numbers are never typed here;
they're filled from sources.headline_values(), which reads each one from its result file."""

from __future__ import annotations

from src import config
from src.scenarios.common import DESCRIPTIVE, HYPOTHETICAL, MODEL, MODERATE, OBSERVED, ROUGH, STRONG

PAGES = {
    "overview": "views/1_overview.py", "routes": "views/2_routes.py", "weather": "views/3_weather_causes.py",
    "temporal": "views/4_temporal.py", "scenarios": "views/5_scenarios.py", "methodology": "views/6_methodology.py",
}


def key_findings(v: dict) -> list[dict]:
    """The six findings the Overview leads with."""
    return [
        {"title": "Heavy-snow days have nearly twice the bus incidents",
         "text": f"On a winter weekday with 10 cm+ of snow, the model expects about +{v['snow_extra']:.0f} bus incidents "
                 f"[{v['snow_extra_low']:.0f} to {v['snow_extra_high']:.0f}] (x{v['snow_irr']:.2f}). A single storm day plausibly "
                 f"{v['snow_one_day_low']:.0f}-{v['snow_one_day_high']:.0f}; only {v['storm_days_inside']} of {v['storm_days']} "
                 "real storms fell inside the model's 95 % interval.",
         "label": MODEL, "grade": STRONG, "page": "scenarios"},
        {"title": "Frequent routes and severe routes are different routes",
         "text": f"How often a route logs incidents is a stable trait (2025 vs 2026 rank correlation {v['freq_rho_bus']:.2f}, bus). "
                 f"Extreme delays (60+ min) don't stay on the same routes ({v['extreme_rho_bus']:.2f}).",
         "label": OBSERVED, "grade": STRONG, "page": "routes"},
        {"title": "Diversions dominate bus delay-minutes",
         "text": f"Diversions are {v['div_records_pct_bus']:.1f} % of bus records but {v['div_minutes_pct_bus']:.1f} % of logged bus "
                 "delay-minutes, so including or excluding them changes the headline numbers.",
         "label": OBSERVED, "grade": DESCRIPTIVE, "page": "scenarios"},
        {"title": "Overnight bus incidents are the most severe",
         "text": f"{v['overnight_severe_pct']:.1f} % of overnight bus incidents last 30+ min; adjusted odds ratio "
                 f"{v['overnight_or']:.2f} [{v['overnight_or_low']:.2f}-{v['overnight_or_high']:.2f}]. Peak-hour incidents are not more severe.",
         "label": MODEL, "grade": STRONG, "page": "temporal"},
        {"title": "Heat and bus air-conditioning incidents",
         "text": f"About {v['hvac_28_30']:.1f} per day at 28-30 C rising to {v['hvac_34_plus']:.1f} at 34 C+ "
                 f"({v['hot_days_32']} days reached 32 C). The first hot spell of each summer was worst, but the size "
                 "wasn't predictable between years, so no model estimate is shown.",
         "label": OBSERVED, "grade": DESCRIPTIVE, "page": "scenarios"},
        {"title": "Recording conventions shape the numbers",
         "text": f"{v['exactly_30_pct']:.1f} % of bus incidents of 30+ min are logged as exactly '30', and the largest bus cause "
                 f"is a catch-all 'equipment: other' code ({v['efo_pct_bus']:.1f} % of bus incidents).",
         "label": OBSERVED, "grade": "Data-quality finding", "page": "methodology"},
    ]


DEFINITIONS = [
    ("Incident", "One row of the TTC delay log: an event that delayed service. Not a trip or a journey."),
    ("Severe incident (network KPI)", f"Delay >= {config.SEVERE_DELAY_MIN} min. The headline KPI across the project."),
    ("Route severity", f"Share of a route's incidents STRICTLY longer than {config.SEVERE_DELAY_MIN} min (> 30). Used because "
                       "most bus 30+ incidents are logged as exactly 30 (see Data quality)."),
    ("Extreme delay", f"Delay >= {config.EXTREME_DELAY_MIN} min."),
    ("Long incidents per day", "Incidents per day x share > 30 min. Secondary measure; no weights."),
    ("Frequency", "Incidents per calendar day, with zero-incident days counted. Not a probability per journey."),
    ("Data sufficiency", f"Rankable: {config.ROUTE_MIN_RELIABLE}+ incidents. Provisional: {config.ROUTE_MIN_PROVISIONAL}-"
                         f"{config.ROUTE_MIN_RELIABLE - 1}. Insufficient data: under {config.ROUTE_MIN_PROVISIONAL}. "
                         "Describes how much data a route has, not how reliable its service is."),
    ("Station measures", "Exactly the Phase 7 route method applied to subway stations: incidents per calendar day; "
                         "% of incidents > 30 min (Wilson 95 % CI); P90 of incidents with delay > 0 (exact order-statistic CI); "
                         "same 200 / 50 sufficiency classes. Stations aren't classified high/low."),
    ("Diversion", "TTC codes MFDV / MTDV: a route running on a diversion. Its 'delay' is how long the diversion lasted, "
                  "not passenger delay. Included in headline KPIs by default; the filter-bar toggle excludes them "
                  "(a change of reporting scope, not a reduction in disruption)."),
    ("Event-related incident", "An incident the TTC coded as MFPR / MTPR (parades, marches, races). There is no independent "
                               "event calendar, so events that caused no logged incident are invisible."),
    ("Percentiles", "Median / P90 / P95 use incidents with delay > 0."),
    ("Weather", "Daily values at Toronto Pearson (ECCC). City-wide, so weather is linked to days, never to single incidents."),
]

EVIDENCE_HELP = {
    OBSERVED: "What happened in Jan 2025 - Oct 2026, computed directly from the data.",
    MODEL: "Output of a fitted model or a resampling of real days, always shown with its uncertainty range.",
    HYPOTHETICAL: "A calculation on an assumption you choose. Not a prediction.",
}
GRADE_HELP = {
    STRONG: "Consistent across methods, years and sensitivity checks.",
    MODERATE: "Supported, but with notable uncertainty or instability.",
    ROUGH: "Order of magnitude only.",
    DESCRIPTIVE: "No model supports a prediction; observed data only.",
}

_LIMITATIONS = {
    "incident_log": "This is an incident log, not a trip log: no on-time trips, so no on-time performance or delayed-journey %.",
    "exposure": "No trip or ridership volumes: busy routes log more incidents partly because they run more service.",
    "association": "Weather and time-of-day results are associations, not causes.",
    "few_storms": "Only {storm_days} heavy-snow days in 22 months; storms vary more than ordinary days.",
    "few_hot": "Only {hot_days_32} days reached 32 C, in two summers.",
    "route_levels": "Route rankings are stable, but route incident volumes shift between years: 80 % resampling ranges "
                    "covered only {backtest_cov80_bus:.0%} of bus 30-day totals in 2026.",
    "recording": "Bus delays are often logged as round numbers, and {exactly_30_pct:.1f} % of bus 30+ incidents as exactly 30.",
    "diversions": "Diversion minutes measure how long a route was diverted; planned and emergency diversions can't be separated.",
    "events": "Event analysis uses TTC event cause codes only; there's no event calendar.",
    "traffic": "There is no traffic or congestion data.",
    "weather_point": "Weather is from one station (Pearson) and is daily.",
    "subway_artefact": "The subway 22:00 spike is a logging artefact (hundreds of entries at exactly 22:00, mostly zero delay).",
    "period": "22 months of data: year-to-year comparisons rest on 2025 vs Jan-Oct 2026.",
    "fixed": "Model and statistical results use the full period and are not refitted when filters change.",
}


def limitation(key: str, v: dict) -> str:
    """A limitation sentence, with any numbers filled from headline_values()."""
    return _LIMITATIONS[key].format(**v)


LIMITATION_KEYS = list(_LIMITATIONS)

SOURCES = [
    ("TTC Bus, Streetcar and Subway Delay Data (2025 onwards)", "City of Toronto Open Data",
     "Contains information licensed under the Open Government Licence - Toronto. (Licence page was unavailable when "
     "checked; wording to be confirmed.)"),
    ("Daily climate data, TORONTO INTL A (station 51459, climate ID 6158731)", "Environment and Climate Change Canada",
     "Based on Environment and Climate Change Canada data."),
]
