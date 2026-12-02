import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from dashboard.components import charts, data, sources, theme, ui  # noqa: E402
from src import config  # noqa: E402
from src.analytics.kpis import kpi_table  # noqa: E402
from src.scenarios.common import MODEL, OBSERVED, STRONG  # noqa: E402

ui.page_header("Temporal Intelligence",
               "When incidents happen and when they're severe. Busy times have the most incidents; the night has the longest.")
inc = ui.guard_data()
f = ui.current_filters()
v = data.headline_values()
x_all = sources.apply_filters(inc, f)
hourly = x_all.groupby("hour").size().reindex(range(24), fill_value=0)

left, right = st.columns([1.1, 1], gap=None)
with left:
    with ui.panel("tm-kpis"):
        ui.panel_header("Day types and night-time severity", "tm-kpis",
                        menu=ui.menu_text("Day-type averages use the network total per day (selected modes summed), with "
                                          "bootstrap 95 % CIs. The overnight share is for bus incidents in the selected scope."))
        ui.filter_note(f)
        dt = data.network_daily_rate(f, "day_type").set_index("day_type")
        c = st.columns(4, gap=None)
        for col, name in zip(c[:3], ["Weekday", "Weekend", "Holiday"]):
            with col:
                if name in dt.index:
                    r = dt.loc[name]
                    ui.kpi_card(f"{name}: incidents per day", ui.fmt(r["mean"]), OBSERVED, rng=f"95 % CI {r['ci_low']:.1f}-{r['ci_high']:.1f}",
                                sub=f"{int(r['days'])} days | {', '.join(m.title() for m in f.modes)}")
                else:
                    ui.kpi_card(f"{name}: incidents per day", "n/a", OBSERVED, sub="No such days in the selected period")
        with c[3]:
            bus = x_all[x_all["mode"] == "bus"]
            if bus.empty:
                ui.kpi_card("Bus: overnight severe share", "n/a", OBSERVED, sub="Bus not selected")
            else:
                night = kpi_table(bus[bus["service_period"] == "Overnight"]).iloc[0]["severe_rate_pct"]
                rest = kpi_table(bus[bus["service_period"] != "Overnight"]).iloc[0]["severe_rate_pct"]
                ui.kpi_card("Bus: overnight severe share", f"{night:.1f} %", OBSERVED,
                            spark=ui.seg_bar([("Overnight", night, theme.PINK), ("Rest of day", rest, "#E4E4E4")]),
                            sub=f"Rest of the day: {rest:.1f} % | 30+ min, 01:00-05:59, {f.scope_label()}")
        st.markdown(f'<div class="tiq-card" style="border:none;padding:0"><div class="t">Incidents by hour of day (00-23)</div>'
                    f'<div class="spark">{ui.spark_bars(hourly, mark_last=False, height=34, title="Incidents by hour, 0-23")}</div>'
                    f'<div>{ui.badge(OBSERVED)}</div></div>', unsafe_allow_html=True)

    with ui.panel("tm-heat"):
        with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute", key="ph-tm-heat"):
            st.markdown(f'<div class="tiq-ph"><div class="pt">Hour x weekday pattern</div>{ui.badge(OBSERVED)}</div>', unsafe_allow_html=True)
            measure = st.segmented_control("Measure", ["Incidents per day", "Share > 30 min"], default="Incidents per day",
                                           required=True, label_visibility="collapsed", key="tm_measure")
        causes = st.multiselect("Cause group (optional)", sorted(inc["cause_family"].unique()), placeholder="All causes", key="tm_causes")
        x = x_all[x_all["cause_family"].isin(causes)] if causes else x_all
        days = pd.date_range(f.start, f.end)
        n_wd = pd.Series(days.day_name()).value_counts()
        order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        if measure == "Incidents per day":
            pv = x.groupby(["weekday", "hour"]).size().unstack(fill_value=0).reindex(index=order, columns=range(24), fill_value=0)
            pv = pv.div(n_wd.reindex(order), axis=0)
            st.plotly_chart(charts.heatmap(pv, "per day", ".2f"), width="stretch", config=charts.CONFIG, theme=None)
        else:
            g = x.groupby(["weekday", "hour"])["min_delay"]
            pv = (g.apply(lambda s: (s > config.SEVERE_DELAY_MIN).mean() * 100)).unstack().reindex(index=order, columns=range(24))
            st.plotly_chart(charts.heatmap(pv, "% > 30 min", ".1f"), width="stretch", config=charts.CONFIG, theme=None)
        notes = []
        if "subway" in f.modes:
            notes.append("The subway spike at 22:00 is a logging artefact (entries at exactly 22:00, mostly 'misc. other' with zero "
                         "delay), not real disruption.")
        notes.append("Daytime counts largely follow how much service runs; severity peaks overnight, not in rush hours.")
        ui.note(" ".join(notes))

with right:
    with ui.panel("tm-period"):
        ui.panel_header("Bus severity by time of day", "tm-period", ui.badge(MODEL, STRONG, fixed=True),
                        sub="Phase 4 analysis set: bus incidents with delay > 0, diversions excluded, four main cause groups.")
        per = data.metric("04_bus_severe_rate_by_period.csv")
        per["period"] = pd.Categorical(per["period"], ["Overnight", "AM peak", "Midday", "PM peak", "Evening"], ordered=True)
        per = per.sort_values("period")
        ui.cat_list([(r["period"], f"{r['severe_%']:.1f}%", f"{r['ci_low']:.1f}-{r['ci_high']:.1f}",
                      theme.PINK if r["period"] == "Overnight" else theme.GREEN) for _, r in per.iterrows()],
                    bar=[(r["period"], r["severe_%"], theme.PINK if r["period"] == "Overnight" else theme.GREEN) for _, r in per.iterrows()])
        st.plotly_chart(charts.bar_ci(per.assign(mode="bus"), "period", "severe_%", "ci_low", "ci_high", ytitle="% 30+ min (95 % CI)"),
                        width="stretch", config=charts.CONFIG, theme=None)
        ui.note(f"After adjusting for cause, route type and day type, overnight incidents have {v['overnight_or']:.2f}x the odds of "
                f"being severe [{v['overnight_or_low']:.2f}-{v['overnight_or_high']:.2f}]. Peak-hour incidents are slightly shorter, "
                "not longer. Why nights are worse isn't in the data (the service-gap idea couldn't be tested).")

    with ui.panel("tm-daytype"):
        ui.panel_header("Incidents per day by day type and mode", "tm-daytype", ui.badge(OBSERVED))
        r = data.daily_rate(f, ("day_type", "mode"))
        st.plotly_chart(charts.bar_ci(r, "day_type", "mean", "ci_low", "ci_high", color_by="mode", ytitle="incidents per day (95 % CI)"),
                        width="stretch", config=charts.CONFIG, theme=None)
        ui.note("Click a legend item to hide or show it; double-click to show it alone.")
        ui.note("Bus volume follows the service day (fewer buses run at weekends and holidays); streetcar shows little difference.")

with ui.panel("tm-notes"):
    ui.how_sure("The overnight severity finding is strong. Weekday/weekend differences are clear but mostly reflect how much "
                "service runs, which the data doesn't record.",
                "Wilson 95 % CIs for shares; bootstrap CIs for daily means; logistic regression with route-clustered standard "
                "errors for the overnight odds ratio (Phase 4). Peak vs off-peak: Cliff's delta about -0.1 (negligible to small).")
    ui.limitations(["exposure", "subway_artefact", "recording", "association", "fixed"], v)
