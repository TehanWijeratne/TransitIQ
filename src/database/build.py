"""Build the TransitIQ SQL Server database from the Phase 2 Parquet outputs.

    python -m src.database.build

Steps (each one is idempotent: re-running gives the same database):
    1. Create database TransitIQ if it doesn't exist (other databases are never touched)
    2. sql/schema.sql        drop + recreate schemas, tables, keys, constraints, indexes
    3. Load dimensions       keys assigned here, deterministically (sorted values)
    4. Load facts            incident rows mapped to dimension keys
    5. sql/data_loading.sql  rebuild indexes, refresh statistics
    6. sql/views.sql         KPI views

Principle: NO new cleaning happens here. Values are copied from the Parquet files
exactly; the only work is splitting them into dimension and fact tables.
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd

from src import config
from src.database.connection import connect, run_sql_file

MODE_KEYS = {"bus": 1, "streetcar": 2, "subway": 3}


def _date_key(s: pd.Series) -> pd.Series:
    return (s.dt.year * 10000 + s.dt.month * 100 + s.dt.day).astype(int)


def _records(df: pd.DataFrame) -> list[tuple]:
    """Convert a DataFrame to plain Python tuples pyodbc can send.

    pandas uses NaN / NA / numpy types; the ODBC driver expects None and native
    Python types. Converting here is a type change only, not a value change.
    """
    out = df.astype(object).where(df.notna(), None)
    def conv(v):
        if isinstance(v, (np.integer,)):
            return int(v)
        if isinstance(v, (np.floating,)):
            return float(v)
        if isinstance(v, (np.bool_,)):
            return bool(v)
        if isinstance(v, pd.Timestamp):
            return v.to_pydatetime()
        return v
    return [tuple(conv(v) for v in row) for row in out.itertuples(index=False, name=None)]


def insert(conn, table: str, df: pd.DataFrame) -> int:
    """Bulk insert with fast_executemany (sends rows in large batches instead of one by one)."""
    cols = ", ".join(f"[{c}]" for c in df.columns)
    marks = ", ".join("?" for _ in df.columns)
    cur = conn.cursor()
    cur.fast_executemany = True
    rows = _records(df)
    for i in range(0, len(rows), 20_000):
        cur.executemany(f"INSERT INTO {table} ({cols}) VALUES ({marks})", rows[i:i + 20_000])
    conn.commit()
    return len(rows)


def build_tables(inc: pd.DataFrame, cal: pd.DataFrame, wx: pd.DataFrame, daily: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Split the cleaned data into star-schema tables (pure pandas, no database needed, so it's testable)."""
    dim_date = pd.DataFrame({
        "date_key": _date_key(cal["date"]), "full_date": cal["date"].dt.date, "year": cal["year"], "month": cal["month"],
        "year_month": cal["year_month"], "weekday_num": cal["weekday_num"], "weekday_name": cal["weekday"],
        "is_weekend": cal["is_weekend"], "season": cal["season"], "is_holiday": cal["is_holiday"],
        "holiday_name": cal["holiday_name"], "is_statutory": cal["is_statutory"], "day_type": cal["day_type"]})

    dim_weather = wx.assign(date_key=_date_key(wx["date"])).drop(columns="date")
    for c in ["snow_band", "rain_band", "temp_band", "weather_severity"]:
        dim_weather[c] = dim_weather[c].astype(str)
    dim_weather = dim_weather[["date_key"] + [c for c in dim_weather.columns if c != "date_key"]]

    dim_mode = pd.DataFrame({"mode_key": list(MODE_KEYS.values()), "mode_name": list(MODE_KEYS)})

    lines = (inc.dropna(subset=["line"]).groupby(["mode", "line"], as_index=False)
                .agg(route_id=("route_id", "first"), route_type=("route_type", "first")))
    lines["mode_key"] = lines["mode"].map(MODE_KEYS)
    lines = lines.sort_values(["mode_key", "line"]).reset_index(drop=True)
    lines["line_key"] = np.arange(1, len(lines) + 1)
    dim_line = lines[["line_key", "mode_key", "line", "route_id", "route_type"]].rename(columns={"line": "line_name"})

    causes = (inc.groupby("code", dropna=False, as_index=False)
                 .agg(cause_description=("cause_description", "first"), cause_family=("cause_family", "first"),
                      code_documented=("code_documented", "first")))
    causes = causes.sort_values("code", na_position="last").reset_index(drop=True)
    causes["cause_key"] = np.arange(1, len(causes) + 1)
    dim_cause = causes[["cause_key", "code", "cause_description", "cause_family", "code_documented"]]

    stations = sorted(inc["station"].dropna().unique())
    dim_station = pd.DataFrame({"station_key": np.arange(1, len(stations) + 1), "station_name": stations})

    # ---- fact.incident: replace text attributes by keys ----
    f = inc.copy()
    f["date_key"] = _date_key(f["date"])
    f["mode_key"] = f["mode"].map(MODE_KEYS)
    f = f.merge(lines[["mode", "line", "line_key"]], on=["mode", "line"], how="left")
    code_to_key = dict(zip(causes["code"].fillna("<NULL>"), causes["cause_key"]))
    f["cause_key"] = f["code"].fillna("<NULL>").map(code_to_key)
    f["station_key"] = f["station"].map(dict(zip(dim_station["station_name"], dim_station["station_key"])))
    f["severity"] = f["severity"].astype(str)
    fact_incident = f[["date_key", "mode_key", "line_key", "cause_key", "station_key", "timestamp", "hour", "service_period",
                       "is_peak", "location_raw", "bound", "vehicle", "min_delay", "min_gap", "severity", "is_zero_delay",
                       "is_severe", "is_diversion", "is_weather_cause", "is_event_cause", "is_replacement_bus",
                       "flag_gap_lt_delay"]].rename(columns={"timestamp": "incident_ts"})
    fact_incident["line_key"] = fact_incident["line_key"].astype("Int64")
    fact_incident["station_key"] = fact_incident["station_key"].astype("Int64")

    fact_daily = daily[["date", "mode", "incidents", "incidents_with_delay", "severe_incidents", "diversion_incidents",
                        "weather_cause_incidents", "delay_minutes", "delay_minutes_excl_diversions",
                        "median_delay_nonzero", "p90_delay_nonzero"]].copy()
    fact_daily.insert(0, "date_key", _date_key(fact_daily.pop("date")))
    fact_daily.insert(1, "mode_key", fact_daily.pop("mode").map(MODE_KEYS))

    return {"dim.[date]": dim_date, "dim.weather": dim_weather, "dim.mode": dim_mode, "dim.line": dim_line,
            "dim.cause": dim_cause, "dim.station": dim_station, "fact.incident": fact_incident, "fact.daily_mode": fact_daily}


def load_parquet() -> tuple[pd.DataFrame, ...]:
    P = config.PROCESSED_DIR
    return (pd.read_parquet(P / "incidents_clean.parquet"), pd.read_parquet(P / "calendar.parquet"),
            pd.read_parquet(P / "weather_daily.parquet"), pd.read_parquet(P / "daily_mode.parquet"))


def build() -> dict[str, int]:
    t0 = time.time()
    with connect("master", autocommit=True) as master:       # CREATE DATABASE can't run inside a transaction
        master.execute(f"IF DB_ID('{config.SQL_DATABASE}') IS NULL CREATE DATABASE [{config.SQL_DATABASE}];")
        # SIMPLE recovery: the database is fully rebuildable from Parquet, so point-in-time
        # restore isn't needed, and the transaction log doesn't keep growing with each rebuild.
        master.execute(f"ALTER DATABASE [{config.SQL_DATABASE}] SET RECOVERY SIMPLE;")
    print(f"[1/6] database {config.SQL_DATABASE} on {config.SQL_SERVER} ready")

    with connect() as conn:
        run_sql_file(conn, config.SQL_DIR / "schema.sql")
        print("[2/6] schema created")
        tables = build_tables(*load_parquet())
        counts = {}
        for name, df in tables.items():                     # dimensions first (facts reference them)
            counts[name] = insert(conn, name, df)
            print(f"[3-4/6] loaded {name:16s} {counts[name]:>8,} rows")
        run_sql_file(conn, config.SQL_DIR / "data_loading.sql")
        print("[5/6] indexes rebuilt, statistics updated")
        run_sql_file(conn, config.SQL_DIR / "views.sql")
        print("[6/6] KPI views created")
    print(f"done in {time.time() - t0:.0f}s")
    return counts


if __name__ == "__main__":
    build()
