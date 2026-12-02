"""Load the raw TransitIQ files into pandas, faithfully.

These functions do *loading*, not *cleaning*:
- every value is kept as published (all columns read as text first)
- the only changes are mechanical ones needed to read the files correctly
  (column names, file encoding)

Cleaning decisions (duplicates, outliers, label fixes) belong to Phase 2
(src/data/clean.py), where each one is documented.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
MODES = ("bus", "streetcar", "subway")


def load_ttc_incidents(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Stack the three TTC delay files into one table with a `mode` column.

    Why read everything as `str`?
        If pandas guesses types, it silently converts values: an empty `Bound`
        becomes NaN, "0" vehicles become numbers, etc. Reading as text first means
        *we* decide each conversion and can count what failed to convert.

    Why keep_default_na=False?
        pandas treats strings like "NA" or "None" as missing by default. We only
        want truly empty cells to be missing, so we convert "" to NA ourselves.
    """
    frames = []
    for mode in MODES:
        df = pd.read_csv(raw_dir / "ttc" / f"ttc_{mode}_delays_2025plus.csv",
                         dtype=str, keep_default_na=False)
        df.insert(0, "mode", mode)
        frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    return out.replace("", pd.NA)


def _fix_double_encoding(text: str) -> str:
    """Repair text that was UTF-8 encoded twice ("mojibake").

    Example: the en dash "–" is stored as the bytes of "â\\x80\\x93". Encoding that
    string back to latin-1 recovers the original UTF-8 bytes, which we decode
    properly. Strings that are already fine raise an error and are returned unchanged.
    """
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def load_cause_codes(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Combine the three published code-description tables (one row per code)."""
    frames = []
    for mode in MODES:
        df = pd.read_csv(raw_dir / "ttc" / f"ttc_{mode}_codes.csv", dtype=str, encoding="utf-8")
        df = df.rename(columns={"CODE": "code", "DESCRIPTION": "description"})[["code", "description"]]
        df["description"] = df["description"].map(_fix_double_encoding).str.strip()
        df["table_mode"] = mode
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def load_weather(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Stack the ECCC daily weather files for Toronto Pearson (TORONTO INTL A).

    encoding="utf-8-sig" removes the invisible byte-order mark (BOM) at the start
    of ECCC files, which would otherwise corrupt the first column name.
    """
    files = sorted((raw_dir / "weather").glob("eccc_pearson_daily_*.csv"))
    df = pd.concat([pd.read_csv(f, encoding="utf-8-sig") for f in files], ignore_index=True)
    df["Date/Time"] = pd.to_datetime(df["Date/Time"])
    return df
