"""Tests for the SQL Server layer.

- `build_tables` is tested without a database (pure pandas): keys must be unique and
  every fact row must map to a dimension row.
- The validation suite runs only if the TransitIQ database is reachable; otherwise
  it's skipped (e.g. on a computer without SQL Server).
"""

import pandas as pd
import pytest

from src.database.build import build_tables, load_parquet


@pytest.fixture(scope="module")
def tables():
    return build_tables(*load_parquet())


def test_dimension_keys_unique(tables):
    for name, key in [("dim.[date]", "date_key"), ("dim.weather", "date_key"), ("dim.mode", "mode_key"),
                      ("dim.line", "line_key"), ("dim.cause", "cause_key"), ("dim.station", "station_key")]:
        assert tables[name][key].is_unique, name


def test_every_fact_row_maps_to_dimensions(tables):
    f = tables["fact.incident"]
    assert f["date_key"].isin(tables["dim.[date]"]["date_key"]).all()
    assert f["cause_key"].notna().all() and f["cause_key"].isin(tables["dim.cause"]["cause_key"]).all()
    assert f["line_key"].dropna().isin(tables["dim.line"]["line_key"]).all()
    assert f["station_key"].dropna().isin(tables["dim.station"]["station_key"]).all()


def test_no_rows_lost_or_values_changed(tables):
    inc = load_parquet()[0]
    f = tables["fact.incident"]
    assert len(f) == len(inc)
    assert f["min_delay"].sum() == inc["min_delay"].sum()
    assert f["line_key"].isna().sum() == inc["line"].isna().sum()


def _db_available():
    try:
        from src.database.connection import connect
        with connect() as c:
            return c.execute("SELECT COUNT(*) FROM fact.incident").fetchone()[0] > 0
    except Exception:
        return False


@pytest.mark.skipif(not _db_available(), reason="TransitIQ SQL Server database not reachable")
def test_database_validation_all_pass():
    from src.database.validate import validate
    res = validate()
    failed = res[~res["passed"]]
    assert failed.empty, failed.to_string()
