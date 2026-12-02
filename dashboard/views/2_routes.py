import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from dashboard.components import charts, data, sources, theme, ui  # noqa: E402
from src import config  # noqa: E402
from src.scenarios.common import MODERATE, OBSERVED, STRONG  # noqa: E402
from src.scenarios.routes import compare_routes  # noqa: E402

ui.page_header("Route Intelligence",
               "Which routes have incidents most often, and which have the longest ones. These are two different questions, so I keep them apart.")
inc = ui.guard_data()
f = ui.current_filters()
v = data.headline_values()
prof = data.route_profiles()
SCOPE = ("Route classifications come from the Phase 7 analysis: full period, diversions excluded by method, modes compared only "
         "with themselves. The date and diversion filters don't change them. <b>Data sufficiency</b> describes how much data a "
         f"route has, not how reliable its service is: <b>Rankable</b> {config.ROUTE_MIN_RELIABLE}+ incidents, <b>Provisional</b> "
         f"{config.ROUTE_MIN_PROVISIONAL}-{config.ROUTE_MIN_RELIABLE - 1}, <b>Insufficient data</b> under {config.ROUTE_MIN_PROVISIONAL}.")
HOW = ui.menu_text(
    "Frequency: t-interval on 669 daily counts. Severity: Wilson CI for the > 30 min share; exact order-statistic CI for P90.",
    "A route is 'clearly frequent/severe' only if its whole 95 % CI lies above its mode's upper quartile.",
    "Sensitivity to the 200-incident minimum (100 / 300): 99 % of bus severity levels unchanged (notebook 07, section 8).")

modes = [m for m in ("bus", "streetcar") if m in f.modes]
left, right = st.columns([1.1, 1], gap=None)

if not modes:
    with left:
        with ui.panel("route-none"):
            ui.panel_header("Route classification", "route-none", ui.badge(OBSERVED, fixed=True), sub=SCOPE)
            ui.kpi_card("Rankable routes", "n/a", OBSERVED, sub="Route rankings cover bus and streetcar. Select one of them in the "
                        "filter bar (the subway has only 3 lines; see stations below).")
    mode = None
else:
    with left:
        with ui.panel("route-kpis"):
            with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute", key="ph-route-kpis"):
                st.markdown(f'<div class="tiq-ph"><div class="pt">Route classification</div>{ui.badge(OBSERVED, STRONG, fixed=True)}</div>',
                            unsafe_allow_html=True)
                mode = st.segmented_control("Mode", modes, default=modes[0], required=True, format_func=str.title,
                                            label_visibility="collapsed", key="rt_mode")
            ui.note(SCOPE)
            p = prof[prof["mode"] == mode]
            rk = p[p["data_sufficiency"] == "Rankable"]
            counts = p["data_sufficiency"].value_counts()
            c = st.columns(4, gap=None)
            with c[0]:
                ui.kpi_card("Rankable routes", f"{len(rk)}", OBSERVED, fixed=True,
                            spark=ui.seg_bar([("Rankable", counts.get("Rankable", 0), theme.GREEN),
                                              ("Provisional", counts.get("Provisional", 0), theme.LIME),
                                              ("Insufficient data", counts.get("Insufficient data", 0), "#E4E4E4")]),
                            sub=f"Provisional {counts.get('Provisional', 0)} | Insufficient data {counts.get('Insufficient data', 0)}")
            with c[1]:
                ui.kpi_card("Clearly frequent", f"{int((rk['frequency_level'] == 'high').sum())}", OBSERVED, fixed=True,
                            spark=ui.spark_bars(rk["incidents_per_day"].sort_values(ascending=False).head(40), mark_last=False,
                                                title="Incidents/day of rankable routes, highest first"),
                            sub="Whole 95 % CI above the mode's upper quartile of incidents/day")
            with c[2]:
                ui.kpi_card("Clearly severe", f"{int((rk['severity_level'] == 'high').sum())}", OBSERVED, fixed=True,
                            spark=ui.spark_bars(rk["over30_rate_pct"].sort_values(ascending=False).head(40), color=theme.PINK,
                                                mark_last=False, title="> 30 min share of rankable routes, highest first"),
                            sub="Whole 95 % CI above the upper quartile of the > 30 min share")
            with c[3]:
                ui.kpi_card("'Exactly 30' flag", f"{int(rk['flag_30_recording'].sum())}", OBSERVED, fixed=True,
                            spark=ui.seg_bar([("Flagged", rk["flag_30_recording"].sum(), theme.PINK),
                                              ("Not flagged", (~rk["flag_30_recording"]).sum(), "#E4E4E4")]),
                            sub="Rankable routes where half or more of 30+ incidents are logged as exactly 30")

        with ui.panel("route-scatter"):
            with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute", key="ph-route-scatter"):
                st.markdown(f'<div class="tiq-ph"><div class="pt">Frequency vs severity</div>{ui.badge(OBSERVED, STRONG, fixed=True)}</div>',
                            unsafe_allow_html=True)
                show_prov = st.toggle("Show provisional routes", value=False, key="rt_prov")
            shown = p[p["data_sufficiency"].isin(["Rankable", "Provisional"] if show_prov else ["Rankable"])]
            q_f = tuple(rk["incidents_per_day"].quantile([.25, .75]))
            q_s = tuple(rk["over30_rate_pct"].quantile([.25, .75]))
            top = list(rk.nlargest(3, "incidents_per_day")["line"]) + list(rk.nlargest(3, "over30_rate_pct")["line"])
            st.plotly_chart(charts.freq_severity_scatter(shown, q_f, q_s, top), width="stretch", config=charts.CONFIG, theme=None)
            st.markdown('<div class="tiq-note">Click a legend item to hide or show it. Hollow markers = provisional (not classified). Dashed lines '
                          '= the mode\'s quartiles. The pattern is an L-shape: frequent routes mostly have short incidents and severe '
                          'routes are mostly infrequent. Frequency partly reflects how much service a route runs (no trip volumes '
                          'in the data).</div>', unsafe_allow_html=True)

    with right:
        with ui.panel("route-rank"):
            ui.panel_header("Route rankings", "route-rank", ui.badge(OBSERVED, fixed=True), menu=HOW)
            n = len(p)
            ui.seg_header([("Rankable", f"{counts.get('Rankable', 0)} routes", counts.get("Rankable", 0) / n, theme.GREEN),
                           ("Provisional", f"{counts.get('Provisional', 0)}", counts.get("Provisional", 0) / n, theme.LIME),
                           ("Insufficient data", f"{counts.get('Insufficient data', 0)}", counts.get("Insufficient data", 0) / n,
                            "#E4E4E4")])
            with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
                which = st.segmented_control("Ranking", ["Most frequent", "Most severe"], default="Most frequent", required=True,
                                             label_visibility="collapsed", key="rt_rank")
                q = st.text_input("Search", placeholder="Search route", label_visibility="collapsed", key="rt_search", width=170)
            if which == "Most frequent":
                st.markdown(ui.badge(OBSERVED, STRONG, fixed=True), unsafe_allow_html=True)
                t = rk.sort_values("incidents_per_day", ascending=False)
                cols = [("line", "Route", None, "l"), ("incidents_per_day", "Incidents/day", "{:.2f}", "r"),
                        ("ipd_ci", "95 % CI", None, "r"), ("pct_days_with_incident", "Days with incident", "{:.0f}%", "r"),
                        ("profile_display", "Profile", None, "l")]
                t = t.assign(ipd_ci=lambda x: x["ipd_ci_low"].map("{:.2f}".format) + "-" + x["ipd_ci_high"].map("{:.2f}".format))
                foot = f"Stable year to year: 2025 vs 2026 rank correlation {v['freq_rho_bus']:.2f} (bus)."
            else:
                st.markdown(ui.badge(OBSERVED, MODERATE, fixed=True), unsafe_allow_html=True)
                t = rk.sort_values("over30_rate_pct", ascending=False)
                t = t.assign(o30_ci=lambda x: x["over30_ci_low"].map("{:.1f}".format) + "-" + x["over30_ci_high"].map("{:.1f}".format),
                             flag=lambda x: x["flag_30_recording"].map({True: "Yes", False: ""}))
                cols = [("line", "Route", None, "l"), ("over30_rate_pct", "> 30 min %", "{:.1f}", "r"), ("o30_ci", "95 % CI", None, "r"),
                        ("p90_delay", "P90 (min)", "{:.0f}", "r"), ("incidents", "Incidents", "{:,.0f}", "r"), ("flag", "'30' flag", None, "l")]
                foot = (f"Top severe routes mostly persist between years, but extreme (60+ min) delays don't stay on the same routes "
                        f"(rank correlation {v['extreme_rho_bus']:.2f}), so no extreme-delay ranking is shown.")
            if q:
                t = t[t["line"].str.contains(q, case=False, regex=False)]
            t = t.assign(rank=range(1, len(t) + 1))
            page_df, pages, page = ui.paginate(t, "rt_tbl")
            ui.table(page_df, cols, chip_mode=mode, chip_col="line")
            ui.paginate_footer("rt_tbl", pages, page, len(t))
            ui.note(foot)

if mode:
    with ui.panel("route-profile"):
        ui.panel_header("Route profile and comparison", "route-profile", ui.badge(OBSERVED, fixed=True),
                        sub="Phase 7 profile of one route, optionally beside a second")
        options = p[p["data_sufficiency"] != "Insufficient data"].sort_values("incidents", ascending=False)["line"].tolist()
        a, b = st.columns(2)
        r1 = a.selectbox("Route", options, index=0, key="rt_r1")
        r2 = b.selectbox("Compare with (optional)", ["(none)"] + [o for o in options if o != r1], key="rt_r2")
        chosen = [r1] + ([r2] if r2 != "(none)" else [])
        cmp = compare_routes(prof, [(mode, r) for r in chosen]).set_index("line")
        cmp["data_sufficiency"] = cmp["reliability"].map(sources.SUFFICIENCY)
        div = data.metric("07_diversion_profiles.csv").set_index(["mode", "line"])
        cmp["div_share"] = [div.loc[(mode, r), "diversion_share_of_minutes_pct"] if (mode, r) in div.index else 0 for r in cmp.index]
        rows = [("Data sufficiency", "data_sufficiency", "{}"), ("Incidents (excl. diversions)", "incidents", "{:,.0f}"),
                ("Incidents/day", "incidents_per_day", "{:.2f}"), ("95 % CI", None, "ipd"),
                ("> 30 min %", "over30_rate_pct", "{:.1f}"), ("95 % CI ", None, "o30"), ("P90 delay (min)", "p90_delay", "{:.0f}"),
                ("60+ min %", "extreme_rate_pct", "{:.1f}"), ("Profile", "profile", "{}"), ("'Exactly 30' flag", "flag_30_recording", "{}"),
                ("Diversions: % of logged minutes", "div_share", "{:.1f}")]
        tbl = []
        for lab, col, fm in rows:
            rec = {"Measure": lab}
            for r in chosen:
                x = cmp.loc[r]
                if fm == "ipd":
                    rec[r] = f"{x['ipd_ci_low']:.2f}-{x['ipd_ci_high']:.2f}"
                elif fm == "o30":
                    rec[r] = f"{x['over30_ci_low']:.1f}-{x['over30_ci_high']:.1f}"
                elif col == "profile":
                    rec[r] = sources.PROFILE_DISPLAY.get(x[col], x[col])
                else:
                    rec[r] = fm.format(x[col])
            tbl.append(rec)
        pc1, pc2 = st.columns([1, 1.2])
        with pc1:
            ui.table(pd.DataFrame(tbl), [("Measure", "Measure", None, "l")] + [(r, r, None, "r") for r in chosen])
        with pc2:
            sel = sources.apply_filters(inc, f)
            sel = sel[(sel["mode"] == mode) & sel["line"].astype(str).isin(chosen)]
            monthly = sel.groupby(["year_month", "line"]).size().rename("incidents").reset_index()
            fig = charts.lines([(str(r), pd.to_datetime(g["year_month"]), g["incidents"], theme.GREEN if str(r) == r1 else theme.INK)
                                for r, g in monthly.groupby("line")], "incidents per month")
            st.markdown(f'<div class="tiq-ph"><span class="tiq-note">Monthly incidents (responds to the filters)</span>'
                        f'{ui.badge(OBSERVED)}</div>', unsafe_allow_html=True)
            st.plotly_chart(fig, width="stretch", config=charts.CONFIG, theme=None)

with ui.panel("stations"):
    ui.panel_header("Subway stations", "stations", ui.badge(OBSERVED, fixed=True),
                    sub="Measured exactly like Phase 7 routes: incidents per calendar day (669 days, zero days counted); severity = "
                        "% of incidents > 30 min (Wilson 95 % CI) and P90 of incidents with delay > 0 (exact CI); same 200 / 50 "
                        "data-sufficiency classes. Stations aren't classified high/low (Phase 7 didn't).")
    stn = data.station_profiles()
    ranked = stn[stn["data_sufficiency"] == "Rankable"].nlargest(15, "incidents_per_day")
    c1, c2 = st.columns([1, 1.5])
    with c1:
        st.plotly_chart(charts.hbar(ranked["station"], ranked["incidents_per_day"], color=theme.INK, xtitle="incidents per day (95 % CI)",
                                    err_lo=ranked["incidents_per_day"] - ranked["ipd_ci_low"],
                                    err_hi=ranked["ipd_ci_high"] - ranked["incidents_per_day"], height=430),
                        width="stretch", config=charts.CONFIG, theme=None)
    with c2:
        s2 = stn.sort_values("incidents_per_day", ascending=False).assign(
            o30_ci=lambda x: x["over30_ci_low"].map("{:.2f}".format) + "-" + x["over30_ci_high"].map("{:.2f}".format),
            p90_ci=lambda x: x["p90_ci_low"].map("{:.1f}".format) + "-" + x["p90_ci_high"].map("{:.1f}".format))
        ui.table(s2, [("station", "Station", None, "l"), ("data_sufficiency", "Data sufficiency", None, "l"),
                      ("incidents_per_day", "Per day", "{:.2f}", "r"),
                      ("over30_rate_pct", "> 30 min %", "{:.2f}", "r"), ("o30_ci", "95 % CI", None, "r"),
                      ("p90_delay", "P90 (min)", "{:.1f}", "r"), ("p90_ci", "95 % CI ", None, "r")],
                 height=430, chip_mode="subway", chip_col="station")
    ui.note("Subway incidents are short: very few exceed 30 minutes at any station, so station severity differences are small. "
            "Bloor-Yonge's volume is dominated by security incidents (Phase 3).")

with ui.panel("route-notes"):
    ui.how_sure("Route frequency rankings are very stable between 2025 and 2026; severity rankings are moderately stable at the top; "
                "extreme delays are not route-specific.",
                "Frequency: t-interval on 669 daily counts. Severity: Wilson CI for the > 30 min share; exact order-statistic CI "
                "for P90. A route is 'clearly frequent/severe' only if its whole 95 % CI lies above its mode's upper quartile. "
                "Sensitivity to the 200-incident minimum (100 / 300): 99 % of bus severity levels unchanged (notebook 07, section 8).")
    ui.limitations(["exposure", "recording", "period", "fixed"], v)
