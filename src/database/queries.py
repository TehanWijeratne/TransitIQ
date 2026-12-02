"""Run the named analytical queries in sql/analytical_queries.sql from Python.

Each query in that file starts with a marker line `-- @query: <name>` and ends at
the next `GO`. Keeping the SQL in a .sql file (not in Python strings) means the
same query runs unchanged in SSMS, in notebooks and later in the dashboard.

    from src.database.queries import list_queries, run_query
    run_query("Q5_snow_bands_winter")
"""

from __future__ import annotations

import re

import pandas as pd

from src import config
from src.database.connection import read_sql

_PATTERN = re.compile(r"-- @query: (\S+)\n(.*?)(?=^GO\s*$)", flags=re.S | re.M)


def load_queries() -> dict[str, str]:
    text = (config.SQL_DIR / "analytical_queries.sql").read_text(encoding="utf-8")
    return {name: sql.strip() for name, sql in _PATTERN.findall(text)}


def list_queries() -> list[str]:
    return list(load_queries())


def run_query(name: str, conn=None) -> pd.DataFrame:
    queries = load_queries()
    if name not in queries:
        raise KeyError(f"Unknown query '{name}'. Available: {', '.join(queries)}")
    return read_sql(queries[name], conn)
