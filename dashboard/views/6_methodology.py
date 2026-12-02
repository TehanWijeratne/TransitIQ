import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from dashboard.components import content, data, sources, theme, ui  # noqa: E402
from src import config  # noqa: E402
from src.scenarios.common import DESCRIPTIVE, HYPOTHETICAL, MODEL, MODERATE, OBSERVED, ROUGH, STRONG  # noqa: E402

ui.page_header("Data Quality & Methodology",
               "Where the data comes from, how it was cleaned, what each measure means, how far the models can be trusted, "
               "and what the analysis can't say.")
inc = ui.guard_data()
v = data.headline_values()
log = sources.cleaning_log()
steps = pd.DataFrame(log["steps"])

left, right = st.columns([1.1, 1], gap=None)
with left:
    with ui.panel("md-kpis"):
        ui.panel_header("Dataset", "md-kpis", ui.badge(OBSERVED))
        c = st.columns(4, gap=None)
        removed = int(steps.iloc[0]["rows_after"]) - len(inc)
        with c[0]:
            ui.kpi_card("Raw records", f"{int(steps.iloc[0]['rows_after']):,}", OBSERVED,
                        spark=ui.seg_bar([("Kept", len(inc), theme.GREEN), ("Removed", removed, theme.PINK)]),
                        sub="Bus + streetcar + subway files")
        with c[1]:
            mc = inc["mode"].value_counts()
            ui.kpi_card("Clean incidents", f"{len(inc):,}", OBSERVED,
                        spark=ui.seg_bar([(m, mc.get(m, 0), theme.MODE_COLORS[m]) for m in sources.MODES]),
                        sub=f"{config.STUDY_START} to {config.STUDY_END}")
        with c[2]:
            ui.kpi_card("Days", f"{inc['date'].nunique()}", OBSERVED, sub="Every day has weather data")
        with c[3]:
            ui.kpi_card("Subway stations", f"{inc.loc[inc['mode'] == 'subway', 'station'].nunique()}", OBSERVED,
                        sub="After name standardisation")
    with st.container(key="tiq-tabs-md"):
        t_def, t_dq, t_mod, t_lim = st.tabs(["Definitions", "Data quality", "Models & validation", "Limitations"])
        with t_def:
            ui.table(pd.DataFrame(content.DEFINITIONS, columns=["Term", "Definition"]),
                     [("Term", "Term", None, "l"), ("Definition", "Definition", None, "l")], wrap=True)
        with t_dq:
            ui.note("Data-quality findings that shape how the numbers should be read. All " + ui.badge(OBSERVED))
            bus = inc[(inc["mode"] == "bus") & ~inc["is_diversion"] & (inc["min_delay"] > 0)]
            sub = inc[inc["mode"] == "subway"]
            at22 = sub[(sub["timestamp"].dt.hour == 22) & (sub["timestamp"].dt.minute == 0)]
            rows = [
                ("Delays logged as exactly 30 min", f"{v['exactly_30_pct']:.1f} % of bus incidents of 30+ min (diversions excluded)",
                 "Route severity uses > 30 min; affected routes are flagged."),
                ("Minimum gap = 2 x delay", f"{(bus['min_gap'] == 2 * bus['min_delay']).mean() * 100:.1f} % of bus incidents with delay",
                 "The gap field is largely derived, so it can't test the service-gap explanation for overnight severity."),
                ("Subway 22:00 logging spike", f"{len(at22):,} subway entries at exactly 22:00; "
                                               f"{(at22['min_delay'] == 0).mean() * 100:.0f} % with zero delay",
                 "Flagged on the Temporal page; not real disruption."),
                ("Catch-all cause code", f"EFO 'equipment: other' = {v['efo_pct_bus']:.1f} % of bus incidents (diversions excluded)",
                 "The largest bus cause can't be acted on as coded."),
                ("Bus route '999'", f"{int((inc['line'] == '999').sum()):,} records with a placeholder route",
                 "Excluded from route rankings; data unchanged."),
                ("Day label", "The source's day-of-week label was wrong on 2026-04-26", "Day of week is derived from the date."),
                ("Double-encoded text", "Some cause descriptions were stored with broken accents", "Repaired on load."),
            ]
            ui.table(pd.DataFrame(rows, columns=["Issue", "Measured", "How it's handled"]),
                     [("Issue", "Issue", None, "l"), ("Measured", "Measured", None, "l"), ("How it's handled", "How it's handled", None, "l")], wrap=True)
        with t_mod:
            st.markdown('<div class="tiq-ph"><div class="pt" style="font-size:14px !important">Daily incident forecasting (Phase 6)</div>'
                        + ui.badge(MODEL, fixed=True) + "</div>", unsafe_allow_html=True)
            mm = data.metric("06_model_metrics.csv")
            sel = data.metric_json("06_selection_summary.json")
            rows = []
            for lvl, s in sel.items():
                chosen = mm[(mm["level"] == lvl) & (mm["model"] == s["selected_model"])].iloc[0]
                basel = mm[(mm["level"] == lvl) & (mm["model"] == s["best_baseline"])].iloc[0]
                cov = s.get("intervals", {})
                rows.append({"Series": lvl.title(), "Selected model": s["selected_model"], "2026 test MAE": chosen["MAE"],
                             "Best baseline": s["best_baseline"], "Baseline MAE": basel["MAE"],
                             "80 % interval coverage": cov.get("NB 80% interval coverage")})
            ui.table(pd.DataFrame(rows), [("Series", "Series", None, "l"), ("Selected model", "Selected model", None, "l"),
                                          ("2026 test MAE", "2026 MAE", "{:.1f}", "r"), ("Best baseline", "Best baseline", None, "l"),
                                          ("Baseline MAE", "Baseline MAE", "{:.1f}", "r"),
                                          ("80 % interval coverage", "80 % coverage", "{:.2f}", "r")], wrap=True)
            ui.note("Selection used 2025 only (rolling-origin cross-validation; simplest model within 5 % of the best). 2026 was a "
                    "one-time out-of-sample test. The negative binomial model beats the baselines for the network and buses; tree "
                    "models never won. Weather inputs use observed weather as a stand-in for a perfect forecast.")
            st.markdown('<div class="tiq-ph" style="margin-top:12px"><div class="pt" style="font-size:14px !important">Scenario checks (Phase 8)</div></div>',
                        unsafe_allow_html=True)
            s8 = data.metric_json("08_scenario_summary.json")
            st.markdown(
                f"- **Heavy snow:** {v['storm_days_inside']} of {v['storm_days']} storm days inside the model's 95 % interval; storm "
                f"bootstrap of {s8['snow_storm_bootstrap_refits']} refits ({s8['snow_storm_bootstrap_failed']} failed).\n"
                f"- **Heat:** decision `{s8['heat_decision']}`; rules passed: "
                + ", ".join(f"{k} {'yes' if ok else 'no'}" for k, ok in s8["heat_rules_passed"].items()) + ".\n"
                f"- **Route ranges:** 2025-based 80 % ranges covered {v['backtest_cov80_bus']:.0%} (bus) and "
                f"{v['backtest_cov80_streetcar']:.0%} (streetcar) of 2026 30-day totals.")
            st.markdown('<div class="tiq-ph" style="margin-top:6px"><div class="pt" style="font-size:14px !important">Statistical methods (Phases 4 and 7)</div></div>',
                        unsafe_allow_html=True)
            st.markdown("- Group comparisons: Kruskal-Wallis with epsilon-squared, Mann-Whitney with Holm correction, Cliff's delta.\n"
                        "- Rates: Wilson 95 % CIs. Daily means: bootstrap CIs. Quantiles: exact order-statistic CIs.\n"
                        "- Daily counts: negative binomial regression with HAC (Newey-West, 7 lags) errors, month and weekday controls.\n"
                        "- Overnight severity: logistic regression with route-clustered errors.\n"
                        "- Route classes: 'high' or 'low' only when the whole 95 % CI clears the mode's quartile.")
        with t_lim:
            for k in content.LIMITATION_KEYS:
                st.markdown(f"- {content.limitation(k, v)}")
    with ui.panel("md-repro"):
        ui.panel_header("Reproducibility", "md-repro")
        st.code("python -m src.data.download      # raw TTC + ECCC files\n"
                "python -m src.data.clean         # data/processed/*.parquet\n"
                "python -m src.scenarios.build    # Phase 8 results (seed 42)\n"
                "streamlit run dashboard/app.py", language="powershell")
        val = data.metric("05_sql_validation.csv")
        st.markdown(f"- **SQL Server star schema:** {int(val['passed'].sum())} of {len(val)} validation checks against the Parquet data "
                    "passed. The dashboard reads Parquet by default; set `TRANSITIQ_DATA_BACKEND=sql` to read the by-mode KPI table "
                    "from the `kpi.vw_mode_kpis` view instead.")
        st.markdown("- **Tests:** `python -m pytest` runs the project's automated tests, including dashboard tests that check every "
                    "headline figure against its source.")
        st.markdown(f"- **Backend in use:** `{sources.BACKEND}`.")
        st.markdown("- **Why not the original Kaggle dataset?** It was assessed first and rejected: its patterns were consistent with "
                    "synthetic data and it showed no usable signal (case study: `docs/00_initial_dataset_assessment.md`).")

with right:
    with ui.panel("md-sources"):
        ui.panel_header("Sources and attribution", "md-sources", ui.badge(OBSERVED))
        ui.table(pd.DataFrame(content.SOURCES, columns=["Dataset", "Publisher", "Attribution"]),
                 [("Dataset", "Dataset", None, "l"), ("Publisher", "Publisher", None, "l"), ("Attribution", "Attribution", None, "l")], wrap=True)
    with ui.panel("md-evidence"):
        ui.panel_header("Evidence labels and grades", "md-evidence")
        for lab in (OBSERVED, MODEL, HYPOTHETICAL):
            st.markdown(f"{ui.badge(lab)} <span class='tiq-note'>{content.EVIDENCE_HELP[lab]}</span>", unsafe_allow_html=True)
        for g in (STRONG, MODERATE, ROUGH, DESCRIPTIVE):
            st.markdown(f"{ui.grade_chip(g)} <span class='tiq-note'>{content.GRADE_HELP[g]}</span>", unsafe_allow_html=True)
    with ui.panel("md-clean"):
        ui.panel_header("Cleaning log", "md-clean", ui.badge(OBSERVED),
                        sub="Raw files are never edited. The full log is in data/processed/cleaning_log.json and docs/cleaning_log.md.")
        ui.table(steps, [("step", "Step", None, "l"), ("rows_affected", "Rows affected", "{:,.0f}", "r"),
                         ("rows_after", "Rows after", "{:,.0f}", "r"), ("note", "Note", None, "l")], height=360, wrap=True)
