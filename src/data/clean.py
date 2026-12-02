"""Phase 2: clean and enrich the raw TTC incidents and ECCC weather.

Design principles
-----------------
1. **The raw data is never modified.** Every function takes a DataFrame and returns a new one.
2. **Flag, don't delete.** Suspicious values (extreme delays, gap < delay, undocumented
   codes) get a boolean flag column. Rows are removed only when they're clearly invalid
   (exact duplicates), and every removal is counted in the cleaning log.
3. **Every step is logged.** `CleaningLog` records what each step did and to how
   many rows, so the cleaning can be audited and reported.

Outputs (written by `run_pipeline`)
-----------------------------------
- incidents_clean.parquet : one row per incident, cleaned + derived features
- calendar.parquet        : one row per date (weekday, season, holidays)
- weather_daily.parquet   : one row per date (cleaned Pearson weather + bands)
- daily_mode.parquet      : one row per date x mode (KPIs + weather + calendar)
- cleaning_log.json       : the audit trail
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from dateutil.easter import easter

from src import config
from src.data.load import load_cause_codes, load_ttc_incidents, load_weather


# --------------------------------------------------------------------------- log
@dataclass
class CleaningLog:
    """Collects one entry per cleaning step: what happened and to how many rows."""
    entries: list[dict] = field(default_factory=list)

    def add(self, step: str, rows_affected: int, rows_after: int, note: str) -> None:
        self.entries.append({"step": step, "rows_affected": int(rows_affected),
                             "rows_after": int(rows_after), "note": note})

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.entries)


# ------------------------------------------------------------------ calendar
def ontario_holidays(years: list[int]) -> pd.DataFrame:
    """Ontario statutory holidays, plus the Civic Holiday, generated from their rules.

    Generating dates from rules ("third Monday of February") instead of typing
    them in avoids typos and works for any year.
    """
    def nth_weekday(year, month, weekday, n):          # weekday: Mon=0
        first = dt.date(year, month, 1)
        offset = (weekday - first.weekday()) % 7
        return first + dt.timedelta(days=offset + 7 * (n - 1))

    def observed(d):                                    # Sat/Sun holiday -> following Monday
        return d + dt.timedelta(days={5: 2, 6: 1}.get(d.weekday(), 0))

    rows = []
    for y in years:
        may25 = dt.date(y, 5, 25)
        victoria = may25 - dt.timedelta(days=(may25.weekday() - 0) % 7 or 7)  # Monday before May 25
        christmas, boxing = dt.date(y, 12, 25), dt.date(y, 12, 26)
        if christmas.weekday() == 5:                    # Christmas Sat -> Mon 27, Boxing Day Tue 28
            christmas_obs, boxing_obs = dt.date(y, 12, 27), dt.date(y, 12, 28)
        elif christmas.weekday() == 6:                  # Christmas Sun -> Boxing Day Mon 26, Christmas observed Tue 27
            christmas_obs, boxing_obs = dt.date(y, 12, 27), dt.date(y, 12, 26)
        elif christmas.weekday() == 4:                  # Christmas Fri -> Boxing Day observed Mon 28
            christmas_obs, boxing_obs = christmas, dt.date(y, 12, 28)
        else:
            christmas_obs, boxing_obs = observed(christmas), observed(boxing)
        rows += [
            (observed(dt.date(y, 1, 1)), "New Year's Day", True),
            (nth_weekday(y, 2, 0, 3), "Family Day", True),
            (easter(y) - dt.timedelta(days=2), "Good Friday", True),
            (victoria, "Victoria Day", True),
            (observed(dt.date(y, 7, 1)), "Canada Day", True),
            (nth_weekday(y, 8, 0, 1), "Civic Holiday", False),   # widely observed, not statutory
            (nth_weekday(y, 9, 0, 1), "Labour Day", True),
            (nth_weekday(y, 10, 0, 2), "Thanksgiving", True),
            (christmas_obs, "Christmas Day", True),
            (boxing_obs, "Boxing Day", True),
        ]
    out = pd.DataFrame(rows, columns=["date", "holiday_name", "is_statutory"])
    out["date"] = pd.to_datetime(out["date"])
    return out


def build_calendar(start: str = config.STUDY_START, end: str = config.STUDY_END) -> pd.DataFrame:
    """One row per date: weekday, weekend, month, meteorological season, holiday."""
    cal = pd.DataFrame({"date": pd.date_range(start, end, freq="D")})
    cal["year"] = cal["date"].dt.year
    cal["month"] = cal["date"].dt.month
    cal["year_month"] = cal["date"].dt.to_period("M").astype(str)
    cal["weekday_num"] = cal["date"].dt.weekday                  # Mon=0 ... Sun=6
    cal["weekday"] = cal["date"].dt.day_name()
    cal["is_weekend"] = cal["weekday_num"] >= 5
    # Meteorological seasons (Dec-Feb = Winter, ...): derived from the date, so they
    # can't contradict it (unlike the Kaggle dataset).
    cal["season"] = cal["month"].map({12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring",
                                      5: "Spring", 6: "Summer", 7: "Summer", 8: "Summer",
                                      9: "Autumn", 10: "Autumn", 11: "Autumn"})
    hol = ontario_holidays(sorted(cal["year"].unique()))
    cal = cal.merge(hol, on="date", how="left")
    cal["is_holiday"] = cal["holiday_name"].notna()
    cal["is_statutory"] = cal["is_statutory"].astype("boolean").fillna(False).astype(bool)
    # Day type used for comparisons: holidays behave like weekends for transit service
    cal["day_type"] = np.select([cal["is_holiday"], cal["is_weekend"]], ["Holiday", "Weekend"], "Weekday")
    return cal


# ---------------------------------------------------------- label cleaning
SUBWAY_LINE_TOKENS = {"YU": "Line 1", "YUS": "Line 1", "LINE 1": "Line 1", "LINE1": "Line 1",
                      "BD": "Line 2", "LINE 2": "Line 2", "BLOOR DANFORTH": "Line 2",
                      "BLOOR-DANFORTH": "Line 2", "LINE 2 BLOOR DANFORTH": "Line 2",
                      "LINE 2 BLOOR-DANFORTH": "Line 2", "LINE 2 - BLOOR DANFORT": "Line 2",
                      "SRT": "Line 3", "SHP": "Line 4"}


def map_subway_line(label: str | float) -> str:
    """Map messy subway line labels to 'Line 1/2/3/4', 'Multiple lines' or 'Unmapped'."""
    if not isinstance(label, str):
        return "Unmapped"
    s = re.sub(r"\s+", " ", label.upper()).strip()
    if s in SUBWAY_LINE_TOKENS:
        return SUBWAY_LINE_TOKENS[s]
    # combined labels such as "YU/BD", "YU / BD", "YUS/BD/SHP", "LINE1/2", "YU -BD LINES"
    parts = [p.strip() for p in re.split(r"[/\-]", s.replace(" LINES", "").replace("LINE1", "YU").replace("2", "BD"))]
    lines = {SUBWAY_LINE_TOKENS[p] for p in parts if p in SUBWAY_LINE_TOKENS}
    if len(lines) > 1:
        return "Multiple lines"
    if len(lines) == 1 and all(p in SUBWAY_LINE_TOKENS for p in parts if p):
        return lines.pop()
    return "Unmapped"   # bus/streetcar routes entered in the subway file, "TRANSIT CONTROL", etc.


# Station aliases: platform-specific or renamed labels -> one station name.
# Bloor (Line 1) and Yonge (Line 2) are the two halves of the Bloor-Yonge interchange.
STATION_ALIASES = {
    "BLOOR": "BLOOR-YONGE", "YONGE": "BLOOR-YONGE",
    "SHEPPARD": "SHEPPARD-YONGE",
    "VAUGHAN MC": "VMC", "VAUGHAN METROPOLITAN CENTRE": "VMC",
    "NORTH YORK CTR": "NORTH YORK CENTRE", "NORTH YORK CENTER": "NORTH YORK CENTRE",
    "EGLINTON WEST": "CEDARVALE",          # renamed by the TTC; both names appear in the data
    "DUNDAS": "TMU",                       # renamed by the TTC; both names appear in the data
    "ST. GEORGE": "ST GEORGE", "ST. CLAIR": "ST CLAIR", "ST. CLAIR WEST": "ST CLAIR WEST",
    "ST. ANDREW": "ST ANDREW", "ST. PATRICK": "ST PATRICK", "QUEENS PARK": "QUEEN'S PARK",
}
STATION_ALIASES.update({
    "MAIN": "MAIN STREET", "HWY 407": "HIGHWAY 407", "NORTH YORK": "NORTH YORK CENTRE",
    "QUEEN PARK": "QUEEN'S PARK", "QUEEN QUAY": "QUEENS QUAY", "BAY LOWER": "BAY",
    "STR. CLAIR WEST": "ST CLAIR WEST", "OLD MILLS": "OLD MILL",
    "SHPPARD": "SHEPPARD-YONGE", "CELEDONIA": "CALEDONIA", "CALENDONIA": "CALEDONIA",  # typos too far for fuzzy matching
})
_STATION_RE = re.compile(r"^(?P<name>.+?)\s+(?:STATION|STATIO|STATI|STAT|STN)\b")
_PLATFORM_SUFFIX = re.compile(r"\s+(?:BD|YU|YUS|SHP|ECLRT)$")
# Positional prefixes: "APPROACHING FINCH", "E/O KENNEDY" (east of) -> the station they refer to
_POSITION_PREFIX = re.compile(r"^(?:APPROACHING|LEAVING|ENTERING|CLEAR|OUTSIDE|[NSEW]/O|(?:NORTH|SOUTH|EAST|WEST) OF)\s*-?\s*")
_NOT_A_STATION = {"VARIOUS"}


def _parse_station(label: str | float) -> str | float:
    """First pass: extract and normalise the station part of one raw label."""
    if not isinstance(label, str):
        return np.nan
    s = re.sub(r"\s+", " ", label.upper()).strip()
    s = re.sub(r"\(.*$", "", s).strip()                 # drop "(LEAVING ..." fragments
    m = _STATION_RE.match(s + " ")                      # trailing space lets \b match at the end
    if not m:
        return np.nan                                   # yards, line-wide incidents, addresses
    name = _POSITION_PREFIX.sub("", m.group("name"))
    if " TO " in name or " - " in name.replace("SHEPPARD - YONGE", ""):
        return np.nan                                   # segments: "UNION TO KING", "TMU - QUEEN"
    name = _PLATFORM_SUFFIX.sub("", name).strip()
    name = re.sub(r"\s*-\s*", "-", name).replace("SHEPPARD YONGE", "SHEPPARD-YONGE")
    if name in _NOT_A_STATION:
        return np.nan
    return STATION_ALIASES.get(name, name)


def clean_subway_stations(labels: pd.Series, min_count: int = 20, cutoff: float = 0.85) -> pd.Series:
    """Standardise subway station labels in two passes.

    1. Rule-based parsing (`_parse_station`): cut at "STATION", drop platform
       suffixes and positional prefixes, apply known aliases and renamings.
    2. Fuzzy matching for typos: names seen fewer than `min_count` times are
       matched to a frequent ("canonical") name if they're at least `cutoff`
       similar (difflib ratio). E.g. "KENENDY" -> "KENNEDY", "WELLSELEY" -> "WELLESLEY".
       Rare names with no close match (e.g. new Line 5 stations) are kept as-is.
    """
    from difflib import get_close_matches
    parsed = labels.map(_parse_station)
    counts = parsed.value_counts()
    canonical = counts[counts >= min_count].index.tolist()
    fix = {}
    for name in counts[counts < min_count].index:
        match = get_close_matches(name, canonical, n=1, cutoff=cutoff)
        if match:
            fix[name] = match[0]
    return parsed.replace(fix)


def service_period(hour: pd.Series) -> pd.Series:
    out = pd.Series(pd.NA, index=hour.index, dtype="string")
    for label, start, end in config.SERVICE_PERIODS:
        out[(hour >= start) & (hour < end)] = label
    return out


# -------------------------------------------------------------- incidents
def clean_incidents(raw: pd.DataFrame, codes: pd.DataFrame, calendar: pd.DataFrame,
                    log: CleaningLog | None = None) -> pd.DataFrame:
    log = log or CleaningLog()
    df = raw.drop(columns=["_id"]).copy()
    log.add("load", 0, len(df), "Stacked bus, streetcar and subway files; all columns read as text")

    # 1. Exact duplicates: every field identical (the _id row number is ignored)
    dup = df.duplicated(keep="first")
    df = df[~dup].reset_index(drop=True)
    log.add("remove_exact_duplicates", dup.sum(), len(df), "Identical rows logged twice; first copy kept")

    # 2. Types: date (two formats) + time -> timestamp; minutes -> integers
    df["date"] = pd.to_datetime(df["Date"].str[:10], format="%Y-%m-%d")
    df["timestamp"] = pd.to_datetime(df["date"].dt.strftime("%Y-%m-%d") + " " + df["Time"], format="%Y-%m-%d %H:%M")
    df["min_delay"] = pd.to_numeric(df["Min Delay"]).astype("int32")
    df["min_gap"] = pd.to_numeric(df["Min Gap"]).astype("int32")
    log.add("standardise_types", 0, len(df), "Bus 'YYYY-MM-DDT00:00:00' and 'YYYY-MM-DD' dates unified; minutes as int")

    # 3. Study period filter (guards against future refreshes changing the snapshot)
    in_period = df["date"].between(config.STUDY_START, config.STUDY_END)
    df = df[in_period].reset_index(drop=True)
    log.add("study_period_filter", (~in_period).sum(), len(df), f"{config.STUDY_START} to {config.STUDY_END}")

    # 4. Day label: derived from date (raw Day was wrong on 2026-04-26)
    wrong_day = (df["Day"] != df["date"].dt.day_name()).sum()
    log.add("derive_weekday_from_date", wrong_day, len(df), "Raw 'Day' disagreed with 'Date' on these rows; Date treated as truth")

    # 5. Direction: keep N/S/E/W/B, anything else -> missing
    valid = df["Bound"].isin(["N", "S", "E", "W", "B"])
    invalid = df["Bound"].notna() & ~valid
    df["bound"] = df["Bound"].where(valid)
    log.add("clean_bound", invalid.sum(), len(df), "Stray direction values (digits, symbols) set to missing")

    # 6. Lines: route number for bus/streetcar, line mapping for subway
    surface = df["mode"] != "subway"
    df["route_id"] = df["Line"].str.extract(r"^\s*(\d{1,3})\b")[0].where(surface)
    # Streetcar routes are 301-312 (night) and 501-512 (day); other numbers in the
    # streetcar file (999, 600, 705, bus routes) aren't streetcar routes.
    sc_num = pd.to_numeric(df["route_id"], errors="coerce")
    bad_sc = (df["mode"] == "streetcar") & df["route_id"].notna() & ~(sc_num.between(301, 312) | sc_num.between(501, 512))
    df.loc[bad_sc, "route_id"] = pd.NA
    route_names = (df[surface & df["route_id"].notna()]
                   .groupby("route_id")["Line"].agg(lambda s: s.str.strip().value_counts().index[0]))
    df["line"] = np.where(surface, df["route_id"].map(route_names), df["Line"].map(map_subway_line))
    df.loc[surface & df["route_id"].isna(), "line"] = pd.NA
    rid = pd.to_numeric(df["route_id"], errors="coerce")
    df["route_type"] = np.select(
        [~surface, rid.between(300, 399), rid.between(900, 999), rid.notna()],
        ["Subway", "Night", "Express", "Regular"], default="Unknown")
    log.add("map_lines", (surface & df["route_id"].isna()).sum(), len(df),
            "Bus/streetcar: route_id = leading route number (rows without one -> line missing); "
            "subway labels mapped to Line 1/2/3/4, 'Multiple lines' or 'Unmapped'")

    # 6b. Near-duplicates: identical once line labels are standardised
    #     (e.g. "600 RAD" and "600" for the same vehicle, minute, place and cause)
    near_key = ["mode", "timestamp", "line", "Station", "Code", "min_delay", "min_gap", "bound", "Vehicle"]
    near_dup = df.duplicated(subset=near_key, keep="first")
    df = df[~near_dup].reset_index(drop=True)
    log.add("remove_near_duplicates", near_dup.sum(), len(df),
            "Same incident logged with two spellings of the line label; first copy kept")

    # 7. Subway stations (bus/streetcar locations stay as raw free text)
    sub = df["mode"] == "subway"
    df["station"] = pd.Series(pd.NA, index=df.index, dtype="string")
    df.loc[sub, "station"] = clean_subway_stations(df.loc[sub, "Station"])
    log.add("standardise_subway_stations", (sub & df["station"].isna()).sum(), len(df),
            f"Subway labels -> {df.loc[sub, 'station'].nunique()} stations; non-station labels "
            "(yards, line-wide, segments) left missing")

    # 8. Cause codes: description, family, documentation status
    code_map = codes.drop_duplicates("code").set_index("code")["description"]
    df["code"] = df["Code"].str.strip().str.upper()
    df["cause_description"] = df["code"].map(code_map)
    df["code_documented"] = df["cause_description"].notna()
    df["cause_description"] = df["cause_description"].fillna("Undocumented code")
    families = {"E": "Equipment", "M": "Miscellaneous", "P": "Plant & infrastructure",
                "S": "Security", "T": "Transportation & operator"}
    df["cause_family"] = df["code"].str[0].map(families).fillna("Unknown")
    log.add("map_cause_codes", (~df["code_documented"]).sum(), len(df),
            "Codes not in the published tables keep their code; family from first letter; 'X...' -> Unknown")

    # 9. Flags (nothing deleted)
    df["is_zero_delay"] = df["min_delay"] == 0
    df["is_diversion"] = df["code"].isin(config.DIVERSION_CODES)
    df["is_weather_cause"] = df["code"].isin(config.WEATHER_CAUSE_CODES)
    df["is_event_cause"] = df["code"].isin(config.EVENT_CAUSE_CODES)
    df["is_severe"] = df["min_delay"] >= config.SEVERE_DELAY_MIN
    df["is_replacement_bus"] = (df["mode"] == "streetcar") & (df["code"].str[1] == "F")
    df["flag_gap_lt_delay"] = df["min_gap"] < df["min_delay"]
    df["severity"] = pd.cut(df["min_delay"], bins=config.SEVERITY_BINS, labels=config.SEVERITY_LABELS, right=False)
    for flag in ["is_diversion", "is_replacement_bus", "flag_gap_lt_delay"]:
        log.add(f"flag:{flag}", df[flag].sum(), len(df), "Flagged, not removed")

    # 10. Time features (+ calendar join)
    df["hour"] = df["timestamp"].dt.hour.astype("int8")
    df = df.merge(calendar[["date", "year", "month", "year_month", "weekday_num", "weekday",
                            "is_weekend", "season", "is_holiday", "holiday_name", "day_type"]],
                  on="date", how="left", validate="many_to_one")
    df["service_period"] = service_period(df["hour"])
    df["is_peak"] = df["service_period"].isin(config.PEAK_PERIODS) & (df["day_type"] == "Weekday")
    log.add("derive_time_features", 0, len(df), "hour, weekday, weekend, holiday, season, service period, peak (weekdays only)")

    keep = ["mode", "date", "timestamp", "year", "month", "year_month", "weekday_num", "weekday", "is_weekend",
            "is_holiday", "holiday_name", "day_type", "season", "hour", "service_period", "is_peak",
            "line", "route_id", "route_type", "station", "Station", "bound", "Vehicle",
            "code", "cause_description", "cause_family", "code_documented",
            "min_delay", "min_gap", "severity", "is_zero_delay", "is_severe", "is_diversion",
            "is_weather_cause", "is_event_cause", "is_replacement_bus", "flag_gap_lt_delay"]
    return df[keep].rename(columns={"Station": "location_raw", "Vehicle": "vehicle"})


# ---------------------------------------------------------------- weather
def clean_weather(raw: pd.DataFrame, log: CleaningLog | None = None) -> pd.DataFrame:
    log = log or CleaningLog()
    w = raw[raw["Date/Time"].between(config.STUDY_START, config.STUDY_END)].copy()
    out = pd.DataFrame({
        "date": w["Date/Time"],
        "temp_max_c": w["Max Temp (°C)"], "temp_min_c": w["Min Temp (°C)"], "temp_mean_c": w["Mean Temp (°C)"],
        "rain_mm": w["Total Rain (mm)"], "snow_cm": w["Total Snow (cm)"], "precip_mm": w["Total Precip (mm)"],
        "snow_on_ground_cm": w["Snow on Grnd (cm)"], "gust_max_kmh": w["Spd of Max Gust (km/h)"],
        "rain_trace": w["Total Rain Flag"].eq("T"), "snow_trace": w["Total Snow Flag"].eq("T"),
    }).reset_index(drop=True)

    # Rain/snow missing on 1 day: if total precip is 0 that day, both must be 0
    fill = (out["rain_mm"].isna() | out["snow_cm"].isna()) & out["precip_mm"].eq(0)
    out.loc[fill, ["rain_mm", "snow_cm"]] = out.loc[fill, ["rain_mm", "snow_cm"]].fillna(0)
    log.add("weather:fill_rain_snow_from_zero_precip", fill.sum(), len(out), "Total precip = 0 implies rain = snow = 0")

    # Rain/snow missing but precip known on a clearly above-freezing day -> it fell as rain
    warm = (out["rain_mm"].isna() & out["snow_cm"].isna() & out["precip_mm"].notna()
            & (out["temp_mean_c"] >= 2))
    out.loc[warm, "rain_mm"] = out.loc[warm, "precip_mm"]
    out.loc[warm, "snow_cm"] = 0.0
    out["weather_imputed"] = fill | warm
    log.add("weather:impute_rain_on_warm_day", warm.sum(), len(out),
            "Rain = total precip and snow = 0 when mean temp >= 2 C (flagged weather_imputed)")

    # Snow on ground: structurally missing outside winter -> 0 for May-Oct only
    summer = out["date"].dt.month.between(5, 10) & out["snow_on_ground_cm"].isna()
    out.loc[summer, "snow_on_ground_cm"] = 0
    log.add("weather:snow_on_ground_summer_zero", summer.sum(), len(out),
            "Not reported May-Oct -> 0; winter gaps left missing")

    # Gusts: reported only above ~31 km/h -> indicator instead of imputing a number
    out["gusty_day"] = out["gust_max_kmh"].ge(config.GUST_REPORT_THRESHOLD_KMH)
    log.add("weather:gust_indicator", out["gust_max_kmh"].isna().sum(), len(out),
            "Missing gust treated as below the reporting threshold (assumption)")

    out["snow_band"] = pd.cut(out["snow_cm"], config.SNOW_BINS, labels=config.SNOW_LABELS, right=False)
    out["rain_band"] = pd.cut(out["rain_mm"], config.RAIN_BINS, labels=config.RAIN_LABELS, right=False)
    out["temp_band"] = pd.cut(out["temp_mean_c"], config.TEMP_BINS, labels=config.TEMP_LABELS, right=False)

    sev = pd.Series("Normal", index=out.index)
    for label in ["Adverse", "Severe"]:                 # Severe overrides Adverse
        r = config.ADVERSE_WEATHER_RULES[label]
        hit = (out["snow_cm"] >= r["snow_cm"]) | (out["precip_mm"] >= r["precip_mm"]) | (out["temp_mean_c"] <= r["mean_temp_max"])
        sev[hit] = label
    out["weather_severity"] = pd.Categorical(sev, categories=["Normal", "Adverse", "Severe"], ordered=True)
    return out


# ---------------------------------------------------------------- daily table
def build_daily_mode(inc: pd.DataFrame, calendar: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    """One row per date x mode. Daily grain is where weather can be joined honestly."""
    def p90(s):
        return s.quantile(0.9) if len(s) else np.nan

    g = inc.groupby(["date", "mode"])
    daily = g.agg(incidents=("code", "size"),
                  incidents_with_delay=("is_zero_delay", lambda s: (~s).sum()),
                  severe_incidents=("is_severe", "sum"),
                  diversion_incidents=("is_diversion", "sum"),
                  weather_cause_incidents=("is_weather_cause", "sum"),
                  delay_minutes=("min_delay", "sum")).reset_index()
    nd = inc[~inc["is_diversion"]].groupby(["date", "mode"])["min_delay"].sum().rename("delay_minutes_excl_diversions")
    pos = inc[inc["min_delay"] > 0].groupby(["date", "mode"])["min_delay"]
    daily = (daily.merge(nd, on=["date", "mode"], how="left")
                  .merge(pos.median().rename("median_delay_nonzero"), on=["date", "mode"], how="left")
                  .merge(pos.agg(p90).rename("p90_delay_nonzero"), on=["date", "mode"], how="left"))
    daily["delay_minutes_excl_diversions"] = daily["delay_minutes_excl_diversions"].fillna(0)

    # Complete grid: a date x mode with zero incidents must appear as 0, not vanish
    grid = pd.MultiIndex.from_product([calendar["date"], sorted(inc["mode"].unique())], names=["date", "mode"]).to_frame(index=False)
    daily = grid.merge(daily, on=["date", "mode"], how="left")
    counts = [c for c in daily.columns if c.endswith(("incidents", "minutes", "diversions"))]
    daily[counts] = daily[counts].fillna(0).astype(int)
    return (daily.merge(calendar, on="date", how="left", validate="many_to_one")
                 .merge(weather, on="date", how="left", validate="many_to_one"))


# ---------------------------------------------------------------- pipeline
def run_pipeline(write: bool = True) -> dict[str, pd.DataFrame]:
    log = CleaningLog()
    calendar = build_calendar()
    incidents = clean_incidents(load_ttc_incidents(), load_cause_codes(), calendar, log)
    weather = clean_weather(load_weather(), log)
    daily = build_daily_mode(incidents, calendar, weather)
    out = {"incidents_clean": incidents, "calendar": calendar, "weather_daily": weather, "daily_mode": daily}
    if write:
        config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        for name, frame in out.items():
            frame.to_parquet(config.PROCESSED_DIR / f"{name}.parquet", index=False)
        (config.PROCESSED_DIR / "cleaning_log.json").write_text(json.dumps(
            {"created_at": dt.datetime.now().isoformat(timespec="seconds"),
             "severe_delay_min": config.SEVERE_DELAY_MIN, "steps": log.entries}, indent=2))
    out["log"] = log.to_frame()
    return out


if __name__ == "__main__":
    res = run_pipeline()
    print(res["log"].to_string(index=False))
    for k in ["incidents_clean", "calendar", "weather_daily", "daily_mode"]:
        print(f"{k:16s} {res[k].shape}")
