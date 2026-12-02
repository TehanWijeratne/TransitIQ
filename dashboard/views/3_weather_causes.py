import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from dashboard.components import charts, data, sources, theme, ui  # noqa: E402
from src import config  # noqa: E402
from src.analytics.kpis import kpi_table  # noqa: E402
from src.scenarios.common import DESCRIPTIVE, MODEL, OBSERVED, STRONG  # noqa: E402

ui.page_header("Weather & External Causes",
               "How weather, events and incident causes relate to disruption. Weather is linked to days, not single incidents, and none of this proves cause.")
inc = ui.guard_data()
f = ui.current_filters()
v = data.headline_values()
w = data.weather_daily()
wf = w[(w["date"] >= pd.Timestamp(f.start)) & (w["date"] <= pd.Timestamp(f.end))]
irr = data.metric("04_weather_irr.csv")
snow_bus = irr[(irr["mode"] == "bus") & (irr["term"] == "heavy_snow")].iloc[0]
cf = sources.apply_filters(inc, f)
share = cf["cause_family"].value_counts(normalize=True) * 100
monthly_w = wf.assign(m=wf["date"].dt.to_period("M")).groupby("m").agg(snow=("snow_cm", lambda s: (s >= 10).sum()),
                                                                       hot=("temp_max_c", lambda s: (s >= 32).sum()))
FAM_COLORS = [theme.GREEN, theme.LIME, theme.INK, theme.PINK, theme.ORANGE, "#BDBDBD"]

left, right = st.columns([1.1, 1], gap=None)
with left:
    with ui.panel("wx-kpis"):
        ui.panel_header("Weather and causes at a glance", "wx-kpis",
                        menu=ui.menu_text("The heavy-snow multiplier is a Phase 4 model estimate for the full period; the other "
                                          "figures respond to the filters."))
        ui.filter_note(f)
        c = st.columns(4, gap=None)
        with c[0]:
            ui.kpi_card("Heavy snow: bus incidents", f"x{snow_bus['IRR']:.2f}", MODEL,
                        rng=f"95 % CI {snow_bus['ci_low']:.2f}-{snow_bus['ci_high']:.2f}", grade=STRONG, fixed=True,
                        sub="Days with 10 cm+ snow vs similar days (month, weekday controlled)")
        with c[1]:
            ui.kpi_card("Heavy-snow days", f"{int((wf['snow_cm'] >= 10).sum())}", OBSERVED,
                        spark=ui.spark_bars(monthly_w["snow"], mark_last=False, title="Heavy-snow days per month"),
                        sub="10 cm+ at Pearson in the selected period")
        with c[2]:
            ui.kpi_card("Days reaching 32 C", f"{int((wf['temp_max_c'] >= 32).sum())}", OBSERVED,
                        spark=ui.spark_bars(monthly_w["hot"], color=theme.PINK, mark_last=False, title="Days reaching 32 C per month"),
                        sub="Daily maximum, selected period")
        with c[3]:
            ui.kpi_card("Largest cause group", f"{share.iloc[0]:.0f} %", OBSERVED,
                        spark=ui.seg_bar([(n, share[n], FAM_COLORS[i % 6]) for i, n in enumerate(share.index)]),
                        sub=f"{share.index[0]} ({f.scope_label()})")

    with ui.panel("wx-bands"):
        ui.panel_header("Daily incidents by weather band", "wx-bands", ui.badge(OBSERVED),
                        sub="Average incidents per day in each band, with a bootstrap 95 % CI and the number of days. Raw averages: "
                            "snow days are also winter days, so compare with the model estimates in the right-hand column.")
        a, b = st.columns(2)
        dim = a.selectbox("Weather measure", ["snow_band", "rain_band", "temp_band"], key="wx_dim",
                          format_func={"snow_band": "Snowfall", "rain_band": "Rainfall", "temp_band": "Mean temperature"}.get)
        causes = b.multiselect("Cause group (optional)", sorted(inc["cause_family"].unique()), default=[], placeholder="All causes",
                               key="wx_causes")
        rates = data.daily_rate(f, (dim, "mode"), tuple(causes) or None)
        order = {"snow_band": config.SNOW_LABELS, "rain_band": config.RAIN_LABELS, "temp_band": config.TEMP_LABELS}[dim]
        rates[dim] = pd.Categorical(rates[dim].astype(str), order, ordered=True)
        rates = rates.sort_values([dim, "mode"])
        rates["label"] = "n=" + rates["days"].astype(str)
        st.plotly_chart(charts.bar_ci(rates, dim, "mean", "ci_low", "ci_high", color_by="mode", ytitle="incidents per day",
                                      text="label"), width="stretch", config=charts.CONFIG, theme=None)
        ui.note("Click a legend item to hide or show it; double-click to show it alone.")


    with ui.panel("wx-events"):
        ui.panel_header("Event-related incidents", "wx-events", ui.badge(OBSERVED, DESCRIPTIVE),
                        sub="Based on TTC incident cause codes MFPR / MTPR (parades, marches, races). This is NOT an independent "
                            "event dataset: events that caused no logged incident are invisible, so this can't measure how often "
                            "events disrupt service.")
        ev = cf[cf["is_event_cause"]]
        if ev.empty:
            st.info("No event-coded incidents in the selected period and modes.")
        else:
            em = ev.groupby(["year_month", "mode"]).size().rename("incidents").reset_index()
            fig = go.Figure()
            for md, g in em.groupby("mode"):
                fig.add_bar(x=pd.to_datetime(g["year_month"]), y=g["incidents"], name=md.title(), marker_color=theme.MODE_COLORS[md])
            fig.update_layout(barmode="stack", height=230, yaxis_title="event-coded incidents per month",
                              bargap=0.45, xaxis=dict(tickformat="%b %y", showgrid=False))
            st.plotly_chart(charts.legend_bars(fig), width="stretch", config=charts.CONFIG, theme=None)
            ui.note(f"{len(ev):,} event-coded incidents in total; median delay {ev['min_delay'].median():.0f} min.")

    with ui.panel("wx-traffic"):
        ui.panel_header("Traffic congestion", "wx-traffic", ui.badge(OBSERVED))
        ui.banner("<b>Not available.</b> The data contains no traffic or congestion measure, so congestion can't be analysed. "
                  "Incident codes such as traffic-related delays describe single incidents, not network congestion.", "warn")

with right:
    with ui.panel("wx-causes"):
        with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute", key="ph-wx-causes"):
            st.markdown(f'<div class="tiq-ph"><div class="pt">Why incidents happen</div>{ui.badge(OBSERVED)}</div>', unsafe_allow_html=True)
            cm = st.segmented_control("Mode", [m for m in sources.MODES if m in f.modes], default=f.modes[0], required=True,
                                      format_func=str.title, label_visibility="collapsed", key="cause_mode")
        x = cf[cf["mode"] == cm]
        k = kpi_table(x, by="cause_family", n_days=f.n_days)
        k["share_incidents"] = k["incidents"] / k["incidents"].sum() * 100
        k["share_minutes"] = k["delay_minutes"] / k["delay_minutes"].sum() * 100
        k = k.sort_values("share_incidents", ascending=False)
        top3 = k.head(3)
        ui.seg_header([(n, f"{int(r['incidents']):,}", r["share_incidents"] / 100, [theme.GREEN, theme.LIME, "#E4E4E4"][i])
                       for i, (n, r) in enumerate(top3.iterrows())])
        ui.note(f"The three largest cause groups by number of incidents ({cm}, {f.scope_label()}).")
        st.write("")
        st.markdown('<div class="tiq-ph"><div class="pt" style="font-size:14px !important">Share of incidents vs share of delay-minutes</div></div>',
                    unsafe_allow_html=True)
        ui.cat_list([(n, f"{r['share_incidents']:.1f}% inc.", f"{r['share_minutes']:.1f}% min",
                      FAM_COLORS[i % 6]) for i, (n, r) in enumerate(k.iterrows())],
                    bar=[(n, r["share_incidents"], FAM_COLORS[i % 6]) for i, (n, r) in enumerate(k.iterrows())])
        ui.note("A cause can be common but short, or rare but long: compare each group's share of incidents with its share of "
                "delay-minutes.")
        if cm == "bus":
            ui.note(f"The largest single bus code is a catch-all 'equipment: other' (EFO), {v['efo_pct_bus']:.1f} % of bus incidents "
                    "(diversions excluded), so the biggest cause can't be acted on as currently coded.")

    with ui.panel("wx-effects"):
        ui.panel_header("Weather effects, controlling for month and weekday", "wx-effects", ui.badge(MODEL, fixed=True),
                        sub="Incidence rate ratios from the Phase 4 negative binomial models (HAC errors). 1 = no difference.")
        terms = {"light_snow": "Light snow", "moderate_snow": "Moderate snow", "heavy_snow": "Heavy snow (10 cm+)",
                 "extreme_cold": "Extreme cold", "heavy_rain": "Heavy rain (15 mm+)"}
        t = irr[irr["term"].isin(terms) & irr["mode"].isin(f.modes)].copy()
        t["label"] = t["mode"].str.title() + ": " + t["term"].map(terms)
        t = t.sort_values(["mode", "term"])
        st.plotly_chart(charts.interval_rows(t, "label", "IRR", "ci_low", "ci_high", xtitle="incidence rate ratio (95 % CI)", ref=1),
                        width="stretch", config=charts.CONFIG, theme=None)
        ui.note("Evidence: bus heavy snow strong; subway moderate; streetcar counts insufficient (Phase 4).")
        d = data.daily(f).groupby(["date", "snow_cm"], as_index=False)["weather_cause_incidents"].sum()   # network per day
        wc = d.groupby(d["snow_cm"] >= 10)["weather_cause_incidents"].mean()
        if True in wc.index and False in wc.index:
            ui.banner(f"Check that the weather link is real: incidents the TTC itself coded as weather-related averaged "
                      f"<b>{wc[True]:.1f} per day on heavy-snow days</b> vs {wc[False]:.1f} on other days (selected modes combined).")

with ui.panel("wx-notes"):
    ui.how_sure("The heavy-snow association for buses is strong: it holds in both winters, after controlling for month and weekday, "
                "and grows with snowfall. The other weather effects are smaller or less certain.",
                "Negative binomial regression of daily incidents on snow bands, extreme cold (mean < -10 C), heavy rain (15 mm+), "
                "month, weekday, holidays and trend; HAC (Newey-West, 7 lags) standard errors. Sensitivity checks in "
                "`reports/metrics/04_heavy_snow_sensitivity.csv`.")
    ui.limitations(["association", "few_storms", "weather_point", "events", "traffic", "fixed"], v)
