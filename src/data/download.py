"""Download the raw TransitIQ data files from their official sources.

Why a script instead of clicking "Download"?
    Reproducibility. Anyone who clones the project can rebuild data/raw/
    with one command, and the exact source URLs are recorded in code.

Usage (from the project root, with the venv active):
    python -m src.data.download            # skips files that already exist
    python -m src.data.download --force    # re-downloads everything

Raw files are never edited after download. All cleaning writes to data/processed/.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"

CKAN = "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset"
ECCC = (
    "https://climate.weather.gc.ca/climate_data/bulk_data_e.html"
    "?format=csv&stationID={station}&Year={year}&Month=1&Day=1&timeframe=2&submit=Download+Data"
)
PEARSON_STATION_ID = 51459  # TORONTO INTL A, climate ID 6158731

# (relative path inside data/raw, source URL)
FILES: list[tuple[str, str]] = [
    ("ttc/ttc_bus_delays_2025plus.csv",
     f"{CKAN}/e271cdae-8788-4980-96ce-6a5c95bc6618/resource/b5725365-9252-4bfe-b6f4-cda7ddf74341/download/ttc-bus-delay-data-since-2025.csv"),
    ("ttc/ttc_streetcar_delays_2025plus.csv",
     f"{CKAN}/b68cb71b-44a7-4394-97e2-5d2f41462a5d/resource/cf2fdd12-6f0e-4644-aae7-0bbfc31df031/download/ttc-streetcar-delay-data-since-2025.csv"),
    ("ttc/ttc_subway_delays_2025plus.csv",
     f"{CKAN}/996cfe8d-fb35-40ce-b569-698d51fc683b/resource/0b6e5c52-e993-46d6-8d74-8602ee224457/download/ttc-subway-delay-data-since-2025.csv"),
    ("ttc/ttc_bus_codes.csv",
     f"{CKAN}/e271cdae-8788-4980-96ce-6a5c95bc6618/resource/874ae66c-9f6f-443f-91e0-1d37d416e0d8/download/code-descriptions.csv"),
    ("ttc/ttc_streetcar_codes.csv",
     f"{CKAN}/b68cb71b-44a7-4394-97e2-5d2f41462a5d/resource/06d13be4-a8b7-4365-ac68-2169de8e0630/download/code-descriptions.csv"),
    ("ttc/ttc_subway_codes.csv",
     f"{CKAN}/996cfe8d-fb35-40ce-b569-698d51fc683b/resource/b2d8f5e0-0997-46b5-8abd-caa685a0290b/download/code-descriptions.csv"),
    ("weather/eccc_pearson_daily_2025.csv", ECCC.format(station=PEARSON_STATION_ID, year=2025)),
    ("weather/eccc_pearson_daily_2026.csv", ECCC.format(station=PEARSON_STATION_ID, year=2026)),
]


def download(force: bool = False) -> None:
    manifest = []
    for rel_path, url in FILES:
        target = RAW_DIR / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and not force:
            print(f"skip (exists)  {rel_path}")
        else:
            print(f"downloading    {rel_path}")
            with urllib.request.urlopen(url, timeout=120) as resp:
                target.write_bytes(resp.read())
        manifest.append({"file": rel_path, "url": url, "bytes": target.stat().st_size})

    # A manifest records what was downloaded and when: the data "snapshot".
    (RAW_DIR / "download_manifest.json").write_text(json.dumps(
        {"downloaded_at": dt.datetime.now().isoformat(timespec="seconds"), "files": manifest},
        indent=2))
    print(f"done: {len(manifest)} files in {RAW_DIR}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="re-download existing files")
    download(force=parser.parse_args().force)
