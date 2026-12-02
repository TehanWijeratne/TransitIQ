"""Plotly chart builders in the reference style: vivid green / pink / black series, dotted light grids,
grey 11px axis text, white tooltip cards with a dashed vertical guide, and clickable legends below the plot
(click an item to hide or show that series; double-click to show only that series).
They only draw what they're given; no calculations beyond layout."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from dashboard.components.theme import GREEN, GREEN_FILL, INK, LIME, LINE, LINE_SOFT, MODE_COLORS, MUTED, ORANGE, PINK

CONFIG = {"displayModeBar": False, "responsive": True}
_SPIKE = dict(showspikes=True, spikemode="across", spikesnap="cursor", spikethickness=1, spikedash="dash", spikecolor="#9A9A9A")


def _legend(fig: go.Figure) -> go.Figure:
    """Interactive legend under the plot, in the reference's legend style (square swatches, 12.5 px text)."""
    fig.update_layout(showlegend=True, legend=dict(
        orientation="h", x=0, xanchor="left", yref="container", y=0, yanchor="bottom", title_text="",
        font=dict(size=12.5, color="#3A3A3A"), itemclick="toggle", itemdoubleclick="toggleothers", groupclick="togglegroup",
        itemsizing="constant", itemwidth=30, bgcolor="rgba(0,0,0,0)", traceorder="normal"))
    fig.update_layout(height=(fig.layout.height or 320) + 34, margin=dict(b=44))
    return fig


def _square(fig: go.Figure, name: str, color: str, group: str, symbol: str = "square") -> None:
    """A legend-only square swatch that controls a group of traces (the reference's coloured check squares)."""
    fig.add_scatter(x=[None], y=[None], mode="markers", name=name, legendgroup=group, showlegend=True, hoverinfo="skip",
                    marker=dict(symbol=symbol, size=12, color=color, line=dict(width=0)))


def legend_bars(fig: go.Figure) -> go.Figure:
    """Apply the interactive legend to a figure built in a view."""
    return _legend(fig)


def _fill(color: str, alpha: float) -> str:
    c = color.lstrip("#")
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


def monthly_trend(m: pd.DataFrame, value: str, ytitle: str) -> go.Figure:
    fig = go.Figure()
    for i, (mode, g) in enumerate(m.groupby("mode", sort=False)):
        c = MODE_COLORS[mode]
        fig.add_scatter(x=pd.to_datetime(g["year_month"]), y=g[value], mode="lines", name=mode.title(),
                        line=dict(color=c, width=2), fill="tozeroy" if mode == "bus" else None,
                        fillcolor=GREEN_FILL if mode == "bus" else None, legendgroup=mode, showlegend=False,
                        hovertemplate="%{y:.1f}<extra>" + mode.title() + "</extra>")
        _square(fig, mode.title(), c, mode)
    fig.update_layout(height=330, yaxis_title=ytitle, hovermode="x unified", xaxis=dict(**_SPIKE, tickformat="%b %y"))
    return _legend(fig)


def lines(series, ytitle: str, height: int = 230) -> go.Figure:
    """Multi-line chart with the same legend behaviour. series = [(name, x, y, colour)]."""
    fig = go.Figure()
    for name, x, y, c in series:
        fig.add_scatter(x=x, y=y, mode="lines", name=name, line=dict(color=c, width=2), legendgroup=name, showlegend=False,
                        hovertemplate="%{y:,.0f}<extra>" + name + "</extra>")
        _square(fig, name, c, name)
    fig.update_layout(height=height, yaxis_title=ytitle, hovermode="x unified", xaxis=dict(**_SPIKE, tickformat="%b %y"))
    return _legend(fig)


def freq_severity_scatter(p: pd.DataFrame, q_freq: tuple[float, float], q_sev: tuple[float, float],
                          highlight: list[str] | None = None) -> go.Figure:
    """Phase 7 two-dimensional view. Quartile lines; hollow markers for provisional routes; pink = '30' flag."""
    fig = go.Figure()
    groups = [("Rankable", False, "circle", GREEN, "Rankable route"),
              ("Rankable", True, "circle", PINK, "Rankable, 'exactly 30' flag (weak severity reading)"),
              ("Provisional", False, "circle-open", GREEN, "Provisional (not classified)"),
              ("Provisional", True, "circle-open", PINK, "Provisional, 'exactly 30' flag")]
    for suff, flagged, sym, col, name in groups:
        g = p[(p["data_sufficiency"] == suff) & (p["flag_30_recording"].astype(bool) == flagged)]
        if g.empty:
            continue
        fig.add_scatter(
            x=g["incidents_per_day"], y=g["over30_rate_pct"], mode="markers", name=name,
            marker=dict(symbol=sym, size=8, color=col, opacity=0.9, line=dict(width=1.3, color=col)),
            customdata=np.stack([g["line"], g["ipd_ci_low"], g["ipd_ci_high"], g["over30_ci_low"], g["over30_ci_high"],
                                 g["incidents"], g["profile_display"]], axis=1),
            hovertemplate=("<b>%{customdata[0]}</b><br>%{customdata[6]}<br>Incidents/day %{x:.2f} "
                           "[%{customdata[1]:.2f}-%{customdata[2]:.2f}]<br>> 30 min %{y:.1f} % "
                           "[%{customdata[3]:.1f}-%{customdata[4]:.1f}]<br>%{customdata[5]} incidents<extra></extra>"))
    for x in q_freq:
        fig.add_vline(x=x, line=dict(color="#C9C9C9", dash="dash", width=1))
    for y in q_sev:
        fig.add_hline(y=y, line=dict(color="#C9C9C9", dash="dash", width=1))
    for name in highlight or []:
        r = p[p["line"] == name]
        if len(r):
            fig.add_annotation(x=np.log10(r["incidents_per_day"].iloc[0]), y=r["over30_rate_pct"].iloc[0], text=name,  # log axis
                               showarrow=True, arrowhead=0, arrowcolor="#BDBDBD", ax=30,
                               ay=-22 - 14 * (len(fig.layout.annotations) % 3), font=dict(size=11, color=INK),
                               bgcolor="white", bordercolor=LINE, borderpad=3)
    fig.update_xaxes(tickvals=[0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10], ticktext=["0.05", "0.1", "0.2", "0.5", "1", "2", "5", "10"])
    fig.update_layout(height=430, xaxis_title="Frequency: incidents per day (log scale)", xaxis_type="log",
                      yaxis_title="Severity: % of incidents > 30 min")
    return _legend(fig)


def interval_rows(df: pd.DataFrame, label_col: str, est: str, lo: str, hi: str, lo80: str | None = None,
                  hi80: str | None = None, color: str = GREEN, xtitle: str = "", ref: float | None = None,
                  height: int | None = None) -> go.Figure:
    """Horizontal interval chart (thin = 95 %, thick = 80 %). Used for the snow ladder and effect plots."""
    d = df.reset_index(drop=True)
    fig = go.Figure()
    y = list(range(len(d)))[::-1]
    for i, r in d.iterrows():
        yy = y[i]
        fig.add_scatter(x=[r[lo], r[hi]], y=[yy, yy], mode="lines", line=dict(color=color, width=2), showlegend=False,
                        hoverinfo="skip")
        if lo80 and pd.notna(r.get(lo80)):
            fig.add_scatter(x=[r[lo80], r[hi80]], y=[yy, yy], mode="lines", line=dict(color=color, width=8),
                            opacity=0.35, showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=d[est], y=y, mode="markers", marker=dict(color=INK, size=8), showlegend=False,
                    customdata=np.stack([d[lo], d[hi]], axis=1),
                    hovertemplate="%{x:.2f} [%{customdata[0]:.2f}-%{customdata[1]:.2f}]<extra></extra>")
    if ref is not None:
        fig.add_vline(x=ref, line=dict(color="#9A9A9A", dash="dash", width=1))
    fig.update_yaxes(tickvals=y, ticktext=d[label_col].tolist(), tickfont=dict(size=11.5, color="#3A3A3A"), showgrid=False)
    fig.update_layout(height=height or 60 + 40 * len(d), xaxis_title=xtitle, margin=dict(l=10, r=8, t=6, b=8))
    return fig


def bar_ci(df: pd.DataFrame, x: str, y: str, lo: str, hi: str, color_by: str | None = None, ytitle: str = "",
           text: str | None = None) -> go.Figure:
    fig = go.Figure()
    groups = df.groupby(color_by, sort=False) if color_by else [(None, df)]
    for key, g in groups:
        fig.add_bar(x=g[x].astype(str), y=g[y], name=str(key).title() if key else None,
                    marker=dict(color=MODE_COLORS.get(key, GREEN) if key else GREEN, line=dict(width=0)),
                    error_y=dict(type="data", symmetric=False, array=(g[hi] - g[y]).clip(lower=0),
                                 arrayminus=(g[y] - g[lo]).clip(lower=0), color="#9A9A9A", thickness=1, width=3),
                    text=g[text] if text else None, textposition="outside" if text else None,
                    textfont=dict(size=10, color=MUTED), hovertemplate="%{x}: %{y:.2f}<extra></extra>")
    fig.update_layout(height=320, yaxis_title=ytitle, barmode="group", xaxis_title=None, showlegend=False, bargap=0.3,
                      bargroupgap=0.12)
    return _legend(fig) if color_by else fig


def heatmap(pivot: pd.DataFrame, title: str, zfmt: str = ".1f") -> go.Figure:
    fig = go.Figure(go.Heatmap(z=pivot.to_numpy(), x=pivot.columns, y=[str(i)[:3] for i in pivot.index], xgap=2, ygap=2,
                               colorscale=[[0, "#F4FBF6"], [0.45, "#9BE3B4"], [0.8, GREEN], [1, "#0F7A36"]],
                               hovertemplate="%{y} %{x}:00 - %{z:" + zfmt + "}<extra></extra>",
                               colorbar=dict(title=dict(text=title, font=dict(size=11)), thickness=8, outlinewidth=0,
                                             tickfont=dict(size=10))))
    fig.update_layout(height=300, xaxis=dict(title="Hour of day", showgrid=False, dtick=2),
                      yaxis=dict(autorange="reversed", showgrid=False))
    return fig


def storm_days(sd: pd.DataFrame) -> go.Figure:
    x = [f"{d}<br>{c:.0f} cm" for d, c in zip(sd["date"], sd["snow_cm"])]
    fig = go.Figure()
    fig.add_bar(x=x, y=sd["model_expected_without_snow"], name="Model: same day without heavy snow", marker_color="#E3E3E3")
    fig.add_bar(x=x, y=sd["actual_incidents"], name="Observed", marker_color=GREEN)
    fig.add_scatter(x=x, y=sd["model_expected"], mode="markers", name="Model with heavy snow (95 % interval)",
                    marker=dict(color=INK, size=8, symbol="diamond"),
                    error_y=dict(type="data", symmetric=False, array=sd["model_95_high"] - sd["model_expected"],
                                 arrayminus=sd["model_expected"] - sd["model_95_low"], color=INK, thickness=1.2, width=4))
    fig.update_layout(height=330, barmode="group", yaxis_title="bus incidents", bargap=0.3)
    return _legend(fig)


def hvac_scatter(season: pd.DataFrame, chosen: float, reference: float) -> go.Figure:
    fig = go.Figure()
    for yr, sym in ((2025, "circle"), (2026, "square")):
        g = season[season["year"] == yr]
        o, f = g[g["first_spell"] == 0], g[g["first_spell"] == 1]
        fig.add_scatter(x=o["temp_max_c"], y=o["hvac"], mode="markers", name=f"{yr}",
                        marker=dict(symbol=sym, size=6, color=GREEN if yr == 2025 else INK, opacity=.45),
                        customdata=o["date"].dt.strftime("%d %b %Y"), hovertemplate="%{customdata}: %{x} C, %{y} incidents<extra></extra>")
        fig.add_scatter(x=f["temp_max_c"], y=f["hvac"], mode="markers", name=f"{yr} first hot spell", marker=dict(symbol=sym, size=11, color=PINK),
                        customdata=f["date"].dt.strftime("%d %b %Y"), hovertemplate="%{customdata}: %{x} C, %{y} incidents<extra></extra>")
    fig.add_vline(x=reference, line=dict(color="#9A9A9A", dash="dash", width=1), annotation_text=f"{reference:.0f} C reference",
                  annotation_position="top left", annotation_font=dict(size=11, color=MUTED))
    fig.add_vrect(x0=chosen - 1, x1=chosen + 1, fillcolor=LIME, opacity=0.25, line_width=0)
    fig.update_layout(height=360, xaxis_title="Daily maximum temperature (C), May-September", yaxis_title="Bus HVAC incidents per day")
    return _legend(fig)


def stacked_minutes(df: pd.DataFrame, x: str, parts: list[tuple[str, str, str]], ytitle: str, horizontal: bool = False) -> go.Figure:
    fig = go.Figure()
    for col, name, color in parts:
        if horizontal:
            fig.add_bar(y=df[x], x=df[col], name=name, marker_color=color, orientation="h")
        else:
            fig.add_bar(x=df[x], y=df[col], name=name, marker_color=color)
    fig.update_layout(barmode="stack", height=360 if not horizontal else 50 + 24 * len(df), bargap=0.35,
                      **({"xaxis_title": ytitle} if horizontal else {"yaxis_title": ytitle}))
    if horizontal:
        fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(size=11, color="#3A3A3A"))
    return _legend(fig)


def hbar(labels, values, color: str = GREEN, xtitle: str = "", err_lo=None, err_hi=None, height: int | None = None) -> go.Figure:
    fig = go.Figure(go.Bar(y=labels, x=values, orientation="h", marker_color=color,
                           error_x=(dict(type="data", symmetric=False, array=err_hi, arrayminus=err_lo, color="#9A9A9A",
                                         thickness=1, width=3) if err_lo is not None else None),
                           hovertemplate="%{y}: %{x:.2f}<extra></extra>"))
    fig.update_layout(height=height or 50 + 24 * len(labels), xaxis_title=xtitle,
                      yaxis=dict(autorange="reversed", showgrid=False, tickfont=dict(size=11, color="#3A3A3A")), bargap=0.35)
    return fig


def grouped_hbar(cats, series: list[tuple[str, list, str]], xtitle: str = "") -> go.Figure:
    fig = go.Figure()
    for name, vals, color in series:
        fig.add_bar(y=cats, x=vals, name=name, orientation="h", marker_color=color, hovertemplate="%{y}: %{x:.1f}<extra>" + name + "</extra>")
    fig.update_layout(barmode="group", height=60 + 44 * len(cats), xaxis_title=xtitle, bargap=0.3,
                      yaxis=dict(autorange="reversed", showgrid=False, tickfont=dict(size=11.5, color="#3A3A3A")))
    return _legend(fig)


def month_bars(x, series: list[tuple[str, list, str]], ytitle: str = "", stacked: bool = True) -> go.Figure:
    fig = go.Figure()
    for name, vals, color in series:
        fig.add_bar(x=x, y=vals, name=name, marker_color=color, hovertemplate="%{x|%b %Y}: %{y:,.0f}<extra>" + name + "</extra>")
    fig.update_layout(barmode="stack" if stacked else "group", height=280, yaxis_title=ytitle, bargap=0.45,
                      xaxis=dict(tickformat="%b %y", showgrid=False))
    return _legend(fig)


__all__ = ["CONFIG", "monthly_trend", "lines", "legend_bars", "freq_severity_scatter", "interval_rows", "bar_ci", "heatmap", "storm_days",
           "hvac_scatter", "stacked_minutes", "hbar", "grouped_hbar", "month_bars", "ORANGE"]
