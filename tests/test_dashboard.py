"""Phase 9 dashboard tests.

1. Every page renders without exceptions (Streamlit AppTest, through the real navigation).
2. Every headline KPI matches its underlying source, recomputed independently here.
3. The sidebar filters change descriptive figures but never the fixed model/scenario results.
4. Evidence labels are present; data-sufficiency wording is used; station measures follow Phase 7.
5. Optional: the SQL Server backend agrees with Parquet (skipped if the database is unreachable).
"""

import re
import warnings
from datetime import date

import numpy as np
import pandas as pd
import pytest

from src import config

warnings.filterwarnings("ignore")
pytest.importorskip("streamlit")

try:
    from dashboard.components import sources
    INC = sources.load_incidents()
except Exception:                                        # processed data not built
    pytest.skip("processed data not available", allow_module_level=True)

from streamlit.testing.v1 import AppTest  # noqa: E402

PAGES = ["views/1_overview.py", "views/2_routes.py", "views/3_weather_causes.py", "views/4_temporal.py",
         "views/5_scenarios.py", "views/6_methodology.py"]
N_DAYS = 669


def _html(at) -> str:
    return "\n".join(m.value for m in at.markdown)


def _card_value(page_html: str, title: str) -> str:
    m = re.search(r'<div class="t">' + re.escape(title) + r'</div><div class="v">([^<]+)</div>', page_html)
    assert m, f"KPI card '{title}' not found"
    return m.group(1)


@pytest.fixture(scope="module")
def app():
    at = AppTest.from_file(str(config.PROJECT_ROOT / "dashboard" / "app.py"), default_timeout=300)
    at.run()
    return at


# ------------------------------------------------------------------ 1. pages render
@pytest.mark.parametrize("page", PAGES)
def test_page_renders_without_errors(app, page):
    app.switch_page(page)
    app.run()
    assert not app.exception, [e.value for e in app.exception]
    assert not app.error, [e.value for e in app.error]


# ------------------------------------------------------------------ 2. headline KPIs match sources
def test_overview_kpis_match_independent_calculation():
    f = sources.Filters()
    k = sources.headline_kpis(INC, f, include_diversions=True)
    assert f.n_days == N_DAYS
    assert k["incidents"] == len(INC) == 188_939
    assert k["incidents_per_day"] == pytest.approx(len(INC) / N_DAYS)
    assert k["delay_minutes_per_day"] == pytest.approx(INC["min_delay"].sum() / N_DAYS)
    assert k["severe_rate_pct"] == pytest.approx((INC["min_delay"] >= 30).mean() * 100)
    assert k["extreme_rate_pct"] == pytest.approx((INC["min_delay"] >= 60).mean() * 100)
    assert k["p90_delay"] == pytest.approx(INC.loc[INC["min_delay"] > 0, "min_delay"].quantile(.9))
    nd = INC[~INC["is_diversion"]]
    x = sources.headline_kpis(INC, f, include_diversions=False)
    assert x["incidents_per_day"] == pytest.approx(len(nd) / N_DAYS)
    assert x["severe_rate_pct"] == pytest.approx((nd["min_delay"] >= 30).mean() * 100)


def test_overview_displays_the_source_values(app):
    app.switch_page("views/1_overview.py")
    app.run()
    page = _html(app)
    k = sources.headline_kpis(INC, sources.Filters(), True)
    assert _card_value(page, "Incidents per day") == f"{k['incidents_per_day']:,.1f}" == "282.4"
    assert _card_value(page, "Severe incidents (30+ min)") == f"{k['severe_rate_pct']:.1f} %"
    assert "including diversions" in page                      # default scope


def test_mode_table_matches_phase3_report():
    t = sources.mode_table(INC, sources.Filters()).round(1)
    assert t.loc["bus", "incidents_per_day"] == 168.1 and t.loc["streetcar", "incidents_per_day"] == 38.7
    assert t.loc["subway", "incidents_per_day"] == 75.7 and t.loc["bus", "severe_rate_pct"] == 11.2


def test_key_finding_values_match_their_sources():
    v = sources.headline_values()
    m = config.PROJECT_ROOT / "reports" / "metrics"
    snow = pd.read_csv(m / "08_snow_summary.csv")
    extra = snow[(snow["day_type"] == "weekday") & snow["quantity"].str.startswith("Expected EXTRA")].iloc[0]
    assert v["snow_extra"] == extra["estimate"] and round(v["snow_extra"]) == 162
    assert round(v["snow_irr"], 2) == 1.89
    assert (v["storm_days_inside"], v["storm_days"]) == (5, 8)
    # recomputed from the raw processed data, independently of the metrics files
    bus = INC[INC["mode"] == "bus"]
    assert v["div_minutes_pct_bus"] == pytest.approx(bus.loc[bus["is_diversion"], "min_delay"].sum() / bus["min_delay"].sum() * 100)
    assert round(v["div_minutes_pct_bus"], 1) == 41.5 and round(v["div_records_pct_bus"], 1) == 7.3
    b30 = bus[~bus["is_diversion"] & bus["line"].notna() & (bus["min_delay"] >= 30)]        # Phase 7 population
    assert v["exactly_30_pct"] == pytest.approx((b30["min_delay"] == 30).mean() * 100) and round(v["exactly_30_pct"], 1) == 72.8
    assert round(v["overnight_or"], 2) == 2.61 and round(v["overnight_severe_pct"], 1) == 18.1
    assert round(v["freq_rho_bus"], 2) == 0.94 and round(v["extreme_rho_bus"], 2) == 0.34
    assert v["hot_days_32"] == 20 and round(v["hvac_34_plus"], 1) == 43.7
    assert round(v["backtest_cov80_bus"], 2) == 0.64 and round(v["backtest_cov95_bus"], 2) == 0.82
    assert v["heat_decision"] == "observed_only"


def test_route_and_scenario_cards_match_sources(app):
    app.switch_page("views/2_routes.py")
    app.run()
    p = sources.route_profiles_fixed()
    rk = p[(p["mode"] == "bus") & (p["data_sufficiency"] == "Rankable")]
    page = _html(app)
    assert _card_value(page, "Rankable routes") == str(len(rk)) == "133"
    assert _card_value(page, "Clearly frequent") == str((rk["frequency_level"] == "high").sum())
    assert _card_value(page, "Clearly severe") == str((rk["severity_level"] == "high").sum())
    app.switch_page("views/5_scenarios.py")
    app.run()
    page = _html(app)
    assert _card_value(page, "Extra incidents") == "+162"
    assert _card_value(page, "One storm day could see") == "212-511"


# ------------------------------------------------------------------ 3. filters never alter fixed results
def test_filters_change_descriptive_but_not_fixed_results():
    at = AppTest.from_file(str(config.PROJECT_ROOT / "dashboard" / "app.py"), default_timeout=300)
    at.run()
    at.toggle(key="f_exclude_div").set_value(True)
    at.date_input(key="f_dates").set_value((date(2025, 6, 1), date(2025, 8, 31)))
    at.run()
    page = _html(at)
    f = sources.Filters(start=date(2025, 6, 1), end=date(2025, 8, 31), include_diversions=False)
    k = sources.headline_kpis(INC, f, include_diversions=False)
    assert _card_value(page, "Incidents per day") == f"{k['incidents_per_day']:,.1f}" != "282.4"
    assert "excluding diversions" in page
    for pg, title, expected in [("views/5_scenarios.py", "Extra incidents", "+162"),
                                ("views/2_routes.py", "Rankable routes", "133")]:
        at.switch_page(pg)
        at.run()
        assert not at.exception
        assert _card_value(_html(at), title) == expected


def test_diversion_filter_semantics():
    f = sources.Filters()
    assert f.include_diversions is True                                  # default
    assert sources.apply_filters(INC, f)["is_diversion"].any()
    assert not sources.apply_filters(INC, sources.Filters(include_diversions=False))["is_diversion"].any()
    sub = sources.apply_filters(INC, sources.Filters(start=date(2026, 1, 1), modes=("subway",)))
    assert set(sub["mode"]) == {"subway"} and sub["date"].min() >= pd.Timestamp("2026-01-01")


# ------------------------------------------------------------------ 4. labels and methodology
def test_every_kpi_card_has_an_evidence_label(app):
    for pg in PAGES:
        app.switch_page(pg)
        app.run()
        cards = [m.value for m in app.markdown if 'class="tiq-card' in m.value]
        assert cards, f"no KPI cards on {pg}"
        for c in cards:
            assert re.search(r'tiq-badge tiq-(obs|mod|hyp)', c), f"unlabelled KPI card on {pg}"


def test_sufficiency_wording_not_reliability():
    assert set(sources.SUFFICIENCY.values()) == {"Rankable", "Provisional", "Insufficient data"}
    p = sources.route_profiles_fixed()
    assert set(p["data_sufficiency"]) == {"Rankable", "Provisional", "Insufficient data"}
    assert not p["profile_display"].str.startswith("Insufficient data (").any()     # no 'reliability' wording


def test_station_measures_follow_phase7_method():
    st_ = sources.station_profiles(INC).set_index("station")
    s = INC[(INC["mode"] == "subway") & (INC["station"] == "BLOOR-YONGE")]
    r = st_.loc["BLOOR-YONGE"]
    assert r["incidents_per_day"] == pytest.approx(len(s) / N_DAYS)
    assert r["over30_rate_pct"] == pytest.approx((s["min_delay"] > 30).mean() * 100)
    assert r["over30_ci_low"] <= r["over30_rate_pct"] <= r["over30_ci_high"]
    assert r["p90_delay"] == pytest.approx(s.loc[s["min_delay"] > 0, "min_delay"].quantile(.9))
    assert r["data_sufficiency"] == "Rankable"


def test_route_names_keep_leading_zeros():
    p = sources.route_profiles_fixed()
    assert {"07", "08"} <= set(p["line"])


# ------------------------------------------------------------------ 5. optional SQL backend
def test_sql_backend_matches_parquet():
    try:
        sql = sources.mode_table_sql(include_diversions=True)
    except Exception as e:
        pytest.skip(f"SQL Server not reachable: {e}")
    pq = sources.mode_table(INC, sources.Filters())
    for col in ["incidents", "incidents_per_day", "median_delay", "p90_delay", "severe_rate_pct"]:
        np.testing.assert_allclose(sql.loc[pq.index, col].astype(float), pq[col].astype(float), rtol=1e-9)
