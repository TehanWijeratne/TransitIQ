"""SQL Server connections for TransitIQ (Windows Authentication, no passwords stored)."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pyodbc

from src import config


def connect(database: str = config.SQL_DATABASE, autocommit: bool = False) -> pyodbc.Connection:
    """Open a pyodbc connection using Windows Authentication (Trusted_Connection).

    Windows Authentication means SQL Server trusts your Windows login, so no
    username or password ever appears in the code or config files.
    """
    conn_str = (f"DRIVER={{{config.SQL_DRIVER}}};SERVER={config.SQL_SERVER};"
                f"DATABASE={database};Trusted_Connection=yes;")
    return pyodbc.connect(conn_str, autocommit=autocommit)


def run_sql_file(conn: pyodbc.Connection, path: Path) -> int:
    """Execute a .sql script that uses `GO` batch separators (as SSMS does).

    `GO` isn't SQL. It's an instruction to tools like SSMS and sqlcmd to send
    the text so far as one batch. pyodbc doesn't understand it, so we split on
    lines containing only GO and send each batch separately.
    """
    text = Path(path).read_text(encoding="utf-8")
    batches = [b.strip() for b in re.split(r"^\s*GO\s*;?\s*$", text, flags=re.IGNORECASE | re.MULTILINE)]
    cur = conn.cursor()
    n = 0
    for batch in batches:
        if batch:
            cur.execute(batch)
            while cur.nextset():          # drain any result sets / row counts
                pass
            n += 1
    conn.commit()
    return n


def read_sql(query: str, conn: pyodbc.Connection | None = None, params: list | None = None) -> pd.DataFrame:
    """Run a SELECT and return a DataFrame."""
    own = conn is None
    conn = conn or connect()
    try:
        cur = conn.cursor()
        cur.execute(query, params or [])
        cols = [c[0] for c in cur.description]
        return pd.DataFrame.from_records(cur.fetchall(), columns=cols)
    finally:
        if own:
            conn.close()
