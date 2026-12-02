import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from dashboard.components import charts, data, sources, theme, ui  # noqa: E402
from src.scenarios import weather  # noqa: E402
from src.scenarios.common import DESCRIPTIVE, HYPOTHETICAL, MODEL, MODERATE, OBSERVED, STRONG  # noqa: E402

ui.page_header("Scenario Explorer",
               "Four scenarios that only use what the data can support. Each one says what kind of number it shows and how far "
               "it can be trusted. None of them estimates the effect of an intervention.")
inc = ui.guard_data()
v = data.headline_values()


def assumptions_box(r) -> None:
    with st.expander("Assumptions and limitations"):
        st.markdown("**Assumptions**\n" + "\n".join(f"- {a}" for a in r.assumptions))
        st.markdown("**Limitations**\n" + "\n".join(f"- {x}" for x in r.limitations))
        if r.seed is not None:
            st.caption(f"Random seed {r.seed}: re-running gives identical numbers.")


with ui.panel("sc-scope"):
    ui.banner("Scenarios use the full Jan 2025 - Oct 2026 analysis and are <b>not affected by the filter bar</b>. "
              "Inputs are limited to the range seen in the data.")
with st.container(key="tiq-tabs"):
    t_snow, t_heat, t_route, t_div = st.tabs(["Heavy snow", "Extreme heat", "Route disruption", "Diversions"])

# ================================================================== heavy snow
with t_snow:
    with ui.panel("snow-q"):
        with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute", key="ph-snow-q"):
            st.markdown(f'<div class="tiq-ph"><div class="pt">Heavy snow and bus incidents</div>{ui.badge(MODEL, STRONG, fixed=True)}'
                        '<div class="sub">How many bus incidents does a heavy-snow day (10 cm+) bring, compared with otherwise '
                        'similar winter days?</div></div>', unsafe_allow_html=True)
            day_type = st.segmented_control("Day type", ["weekday", "weekend"], default="weekday", required=True,
                                            format_func=str.title, label_visibility="collapsed", key="sn_day")
        month_names = {12: "Dec", 1: "Jan", 2: "Feb", 3: "Mar"}
        months = st.pills("Winter months used for the comparable days", list(month_names), selection_mode="multi",
                          default=list(month_names), format_func=month_names.get, key="sn_months")
    if not months:
        with ui.panel("snow-warn"):
            st.warning("Choose at least one month.")
    else:
        r = None
        try:
            r = data.snow_scenario(day_type, tuple(sorted(months)))
        except ValueError as e:
            with ui.panel("snow-warn"):
                st.warning(f"{e}. Choose more months.")
        if r is not None:
            s = r.tables["summary"].set_index("quantity")
            base = s.loc["Expected incidents, comparable ordinary day"]
            snow = s.loc["Expected incidents, same days with heavy snow"]
            extra = s.loc["Expected EXTRA incidents on a heavy-snow day"]
            one = r.tables["summary"].query("uncertainty_layer == '1+2+3. all sources'").iloc[0]
            sd = r.tables["storm_days"]
            left, right = st.columns([1.1, 1], gap=None)
            with left:
                with ui.panel("snow-kpis"):
                    c = st.columns(4, gap=None)
                    with c[0]:
                        ui.kpi_card("Comparable ordinary day", f"{base['estimate']:.0f}", MODEL,
                                    rng=f"95 %: {base['low_95']:.0f}-{base['high_95']:.0f}", sub="Expected bus incidents")
                    with c[1]:
                        ui.kpi_card("Same days with heavy snow", f"{snow['estimate']:.0f}", MODEL,
                                    rng=f"95 %: {snow['low_95']:.0f}-{snow['high_95']:.0f}", sub="Expected bus incidents")
                    with c[2]:
                        ui.kpi_card("Extra incidents", f"+{extra['estimate']:.0f}", MODEL,
                                    rng=f"95 %: {extra['low_95']:.0f}-{extra['high_95']:.0f}", sub="Expected difference")
                    with c[3]:
                        ui.kpi_card("One storm day could see", f"{one['low_95']:.0f}-{one['high_95']:.0f}", MODEL,
                                    rng="95 % range, all sources", sub=f"Central value {one['estimate']:.0f}")
                with ui.panel("snow-ladder"):
                    ui.panel_header("Three sources of uncertainty, added one at a time", "snow-ladder", ui.badge(MODEL),
                                    sub="Thin line = 95 %, thick = 80 %")
                    lad = r.tables["summary"].copy()
                    lad["label"] = ["Expected: ordinary day", "Expected: heavy snow", "Expected: extra incidents",
                                    "One storm day: day-to-day variation", "+ model uncertainty", "+ few-storms uncertainty",
                                    f"Check: the {len(sd)} real storms (min-max)"]
                    st.plotly_chart(charts.interval_rows(lad, "label", "estimate", "low_95", "high_95", "low_80", "high_80",
                                                         xtitle="bus incidents"), width="stretch", config=charts.CONFIG, theme=None)
                with ui.panel("snow-days"):
                    ui.panel_header(f"The {len(sd)} observed heavy-snow days", "snow-days", ui.badge(OBSERVED) + ui.badge(MODEL))
                    st.plotly_chart(charts.storm_days(sd), width="stretch", config=charts.CONFIG, theme=None)
            with right:
                with ui.panel("snow-layers"):
                    ui.panel_header("What each layer means", "snow-layers", ui.badge(MODEL))
                    irr = r.tables["irr"]
                    ui.cat_list([("Model uncertainty", "small", "1", theme.GREEN),
                                 ("Normal day-to-day variation", "largest for one day", "2", theme.LIME),
                                 ("Few observed storms", "widens the effect size", "3", theme.INK)])
                    st.markdown(
                        "1. **Model uncertainty**: the model's coefficients are estimates. On its own this is small: the expected "
                        "storm-day count is fairly well pinned down.\n"
                        "2. **Normal day-to-day variation**: even with known averages, daily counts scatter. This is the main reason a "
                        "single storm day is hard to call.\n"
                        "3. **Few observed storms**: the snow effect is re-estimated by resampling the 8 storms. It mostly widens the "
                        f"*size of the effect* (x{irr.iloc[1]['low_95']:.2f} to x{irr.iloc[1]['high_95']:.2f}, vs the model's own "
                        f"x{irr.iloc[0]['low_95']:.2f} to x{irr.iloc[0]['high_95']:.2f}).")
                    ui.banner(f"<b>Reality check:</b> only <b>{int(sd['inside_95_interval'].sum())} of {len(sd)}</b> real storm days fell "
                              f"inside the model's 95 % interval. Storms vary more than ordinary days, so quote the widest range and "
                              f"treat it as approximate. Record storms can exceed it.", "warn")
                    with st.expander("Heavy-snow effect estimated four ways, and the aftermath"):
                        ui.table(irr, [("method", "Method", None, "l"), ("IRR", "Multiplier", "{:.2f}", "r"),
                                       ("low_95", "Low", "{:.2f}", "r"), ("high_95", "High", "{:.2f}", "r")], wrap=True)
                        af = r.tables["aftermath"].iloc[0]
                        st.markdown(f"**Aftermath** (2 days after 10 cm+): multiplier {af['IRR']:.2f}, about +{af['estimate']:.0f} "
                                    f"incidents per day [{af['low_95']:.0f} to {af['high_95']:.0f}]. Weaker than Phase 4's 1.20 because "
                                    "this model already uses yesterday's count.")
                with ui.panel("snow-hyp"):
                    ui.panel_header("If a winter had N heavy-snow days like this...", "snow-hyp", ui.badge(HYPOTHETICAL))
                    n = st.slider("Number of heavy-snow days (your assumption)", 0, 30, 4, key="sn_n")
                    ar = weather.storm_season_arithmetic((extra["estimate"], extra["low_95"], extra["high_95"]), n).iloc[0]
                    ui.kpi_card(f"Extra incidents over {n} storm days", f"+{ar['extra_incidents']:,.0f}", HYPOTHETICAL,
                                rng=f"range {ar['low']:,.0f} to {ar['high']:,.0f}",
                                sub="N x the per-storm estimate. N is your assumption, not a forecast; the range treats all storms "
                                    "as equally strong, so it's deliberately wide.")
                with ui.panel("snow-other"):
                    oth = data.metric("08_snow_observed_other_modes.csv")
                    ui.panel_header("Streetcar and subway", "snow-other", ui.badge(OBSERVED, DESCRIPTIVE))
                    rng_txt = "; ".join(f"{m}: {g['ratio_to_median'].min():.2f}x to {g['ratio_to_median'].max():.2f}x"
                                        for m, g in oth.groupby("mode"))
                    ui.note(f"Storm days vs the median comparable day: {rng_txt}. Too inconsistent to model (Phase 4), so observed only.")
                    ui.table(oth, [("date", "Date", None, "l"), ("mode", "Mode", None, "l"), ("snow_cm", "Snow (cm)", "{:.1f}", "r"),
                                   ("incidents", "Incidents", "{:.0f}", "r"), ("comparable_days_median", "Typical day", "{:.0f}", "r"),
                                   ("ratio_to_median", "Ratio", "{:.2f}x", "r")], height=300)
                    assumptions_box(r)

# ================================================================== heat
with t_heat:
    daily_hvac, sel = data.heat_inputs()
    season = sel["season_days"]
    failed = sel["rules"][~sel["rules"]["passed"]]["rule"].tolist()
    left, right = st.columns([1.1, 1], gap=None)
    with left:
        with ui.panel("heat-q"):
            ui.panel_header("Extreme heat and bus air-conditioning incidents", "heat-q", ui.badge(OBSERVED, DESCRIPTIVE, fixed=True),
                            sub="How many bus air-conditioning (HVAC) incidents happen on hot days?")
            ui.banner(f"<b>No model estimate is shown.</b> A heat model was tested against rules fixed in advance and failed "
                      f"{', '.join(failed)}: the 'first hot spell' effect was real in both summers, but its size didn't carry over "
                      "from one year to the other, and temperature alone didn't predict the other year reliably. "
                      "Below is what actually happened.", "warn")
            temp = st.slider("Daily maximum temperature (C)", float(season["temp_max_c"].min()), float(season["temp_max_c"].max()),
                             32.0, 0.5, key="ht_temp",
                             help="Limited to the May-September range observed. 32 C is a reference point, not a threshold.")
            hr = weather.heat_scenario(temp, daily=daily_hvac, selection=sel)
            near = hr.tables["observed_nearby_days"]
            c = st.columns(3, gap=None)
            with c[0]:
                ui.kpi_card(f"Days within 1 C of {temp:.1f} C", f"{len(near)}", OBSERVED, sub="May-September, 2025-2026")
            with c[1]:
                ui.kpi_card("Median HVAC incidents on those days", ui.fmt(near["hvac"].median(), 0) if len(near) else "n/a", OBSERVED,
                            spark=ui.spark_bars(near.sort_values("date")["hvac"], mark_last=False, title="Each nearby day") if len(near) else None)
            with c[2]:
                ui.kpi_card("Range on those days", f"{near['hvac'].min()}-{near['hvac'].max()}" if len(near) else "n/a", OBSERVED,
                            sub="The same temperature can mean very different counts")
        with ui.panel("heat-scatter"):
            ui.panel_header("HVAC incidents vs daily maximum temperature", "heat-scatter", ui.badge(OBSERVED))
            st.plotly_chart(charts.hvac_scatter(season, temp, weather.HEAT_REFERENCE_C), width="stretch", config=charts.CONFIG, theme=None)
            fs = daily_hvac[daily_hvac["first_spell"] == 1].groupby("year")["hvac"].mean()
            ui.note("Each summer's first run of 32 C+ days had the most incidents in both years ("
                    + ", ".join(f"about {m:.0f} per day in {y}" for y, m in fs.items())
                    + "). One possible explanation is A/C faults surfacing at the first heat; maintenance records would be needed to check.")
    with right:
        with ui.panel("heat-near"):
            ui.panel_header("Observed days near the chosen temperature", "heat-near", ui.badge(OBSERVED))
            ui.table(near.assign(date=near["date"].dt.strftime("%d %b %Y"), first_spell=near["first_spell"].map({1: "Yes", 0: ""}),
                                 weekend=near["weekend"].map({1: "Yes", 0: ""})),
                     [("date", "Date", None, "l"), ("temp_max_c", "Max C", "{:.1f}", "r"), ("hvac", "HVAC incidents", "{:.0f}", "r"),
                      ("first_spell", "First spell", None, "l"), ("weekend", "Weekend", None, "l")], height=300)
        with ui.panel("heat-bands"):
            ui.panel_header("All 669 days by temperature band", "heat-bands", ui.badge(OBSERVED),
                            sub="Bands are [lower, upper). '< 20' includes winter, when HVAC incidents are mostly heating faults.")
            bt = hr.tables["observed_bands"]
            ui.table(bt, [("daily_max_band_C", "Daily max (C)", None, "l"), ("days", "Days", "{:.0f}", "r"),
                          ("hvac_incidents", "HVAC incidents", "{:,.0f}", "r"), ("mean_per_day", "Mean/day", "{:.1f}", "r"),
                          ("median_per_day", "Median", "{:.1f}", "r"), ("max_per_day", "Max", "{:.0f}", "r")])
            with st.expander("The pre-declared model rules and cross-year results"):
                ui.table(sel["rules"].assign(passed=sel["rules"]["passed"].map({True: "Pass", False: "Fail"})),
                         [("rule", "Rule", None, "l"), ("description", "Requirement", None, "l"), ("passed", "Result", None, "l")], wrap=True)
                st.dataframe(sel["cross_year"].drop(columns="evidence_type").round(2), hide_index=True, width="stretch")
            assumptions_box(hr)

# ================================================================== routes
with t_route:
    bt_all = data.metric("08_route_backtest.csv")
    bus_bt = bt_all[bt_all["mode"] == "bus"]
    inside = bus_bt["cov80"].mean()
    below, above = bus_bt["below_80"].mean(), bus_bt["above_80"].mean()
    prof = data.route_profiles()
    left, right = st.columns([1.1, 1], gap=None)
    with right:
        with ui.panel("rt-check"):
            ui.panel_header("Historical estimates, not dependable predictions", "rt-check", ui.badge(MODEL, MODERATE, fixed=True),
                            sub="Each route's range was built from 2025 only and checked against its 2026 30-day totals (bus).")
            ui.seg_header([("Inside 80 % range", f"{inside:.0%}", inside, theme.GREEN),
                           ("Below range", f"{below:.0%}", below, theme.LIME),
                           ("Above range", f"{above:.0%}", above, "#E4E4E4")])
            st.markdown(
                f'<div class="tiq-banner warn" style="margin-top:12px"><span class="tiq-big">{v["backtest_cov80_bus"]:.0%}</span>'
                f' of bus 30-day totals fell inside the 80 % range (95 % range: {v["backtest_cov95_bus"]:.0%}); streetcar '
                f'{v["backtest_cov80_streetcar"]:.0%} (95 %: {v["backtest_cov95_streetcar"]:.0%}).<br>Route <b>rankings</b> are stable '
                f'between years, but route <b>incident volumes</b> change (service changes, new routes, network drift). Read a 95 % '
                f'range as roughly an 80 % range for a future period.</div>', unsafe_allow_html=True)
    with left:
        with ui.panel("rt-sel"):
            ui.panel_header("Route disruption", "rt-sel", '<span class="tiq-note">Frequency:</span>' + ui.badge(MODEL, MODERATE) +
                            '<span class="tiq-note">Severity:</span>' + ui.badge(OBSERVED, fixed=True),
                            sub="What a typical period looked like on a route, resampled from its own history.")
            a, b, c3 = st.columns([1, 2, 1.4])
            mode = a.segmented_control("Mode", ["bus", "streetcar"], default="bus", required=True, format_func=str.title, key="sc_mode")
            opts = prof[(prof["mode"] == mode) & (prof["data_sufficiency"] != "Insufficient data")].sort_values("incidents", ascending=False)
            line = b.selectbox("Route", opts["line"].tolist(), key="sc_line",
                               format_func=lambda x: f"{x}  ({opts.set_index('line').loc[x, 'data_sufficiency']})")
            horizon = c3.slider("Period length (days)", 7, 365, 30, key="sc_h")
    rr = data.route_scenario(mode, line, horizon)
    fq = rr.tables["frequency"].set_index("quantity")
    sv = rr.tables["severity_profile"].iloc[0]
    bt = bt_all[(bt_all["mode"] == mode) & (bt_all["line"] == line)]
    allq, longq = fq.iloc[0], fq.iloc[1]
    with ui.panel("rt-kpis"):
        c = st.columns(4, gap=None)
        with c[0]:
            ui.kpi_card(f"Incidents in {horizon} days", f"{allq['median']:.0f}", MODEL,
                        rng=f"80 %: {allq['low_80']:.0f}-{allq['high_80']:.0f} | 95 %: {allq['low_95']:.0f}-{allq['high_95']:.0f}",
                        sub="Historical estimate (diversions excluded)")
        with c[1]:
            ui.kpi_card(f"Long (> 30 min) incidents in {horizon} days", f"{longq['median']:.0f}", MODEL,
                        rng=f"80 %: {longq['low_80']:.0f}-{longq['high_80']:.0f}", sub="Historical estimate")
        with c[2]:
            ui.kpi_card("Share of incidents > 30 min", f"{sv['over30_rate_pct']:.1f} %", OBSERVED,
                        rng=f"95 % CI {sv['over30_ci_low']:.1f}-{sv['over30_ci_high']:.1f}", sub=f"P90 delay {sv['p90_delay']:.0f} min")
        with c[3]:
            if len(bt):
                ui.kpi_card("This route's 2025->2026 check", f"{bt['cov80'].iloc[0]:.0%}", MODEL,
                            spark=ui.seg_bar([("Inside", bt["cov80"].iloc[0], theme.GREEN), ("Below", bt["below_80"].iloc[0], theme.LIME),
                                              ("Above", bt["above_80"].iloc[0], "#E4E4E4")]),
                            sub=f"of its 2026 30-day totals fell inside its 2025-based 80 % range (95 %: {bt['cov95'].iloc[0]:.0%})")
            else:
                ui.kpi_card("This route's 2025->2026 check", "not run", MODEL, sub="Only rankable routes (200+ incidents) were back-tested")
        for lim in rr.limitations:
            if lim.startswith("PROVISIONAL") or lim.startswith("Flagged"):
                st.warning(lim)
        ui.note(f"Profile (Phase 7): {sources.PROFILE_DISPLAY.get(sv['profile'], sv['profile'])}. Extreme (60+ min) delay isn't "
                "projected per route, because it didn't stay on the same routes between years.")
        assumptions_box(rr)

# ================================================================== diversions
with t_div:
    net = data.metric("08_diversion_network.csv").set_index("mode")
    left, right = st.columns([1.1, 1], gap=None)
    with left:
        with ui.panel("dv-kpis"):
            ui.panel_header("Diversion delay-minute burden", "dv-kpis", ui.badge(OBSERVED, DESCRIPTIVE, fixed=True),
                            sub="How much of the logged delay-minutes come from diversions?")
            c = st.columns(4, gap=None)
            for col, m in zip(c[:2], ["bus", "streetcar"]):
                with col:
                    ui.kpi_card(f"{m.title()}: share of delay-minutes", f"{net.loc[m, 'share_of_minutes_pct']:.1f} %", OBSERVED,
                                spark=ui.seg_bar([("Diversion minutes", net.loc[m, "share_of_minutes_pct"], theme.MODE_COLORS[m]),
                                                  ("Other minutes", 100 - net.loc[m, "share_of_minutes_pct"], "#E4E4E4")]),
                                sub=f"from {net.loc[m, 'share_of_records_pct']:.1f} % of records | median {net.loc[m, 'median_minutes']:.0f} min")
            with c[2]:
                ui.kpi_card("Bus routes with diversions", f"{int(net.loc['bus', 'routes_with_diversions'])}", OBSERVED)
            with c[3]:
                ui.kpi_card("Bus P90 diversion length", f"{net.loc['bus', 'p90_minutes']:.0f} min", OBSERVED)
            ui.banner("Diversion 'minutes' measure how long a route was diverted (often planned work), not passenger delay. "
                      "Planned and emergency diversions can't be told apart, so nothing here is forecast.")
        with ui.panel("dv-routes"):
            with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute", key="ph-dv-routes"):
                st.markdown(f'<div class="tiq-ph"><div class="pt">Routes with most diversion minutes</div>{ui.badge(OBSERVED)}</div>',
                            unsafe_allow_html=True)
                dm = st.segmented_control("Mode", ["bus", "streetcar"], default="bus", required=True, format_func=str.title,
                                          label_visibility="collapsed", key="dv_mode")
            top = data.metric("08_diversion_top_routes.csv")
            top = top[top["mode"] == dm]
            t = top.head(12).assign(incident_minutes=lambda x: x["all_minutes"] - x["diversion_minutes"])
            st.plotly_chart(charts.stacked_minutes(t, "line", [("incident_minutes", "incident minutes", "#E3E3E3"),
                                                               ("diversion_minutes", "diversion minutes", theme.MODE_COLORS[dm])],
                                                   "logged delay-minutes", horizontal=True), width="stretch", config=charts.CONFIG, theme=None)
    with right:
        with ui.panel("dv-scope"):
            ui.panel_header("Reporting scope: the same disruption counted two ways", "dv-scope", ui.badge(OBSERVED))
            bus_m = net.loc["bus", "share_of_minutes_pct"] / 100
            ui.seg_header([("Bus incident minutes", f"{100 - net.loc['bus', 'share_of_minutes_pct']:.1f}%", 1 - bus_m, theme.GREEN),
                           ("Bus diversion minutes", f"{net.loc['bus', 'share_of_minutes_pct']:.1f}%", bus_m, theme.LIME)])
            rep = data.metric("08_diversion_reporting.csv")
            pair = lambda a, b, f: rep[a].map(f.format) + "  →  " + rep[b].map(f.format)   # noqa: E731
            rep = rep.assign(mode=rep["mode"].str.title(),
                             minutes=pair("delay_minutes_incl_div", "delay_minutes_excl_div", "{:,.0f}"),
                             mean=pair("mean_delay_incl_div", "mean_delay_excl_div", "{:.1f}"),
                             sev=pair("severe_rate_pct_incl_div", "severe_rate_pct_excl_div", "{:.1f}"),
                             p90=pair("p90_delay_incl_div", "p90_delay_excl_div", "{:.0f}"))
            ui.note("Each cell: including diversions → excluding diversions.")
            ui.table(rep, [("mode", "Mode", None, "l"), ("minutes", "Delay-minutes", None, "r"), ("mean", "Mean (min)", None, "r"),
                           ("sev", "30+ min %", None, "r"), ("p90", "P90 (min)", None, "r")])
            ui.note("Excluding diversions changes what is counted (the reporting scope). It is not a reduction in disruption.")
        with ui.panel("dv-month"):
            dl = st.selectbox("Route: monthly split", top["line"].tolist(), key="dv_line")
            rm = data.diversion_scenario(dm, dl).tables["route_monthly"]
            st.markdown(f'<div class="tiq-ph"><div class="pt">{dl}: monthly split</div>{ui.badge(OBSERVED)}</div>', unsafe_allow_html=True)
            st.plotly_chart(charts.month_bars(pd.to_datetime(rm["year_month"]),
                                              [("Incident minutes", rm["incident_minutes"], "#D9D9D9"),
                                               ("Diversion minutes", rm["diversion_minutes"], theme.MODE_COLORS[dm])],
                                              ytitle="delay-minutes per month"), width="stretch", config=charts.CONFIG, theme=None)
