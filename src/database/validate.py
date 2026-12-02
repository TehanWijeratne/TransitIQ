"""Validate the SQL Server database against the Phase 2 Parquet outputs.

    python -m src.database.validate

Why validate? Loading data moves it between systems with different type rules
(pandas NaN vs SQL NULL, float vs DECIMAL, bool vs BIT). A silent mismatch
would make the dashboard disagree with the analysis. Each check compares a SQL
result with the same quantity computed in Python, and must match exactly
(counts) or within 1e-6 (averages and percentiles).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src import config
from src.analytics.kpis import kpi_table
from src.database.build import load_parquet
from src.database.connection import connect, read_sql

TOL = 1e-6


class Checks:
    def __init__(self):
        self.rows = []

    def add(self, group: str, name: str, expected, actual, tol: float | None = None):
        if tol is None:
            ok = expected == actual
        else:
            ok = bool(np.all(np.abs(np.asarray(expected, float) - np.asarray(actual, float)) <= tol))
        self.rows.append({"group": group, "check": name, "expected": expected, "actual": actual, "passed": bool(ok)})

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows)


def validate() -> pd.DataFrame:
    inc, cal, wx, daily = load_parquet()
    ck = Checks()
    with connect() as c:
        q = lambda sql: read_sql(sql, c)

        # ---- 1. row counts ----
        expected_rows = {"dim.[date]": len(cal), "dim.weather": len(wx), "dim.mode": inc["mode"].nunique(),
                         "dim.line": inc.dropna(subset=["line"])[["mode", "line"]].drop_duplicates().shape[0],
                         "dim.cause": inc["code"].nunique(dropna=False), "dim.station": inc["station"].nunique(),
                         "fact.incident": len(inc), "fact.daily_mode": len(daily)}
        for t, n in expected_rows.items():
            ck.add("row counts", t, n, int(q(f"SELECT COUNT(*) AS n FROM {t}")["n"][0]))

        # ---- 2. relationships: orphan rows (should be impossible with FKs, but we verify) ----
        for fk, dim, key in [("date_key", "dim.[date]", "date_key"), ("mode_key", "dim.mode", "mode_key"),
                             ("line_key", "dim.line", "line_key"), ("cause_key", "dim.cause", "cause_key"),
                             ("station_key", "dim.station", "station_key")]:
            n = q(f"SELECT COUNT(*) AS n FROM fact.incident f LEFT JOIN {dim} d ON d.{key} = f.{fk} "
                  f"WHERE f.{fk} IS NOT NULL AND d.{key} IS NULL")["n"][0]
            ck.add("relationships", f"fact.incident.{fk} orphans", 0, int(n))
        ck.add("relationships", "dim.weather dates without dim.date", 0,
               int(q("SELECT COUNT(*) n FROM dim.weather w LEFT JOIN dim.[date] d ON d.date_key=w.date_key WHERE d.date_key IS NULL")["n"][0]))
        ck.add("relationships", "subway line keys point to subway lines", 0,
               int(q("SELECT COUNT(*) n FROM fact.incident f JOIN dim.line l ON l.line_key=f.line_key WHERE l.mode_key<>f.mode_key")["n"][0]))
        ck.add("relationships", "stations only on subway incidents", 0,
               int(q("SELECT COUNT(*) n FROM fact.incident WHERE station_key IS NOT NULL AND mode_key<>3")["n"][0]))
        fks = q("SELECT COUNT(*) n FROM sys.foreign_keys WHERE is_not_trusted=1 OR is_disabled=1")["n"][0]
        ck.add("relationships", "foreign keys untrusted or disabled", 0, int(fks))

        # ---- 3. NULLs: SQL NULLs must equal pandas missing values ----
        nulls = q("SELECT SUM(CASE WHEN line_key IS NULL THEN 1 ELSE 0 END) line, SUM(CASE WHEN station_key IS NULL THEN 1 ELSE 0 END) station, "
                  "SUM(CASE WHEN bound IS NULL THEN 1 ELSE 0 END) bound FROM fact.incident").iloc[0]
        for col, sqlcol in [("line", "line"), ("station", "station"), ("bound", "bound")]:
            ck.add("nulls", f"incident {col} missing", int(inc[col].isna().sum()), int(nulls[sqlcol]))
        ck.add("nulls", "incidents with NULL cause code", int(inc["code"].isna().sum()),
               int(q("SELECT COUNT(*) n FROM fact.incident f JOIN dim.cause c ON c.cause_key=f.cause_key WHERE c.code IS NULL")["n"][0]))
        ck.add("nulls", "dates with holiday_name", int(cal["holiday_name"].notna().sum()),
               int(q("SELECT COUNT(holiday_name) n FROM dim.[date]")["n"][0]))
        for col in ["snow_on_ground_cm", "gust_max_kmh"]:
            ck.add("nulls", f"weather {col} missing", int(wx[col].isna().sum()), int(q(f"SELECT SUM(CASE WHEN {col} IS NULL THEN 1 ELSE 0 END) n FROM dim.weather")["n"][0]))
        ck.add("nulls", "daily median_delay_nonzero missing", int(daily["median_delay_nonzero"].isna().sum()),
               int(q("SELECT SUM(CASE WHEN median_delay_nonzero IS NULL THEN 1 ELSE 0 END) n FROM fact.daily_mode")["n"][0]))

        # ---- 4. aggregates: totals and flag counts ----
        s = q("SELECT SUM(CAST(min_delay AS BIGINT)) d, SUM(CAST(min_gap AS BIGINT)) g, SUM(CAST(is_severe AS INT)) sev, "
              "SUM(CAST(is_diversion AS INT)) dv, SUM(CAST(is_zero_delay AS INT)) z, SUM(CAST(is_peak AS INT)) pk, "
              "SUM(CAST(is_weather_cause AS INT)) wx, SUM(CAST(is_replacement_bus AS INT)) rb, SUM(CAST(flag_gap_lt_delay AS INT)) gl FROM fact.incident").iloc[0]
        for label, py, sq in [("sum min_delay", inc["min_delay"].sum(), s["d"]), ("sum min_gap", inc["min_gap"].sum(), s["g"]),
                              ("is_severe count", inc["is_severe"].sum(), s["sev"]), ("is_diversion count", inc["is_diversion"].sum(), s["dv"]),
                              ("is_zero_delay count", inc["is_zero_delay"].sum(), s["z"]), ("is_peak count", inc["is_peak"].sum(), s["pk"]),
                              ("is_weather_cause count", inc["is_weather_cause"].sum(), s["wx"]),
                              ("is_replacement_bus count", inc["is_replacement_bus"].sum(), s["rb"]),
                              ("flag_gap_lt_delay count", inc["flag_gap_lt_delay"].sum(), s["gl"])]:
            ck.add("aggregates", label, int(py), int(sq))
        sev_sql = q("SELECT severity, COUNT(*) n FROM fact.incident GROUP BY severity").set_index("severity")["n"]
        sev_py = inc["severity"].astype(str).value_counts()
        ck.add("aggregates", "severity band counts identical", True, bool(sev_py.sort_index().equals(sev_sql.sort_index())))

        per_line_sql = q("SELECT m.mode_name, l.line_name, COUNT(*) n, SUM(CAST(f.min_delay AS BIGINT)) d FROM fact.incident f "
                         "JOIN dim.line l ON l.line_key=f.line_key JOIN dim.mode m ON m.mode_key=f.mode_key GROUP BY m.mode_name, l.line_name")
        per_line_py = inc.dropna(subset=["line"]).groupby(["mode", "line"]).agg(n=("code", "size"), d=("min_delay", "sum")).reset_index()
        merged = per_line_py.merge(per_line_sql, left_on=["mode", "line"], right_on=["mode_name", "line_name"], how="outer", suffixes=("_py", "_sql"))
        ck.add("aggregates", "per-line incident counts & minutes identical (all lines)", 0,
               int(((merged["n_py"] != merged["n_sql"]) | (merged["d_py"] != merged["d_sql"])).sum()))
        per_day_sql = q("SELECT d.full_date, m.mode_name, f.incidents FROM fact.daily_mode f JOIN dim.[date] d ON d.date_key=f.date_key "
                        "JOIN dim.mode m ON m.mode_key=f.mode_key")
        per_day_sql["full_date"] = pd.to_datetime(per_day_sql["full_date"])
        m2 = daily[["date", "mode", "incidents"]].merge(per_day_sql, left_on=["date", "mode"], right_on=["full_date", "mode_name"])
        ck.add("aggregates", "daily_mode rows matching on date x mode", len(daily), len(m2))
        ck.add("aggregates", "daily_mode incident counts differing", 0, int((m2["incidents_x"] != m2["incidents_y"]).sum()))
        ck.add("aggregates", "daily_mode total = incident total", len(inc), int(q("SELECT SUM(incidents) n FROM fact.daily_mode")["n"][0]))
        wsum = q("SELECT SUM(temp_mean_c) t, SUM(rain_mm) r, SUM(snow_cm) s, SUM(precip_mm) p FROM dim.weather").iloc[0]
        ck.add("aggregates", "weather sums (temp, rain, snow, precip)",
               [round(wx[c].sum(), 1) for c in ["temp_mean_c", "rain_mm", "snow_cm", "precip_mm"]],
               [round(float(wsum[c]), 1) for c in ["t", "r", "s", "p"]], tol=0.05)

        # ---- 5. KPI views vs src/analytics/kpis.py ----
        metrics = ["incidents", "incidents_per_day", "delay_minutes", "mean_delay", "median_delay", "p90_delay",
                   "p95_delay", "max_delay", "severe_rate_pct", "zero_delay_pct"]
        v = q("SELECT * FROM kpi.vw_mode_kpis")
        for scope, excl in [("All incidents", False), ("Excluding diversions", True)]:
            py = pd.concat([kpi_table(inc, "mode", exclude_diversions=excl), kpi_table(inc, exclude_diversions=excl).rename(index={"network": "Network"})])
            sq = v[v["scope"] == scope].set_index("mode_name").loc[py.index, metrics].astype(float)
            ck.add("KPI views", f"vw_mode_kpis vs Python ({scope}): max abs difference", 0.0,
                   float(np.abs(py[metrics].astype(float).values - sq.values).max()), tol=TOL)
        vl = q("SELECT * FROM kpi.vw_line_kpis WHERE scope = 'Excluding diversions'")
        pyl = kpi_table(inc.dropna(subset=["line"]), ["mode", "line"], exclude_diversions=True).reset_index()
        ml = pyl.merge(vl, left_on=["mode", "line"], right_on=["mode_name", "line_name"], suffixes=("_py", "_sql"))
        ck.add("KPI views", "vw_line_kpis lines matched", len(pyl), len(ml))
        diffs = [np.nanmax(np.abs(ml[f"{m}_py"].astype(float) - ml[f"{m}_sql"].astype(float))) for m in metrics]
        ck.add("KPI views", "vw_line_kpis vs Python: max abs difference (all metrics, all lines)", 0.0, float(np.nanmax(diffs)), tol=TOL)
        vs = q("SELECT station_name, incidents, median_delay, p90_delay FROM kpi.vw_station_kpis")
        pys = kpi_table(inc.dropna(subset=["station"]), "station").reset_index()
        ms = pys.merge(vs, left_on="station", right_on="station_name", suffixes=("_py", "_sql"))
        ck.add("KPI views", "vw_station_kpis vs Python: max abs difference", 0.0,
               float(max(np.abs(ms["incidents_py"] - ms["incidents_sql"]).max(),
                         np.nanmax(np.abs(ms["median_delay_py"] - ms["median_delay_sql"].astype(float))),
                         np.nanmax(np.abs(ms["p90_delay_py"] - ms["p90_delay_sql"].astype(float))))), tol=TOL)
        vm = q("SELECT mode_name, SUM(incidents) n, SUM(delay_minutes_excl_diversions) d FROM kpi.vw_monthly_mode GROUP BY mode_name").set_index("mode_name")
        nd = inc[~inc["is_diversion"]].groupby("mode")["min_delay"].sum()
        ck.add("KPI views", "vw_monthly_mode totals = incident totals (count and excl-diversion minutes)", True,
               bool((vm["n"] == inc.groupby("mode").size()).all() and (vm["d"] == nd).all()))
    return ck.frame()


if __name__ == "__main__":
    res = validate()
    out = config.PROJECT_ROOT / "reports" / "metrics" / "05_sql_validation.csv"
    res.to_csv(out, index=False)
    with pd.option_context("display.max_colwidth", 70, "display.width", 200):
        print(res.to_string(index=False))
    print(f"\n{res['passed'].sum()} / {len(res)} checks passed -> {out}")
