import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from dashboard.components import charts, content, data, sources, theme, ui  # noqa: E402
from src.scenarios.common import MODEL, OBSERVED  # noqa: E402

ui.page_header("Executive Overview",
               "How much disruption the TTC logs, how long it lasts, and the main findings from the project.")
inc = ui.guard_data()
f = ui.current_filters()
v = data.headline_values()
k = data.headline_kpis(f, f.include_diversions)
alt = data.headline_kpis(f, not f.include_diversions)
alt_name = "Excluding diversions" if f.include_diversions else "Including diversions"
daily = data.daily(f)
mn = sources.monthly_network(daily)
mix = sources.severity_mix(inc, f)
SEV_COLORS = ["#ECECEC", theme.LIME, theme.GREEN, theme.ORANGE, theme.PINK]

left, right = st.columns([1.1, 1], gap=None)

with left:
    with ui.panel("kpis"):
        ui.panel_header("Network performance", "kpis", ui.badge(OBSERVED),
                        sub=f"Headline figures <b>{f.scope_label()}</b>; {alt_name.lower()} shown under each figure. Switching "
                            "changes the reporting scope (what is counted), not the amount of disruption.",
                        menu=ui.menu_text("**Why no on-time performance?** The TTC data is an incident log with no record of "
                                          "on-time trips, so journey-based measures (on-time %, delayed-journey %) can't be "
                                          "calculated.", "Percentiles use incidents with delay > 0. Mini charts show the monthly "
                                          "values for the selected period and modes."))
        ui.filter_note(f)
        c = st.columns(4, gap=None)
        with c[0]:
            ui.kpi_card("Incidents per day", ui.fmt(k["incidents_per_day"]), OBSERVED,
                        spark=ui.spark_bars(mn["incidents_per_day"], title="Monthly incidents per day"),
                        sub=f"{alt_name}: {ui.fmt(alt['incidents_per_day'])} | {k['incidents']:,} incidents")
        with c[1]:
            ui.kpi_card("Delay-minutes per day", ui.fmt(k["delay_minutes_per_day"], 0), OBSERVED,
                        spark=ui.spark_line(mn["minutes_per_day"], title="Monthly delay-minutes per day"),
                        sub=f"{alt_name}: {ui.fmt(alt['delay_minutes_per_day'], 0)}")
        with c[2]:
            ui.kpi_card("Severe incidents (30+ min)", f"{ui.fmt(k['severe_rate_pct'])} %", OBSERVED,
                        spark=ui.spark_bars(mn["severe_share_pct"], color=theme.PINK, title="Monthly severe share"),
                        sub=f"Extreme (60+ min): {ui.fmt(k['extreme_rate_pct'])} % | {alt_name}: {ui.fmt(alt['severe_rate_pct'])} %")
        with c[3]:
            ui.kpi_card("P90 delay", f"{ui.fmt(k['p90_delay'], 0)} min", OBSERVED,
                        spark=ui.seg_bar([(lab, mix[lab], col) for lab, col in zip(mix.index, SEV_COLORS)],
                                         title="Share of incidents by delay band"),
                        sub=f"Median {ui.fmt(k['median_delay'], 0)} min | {alt_name}: P90 {ui.fmt(alt['p90_delay'], 0)} min")

    with ui.panel("trend"):
        with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
            st.markdown(f'<div class="tiq-ph"><div class="pt">Monthly trend by mode</div>{ui.badge(OBSERVED)}</div>', unsafe_allow_html=True)
            metric = st.segmented_control("Measure", ["Incidents per day", "Severe share"], default="Incidents per day",
                                          required=True, label_visibility="collapsed", key="ov_metric")
        m = sources.monthly_series(daily)
        if metric == "Severe share":
            st.plotly_chart(charts.monthly_trend(m, "severe_share_pct", "% of incidents 30+ min"), width="stretch", config=charts.CONFIG, theme=None)
        else:
            st.plotly_chart(charts.monthly_trend(m, "incidents_per_day", "incidents per day"), width="stretch", config=charts.CONFIG, theme=None)
        ui.note("Click a legend item to hide or show it; double-click to show it alone.")

    t = data.mode_table(f)
    b1, b2 = st.columns(2, gap=None)
    with b1:
        with ui.panel("freq-mode"):
            ui.panel_header("Frequency by mode", "freq-mode", ui.badge(OBSERVED), sub="Incidents per day and share of incidents")
            tot = t["incidents"].sum()
            ui.cat_list([(md.title(), f"{t.loc[md, 'incidents_per_day']:.1f}/day", f"{t.loc[md, 'incidents'] / tot:.0%}",
                          theme.MODE_COLORS[md]) for md in t.index],
                        bar=[(md, t.loc[md, "incidents"], theme.MODE_COLORS[md]) for md in t.index])
    with b2:
        with ui.panel("sev-mode"):
            ui.panel_header("Severity by mode", "sev-mode", ui.badge(OBSERVED), sub="Median / P90 delay and share 30+ min")
            ui.cat_list([(md.title(), f"{t.loc[md, 'median_delay']:.0f} / {t.loc[md, 'p90_delay']:.0f} min",
                          f"{t.loc[md, 'severe_rate_pct']:.1f}%", theme.MODE_COLORS[md]) for md in t.index],
                        bar=[(md, t.loc[md, "severe_rate_pct"], theme.MODE_COLORS[md]) for md in t.index])
            ui.note("Subway incidents are frequent but short; bus and streetcar incidents are fewer but longer.")

with right:
    with ui.panel("findings-panel"):
        ui.panel_header("Key findings", "findings", ui.badge(OBSERVED, fixed=True),
                        menu=ui.menu_text("The six findings prioritised from Phases 3-8. Their numbers are read from the "
                                          "saved analysis results (full period) and don't change with the filters."))
        tot = t["incidents"].sum()
        seg_colors = {"bus": theme.GREEN, "streetcar": theme.LIME, "subway": "#E4E4E4"}
        ui.seg_header([(md.title(), f"{int(t.loc[md, 'incidents']):,}", t.loc[md, "incidents"] / tot, seg_colors[md]) for md in t.index])
        ui.note(f"Share of incidents by mode in the selected view ({f.scope_label()}).")
        cards = content.key_findings(v)
        sel = st.segmented_control("Show", ["All", MODEL, OBSERVED], default="All", required=True,
                                   label_visibility="collapsed", key="kf_filter")
        shown = [x for x in cards if sel == "All" or x["label"] == sel]
        with st.container(key="findings"):
            for i, fnd in enumerate(shown):
                c1, c2 = st.columns([1, 0.2], vertical_alignment="center")
                ico_bg, ico_fg = ("#EAF8EF", "#0F7A36") if fnd["label"] == MODEL else ("#F2F2F2", theme.INK)
                with c1:
                    st.markdown(f'<div class="tiq-finding"><div class="ico" style="background:{ico_bg};color:{ico_fg}">'
                                f'{cards.index(fnd) + 1}</div><div><div class="pt4">{fnd["title"]}</div><p>{fnd["text"]}</p>'
                                f'<div style="margin-top:6px">{ui.badge(fnd["label"], fnd["grade"])}</div></div></div>',
                                unsafe_allow_html=True)
                with c2:
                    st.page_link(content.PAGES[fnd["page"]], label="Details", icon=":material/chevron_right:",
                                 icon_position="right")
        ui.table_footer(f"Showing {len(shown)} of {len(cards)} findings", "Fixed analysis: Jan 2025 - Oct 2026")
        ui.limitations(["incident_log", "exposure", "diversions", "association", "fixed"], v)
