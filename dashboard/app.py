"""TransitIQ dashboard: entry point.

    streamlit run dashboard/app.py          (from the project root, with the venv active)

Optional: set TRANSITIQ_DATA_BACKEND=sql to read the by-mode KPI table from the SQL Server
views (default: Parquet, so the app runs without SQL Server).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="TransitIQ | Urban Transit Intelligence", page_icon=":material/train:", layout="wide",
                   initial_sidebar_state="collapsed")

from dashboard.components import ui  # noqa: E402

PAGES = [  # (file, nav label, slug)
    ("views/1_overview.py", "Overview", "overview"),
    ("views/2_routes.py", "Routes", "routes"),
    ("views/3_weather_causes.py", "Weather & Causes", "weather"),
    ("views/4_temporal.py", "Temporal", "temporal"),
    ("views/5_scenarios.py", "Scenarios", "scenarios"),
    ("views/6_methodology.py", "Data & Methodology", "methodology"),
]
pages = [st.Page(p, title=t, default=(i == 0)) for i, (p, t, _) in enumerate(PAGES)]
current = st.navigation(pages, position="hidden")
active = next(s for pg, (_, _, s) in zip(pages, PAGES) if pg.title == current.title)

ui.inject_css(active)
ui.topbar(pages, [s for _, _, s in PAGES])
ui.filter_bar()
with st.container(key="tiq-content"):
    current.run()
