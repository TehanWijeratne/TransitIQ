"""Reusable interface pieces in the reference design language: top bar, sub-bar filters, hairline panels,
KPI blocks with mini charts, segmented share headers, category lists, tables, chips and notes."""

from __future__ import annotations

import html
from contextlib import contextmanager

import numpy as np
import pandas as pd
import streamlit as st

from dashboard.components import content, theme
from dashboard.components.sources import MODES, STUDY_END, STUDY_START, DataMissingError, Filters
from src.scenarios.common import HYPOTHETICAL, MODEL, OBSERVED

_BADGE_CLASS = {OBSERVED: "tiq-obs", MODEL: "tiq-mod", HYPOTHETICAL: "tiq-hyp"}
FIXED_TEXT = "Fixed analysis: Jan 2025 - Oct 2026"
NAV_SLUGS = ["overview", "routes", "weather", "temporal", "scenarios", "methodology"]

_LOGO = ('<svg width="16" height="16" viewBox="0 0 16 16" fill="none"><circle cx="3.5" cy="12.5" r="2" fill="white"/>'
         '<circle cx="12.5" cy="3.5" r="2" fill="white"/><path d="M3.5 12.5 C3.5 7 12.5 9 12.5 3.5" stroke="white" '
         'stroke-width="1.8" fill="none" stroke-linecap="round"/></svg>')
_CAL = ('<svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="#6E6E6E" stroke-width="1.4"><rect x="2" y="3" '
        'width="12" height="11" rx="2"/><path d="M2 6.5h12M5.5 1.5v3M10.5 1.5v3"/></svg>')
_CLOCK = ('<svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="#6E6E6E" stroke-width="1.4"><circle cx="8" cy="8" '
          'r="6"/><path d="M8 4.8V8l2.2 1.4"/></svg>')


# ------------------------------------------------------------------ chips
def badge(label: str, grade: str | None = None, fixed: bool = False) -> str:
    """HTML for an evidence chip (+ optional grade chip, + optional 'fixed analysis' chip)."""
    out = f'<span class="tiq-badge {_BADGE_CLASS[label]}" title="{html.escape(content.EVIDENCE_HELP[label])}">{label}</span>'
    if grade:
        out += f'<span class="tiq-badge tiq-grade" title="{html.escape(content.GRADE_HELP.get(grade, grade))}">{grade}</span>'
    if fixed:
        out += f'<span class="tiq-badge tiq-fixed" title="{html.escape(content._LIMITATIONS["fixed"])}">{FIXED_TEXT}</span>'
    return out


def grade_chip(grade: str) -> str:
    return f'<span class="tiq-badge tiq-grade" title="{html.escape(content.GRADE_HELP.get(grade, grade))}">{grade}</span>'


_VEHICLE = {
    "bus": '<rect x="2.5" y="2" width="11" height="9.5" rx="2.2"/><path d="M2.5 7h11"/><circle cx="5.5" cy="13" r="1.2"/><circle cx="10.5" cy="13" r="1.2"/>',
    "streetcar": '<path d="M8 1.5v2M5 1.5h6"/><rect x="3" y="3.5" width="10" height="8.5" rx="2"/><path d="M3 8h10M5 14.5l1-2.5M11 14.5l-1-2.5"/>',
    "subway": '<rect x="3" y="2" width="10" height="10" rx="3"/><circle cx="6" cy="9" r=".8"/><circle cx="10" cy="9" r=".8"/><path d="M3 6h10M5 14.5l1.2-2.5M11 14.5l-1.2-2.5"/>',
}


def route_chip(mode: str, text: str = "") -> str:
    """Small rounded icon tile before a route or station name (the reference's company-logo tiles)."""
    bg = {"bus": "#EAF8EF", "streetcar": "#FDECF0", "subway": "#F1F1F1"}.get(mode, "#F1F1F1")
    fg = {"bus": "#0F7A36", "streetcar": "#B3264A", "subway": theme.INK}.get(mode, theme.INK)
    svg = (f'<svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="{fg}" stroke-width="1.5" '
           f'stroke-linecap="round" stroke-linejoin="round">{_VEHICLE.get(mode, _VEHICLE["bus"])}</svg>')
    return f'<span class="tiq-chip" style="background:{bg}" title="{html.escape(str(mode).title())}">{svg}</span>'


# ------------------------------------------------------------------ chrome (rendered by app.py on every page)
def inject_css(active: str) -> None:
    st.markdown(theme.CSS, unsafe_allow_html=True)
    st.markdown(f"""<style>.st-key-nav-{active} [data-testid="stPageLink"] a {{ border-bottom-color: {theme.INK} !important; }}
.st-key-nav-{active} [data-testid="stPageLink"] a p, .st-key-nav-{active} [data-testid="stPageLink"] a span
{{ color: {theme.INK} !important; font-weight: 600 !important; }}</style>""", unsafe_allow_html=True)


def topbar(pages: list, slugs: list[str]) -> None:
    with st.container(key="tiq-topbar", horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
        st.markdown(f'<div class="tiq-logo"><div class="mark">{_LOGO}</div>TransitIQ</div>', unsafe_allow_html=True)
        with st.container(key="tiq-nav", horizontal=True, vertical_alignment="center", width="content"):
            for page, slug in zip(pages, slugs):
                with st.container(key=f"nav-{slug}", width="content"):
                    st.page_link(page)
        with st.container(key="tiq-evidence", width="content"):
            with st.popover("Evidence labels", icon=":material/verified:"):
                st.markdown("**Every figure carries one of three labels**")
                for lab in (OBSERVED, MODEL, HYPOTHETICAL):
                    st.markdown(f"{badge(lab)} {content.EVIDENCE_HELP[lab]}", unsafe_allow_html=True)
                st.markdown("**Evidence grades**")
                for g, txt in content.GRADE_HELP.items():
                    st.markdown(f"{grade_chip(g)} {txt}", unsafe_allow_html=True)
                st.markdown(f"{badge(OBSERVED, fixed=True).split('</span>', 1)[1]} {content._LIMITATIONS['fixed']}",
                            unsafe_allow_html=True)


_KEYS = {"dates": "f_dates", "modes": "f_modes", "exclude_div": "f_exclude_div"}


def filter_bar() -> None:
    """The shared filters, in the reference's grey sub-bar. Values persist across pages (session_state)."""
    with st.container(key="tiq-subbar", horizontal=True, vertical_alignment="center"):
        st.markdown(f'<div class="tiq-subtext">{_CAL} Period:</div>', unsafe_allow_html=True)
        st.date_input("Date range", value=(STUDY_START.date(), STUDY_END.date()), min_value=STUDY_START.date(),
                      max_value=STUDY_END.date(), key=_KEYS["dates"], label_visibility="collapsed", format="DD/MM/YYYY")
        st.pills("Transport mode", list(MODES), selection_mode="multi", default=list(MODES), key=_KEYS["modes"],
                 format_func=str.title, label_visibility="collapsed")
        st.toggle("Exclude diversions", value=False, key=_KEYS["exclude_div"],
                  help="Diversions are included in headline figures by default. Excluding them changes the reporting scope "
                       "(what is counted), not the amount of disruption.")
        st.space("stretch")
        st.markdown(f'<div class="tiq-subtext">{_CLOCK} Data snapshot: <b>{_snapshot_date()}</b> &nbsp;·&nbsp; '
                    f'Jan 2025 - Oct 2026</div>', unsafe_allow_html=True)


def _snapshot_date() -> str:
    """When the raw files were downloaded (data/raw/download_manifest.json)."""
    import json
    from src import config
    try:
        d = json.loads((config.RAW_DIR / "download_manifest.json").read_text(encoding="utf-8"))["downloaded_at"]
        return pd.Timestamp(d).strftime("%d %b %Y").lstrip("0")
    except Exception:
        return "unknown"


def current_filters() -> Filters:
    """The sub-bar's values, or the defaults if a page runs on its own (e.g. in tests)."""
    s = st.session_state
    dates = s.get(_KEYS["dates"], (STUDY_START.date(), STUDY_END.date()))
    if not isinstance(dates, (tuple, list)) or len(dates) != 2:      # mid-selection of a range
        dates = (dates[0] if isinstance(dates, (tuple, list)) and dates else STUDY_START.date(), STUDY_END.date())
    modes = tuple(m for m in MODES if m in (s.get(_KEYS["modes"]) or MODES)) or MODES
    return Filters(start=dates[0], end=dates[1], modes=modes, include_diversions=not s.get(_KEYS["exclude_div"], False))


def filter_note(f: Filters) -> None:
    if not f.is_default:
        parts = []
        if (f.start, f.end) != (STUDY_START.date(), STUDY_END.date()):
            parts.append(f"{f.start:%d %b %Y} - {f.end:%d %b %Y} ({f.n_days} days)")
        if f.modes != MODES:
            parts.append(", ".join(m.title() for m in f.modes))
        if not f.include_diversions:
            parts.append("diversions excluded (reporting scope)")
        banner("Filtered view: " + "; ".join(parts), "info")


# ------------------------------------------------------------------ layout
def page_header(title: str, subtitle: str) -> None:
    st.markdown(f'<div class="tiq-pagehead"><div class="pt1">{html.escape(title)}</div><p>{subtitle}</p></div>', unsafe_allow_html=True)


@contextmanager
def panel(key: str):
    with st.container(key=f"panel-{key}"):
        yield


def panel_header(title: str, key: str, chips: str = "", sub: str | None = None, menu=None) -> None:
    """Panel title row: title + chips on the left, a kebab menu (popover with details) on the right."""
    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute", key=f"ph-{key}"):
        st.markdown(f'<div class="tiq-ph"><div class="pt">{html.escape(title)}</div>{chips}'
                    + (f'<div class="sub">{sub}</div>' if sub else "") + "</div>", unsafe_allow_html=True)
        if menu is not None:
            with st.container(key=f"menu-{key}", width="content"):
                with st.popover("⋮"):
                    menu()


def section(title: str, label: str, grade: str | None = None, fixed: bool = False, caption: str | None = None,
            key: str | None = None, menu=None) -> None:
    panel_header(title, key or title.lower().replace(" ", "-")[:30], badge(label, grade, fixed), caption, menu)


# ------------------------------------------------------------------ KPI blocks and mini charts
def kpi_card(title: str, value: str, label: str, rng: str | None = None, sub: str | None = None,
             grade: str | None = None, fixed: bool = False, spark: str | None = None, delta: str | None = None) -> None:
    cls = "tiq-card hyp" if label == HYPOTHETICAL else "tiq-card"
    chips = badge(label, grade, fixed).replace(f">{FIXED_TEXT}<", ">Fixed analysis<")   # short form inside narrow cards
    st.markdown(
        f'<div class="{cls}"><div class="t">{html.escape(title)}</div><div class="v">{html.escape(value)}</div>'
        + (f'<span class="d">{html.escape(delta)}</span>' if delta else "")
        + (f'<div class="r">{html.escape(rng)}</div>' if rng else "")
        + (f'<div class="spark">{spark}</div>' if spark else "")
        + f'<div>{chips}</div>'
        + (f'<div class="s">{html.escape(sub)}</div>' if sub else "") + "</div>",
        unsafe_allow_html=True)


def spark_bars(values, color: str = theme.GREEN, height: int = 30, mark_last: bool = True, title: str = "") -> str:
    """Thin vertical bars (reference 'Fleet utilization'); the last bar is marked with a small triangle."""
    v = np.asarray(pd.Series(values).fillna(0), float)
    if len(v) == 0:
        return ""
    lo, hi = v.min() * 0.85, v.max() if v.max() > 0 else 1
    n, w = len(v), 4
    gap = 2
    width = n * (w + gap)
    bars = []
    for i, x in enumerate(v):
        h = 6 + (height - 8) * ((x - lo) / (hi - lo) if hi > lo else 1)
        bars.append(f'<rect x="{i * (w + gap)}" y="{height - h:.1f}" width="{w}" height="{h:.1f}" rx="1" fill="{color}"/>')
    tri = (f'<path d="M{width - w - gap + 0.5} 0 h{w + 1} l-{(w + 1) / 2} 4 z" fill="{theme.INK}"/>' if mark_last else "")
    return (f'<svg width="100%" height="{height}" viewBox="0 -1 {width} {height + 1}" preserveAspectRatio="none">'
            f'<title>{html.escape(title)}</title>{"".join(bars)}{tri}</svg>')


def spark_line(values, color: str = theme.GREEN, height: int = 30, title: str = "") -> str:
    """Small line with a soft fill and an end dot (reference 'Total deliveries')."""
    v = np.asarray(pd.Series(values).dropna(), float)
    if len(v) < 2:
        return ""
    lo, hi = v.min(), v.max()
    xs = np.linspace(0, 100, len(v))
    ys = height - 3 - (height - 8) * ((v - lo) / (hi - lo) if hi > lo else np.full_like(v, .5))
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    return (f'<svg width="100%" height="{height}" viewBox="0 0 100 {height}" preserveAspectRatio="none"><title>{html.escape(title)}</title>'
            f'<defs><linearGradient id="g{abs(hash(pts)) % 10**6}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{color}" '
            f'stop-opacity=".22"/><stop offset="1" stop-color="{color}" stop-opacity="0"/></linearGradient></defs>'
            f'<polygon points="0,{height} {pts} 100,{height}" fill="url(#g{abs(hash(pts)) % 10**6})"/>'
            f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.4" vector-effect="non-scaling-stroke"/>'
            f'<line x1="100" y1="0" x2="100" y2="{height}" stroke="{theme.MUTED}" stroke-dasharray="2 2" stroke-width="1" '
            f'vector-effect="non-scaling-stroke"/></svg>')


def seg_bar(parts: list[tuple[str, float, str]], height: int = 6, title: str = "") -> str:
    """Segmented horizontal bar (reference 'On-time delivery rate' / 'Costs by category')."""
    tot = sum(max(p[1], 0) for p in parts) or 1
    cells = "".join(f'<div title="{html.escape(n)}: {v / tot:.1%}" style="flex:{max(v, 0) / tot:.5f};height:{height}px;'
                    f'background:{c};border-radius:1px"></div>' for n, v, c in parts if v > 0)
    return f'<div title="{html.escape(title)}" style="display:flex;gap:2px;margin:9px 0 6px 0">{cells}</div>'


def seg_header(items: list[tuple[str, str, float, str]]) -> None:
    """Reference 'Invoices' header: labelled columns whose widths and bars show each part's share.
    items = (label, value text, share 0-1, colour)."""
    cells = []
    for lab, val, share, color in items:
        w = max(share, 0.2)
        cells.append(f'<div class="cell" style="flex:{w:.4f}"><div><div class="lab">{html.escape(lab)}</div>'
                     f'<div class="val">{html.escape(val)}</div></div><div><div class="pct">{share:.1%}</div>'
                     f'<div class="bar" style="background:{color}"></div></div></div>')
    st.markdown(f'<div class="tiq-seg">{"".join(cells)}</div>', unsafe_allow_html=True)


def cat_list(rows: list[tuple[str, str, str, str]], bar: list[tuple[str, float, str]] | None = None) -> None:
    """Reference 'Costs by category': segmented bar, then dot / name / dotted leader / value / share rows."""
    top = ""
    if bar:
        tot = sum(v for _, v, _ in bar) or 1
        top = '<div class="tiq-catbar">' + "".join(
            f'<div style="flex:{v / tot:.5f};background:{c}" title="{html.escape(n)}"></div>' for n, v, c in bar if v > 0) + "</div>"
    body = "".join(f'<div class="tiq-cat"><span class="dot" style="background:{c}"></span>{html.escape(n)}'
                   f'<span class="lead"></span><span class="v">{html.escape(v)}</span><span class="p">{html.escape(p)}</span></div>'
                   for n, v, p, c in rows)
    st.markdown(top + body, unsafe_allow_html=True)


def legend(items: list[tuple[str, str]], checked: bool = True) -> str:
    tick = ('<svg width="9" height="9" viewBox="0 0 10 10"><path d="M2 5.2l2 2 4-4.4" stroke="white" stroke-width="1.8" '
            'fill="none" stroke-linecap="round"/></svg>')
    return '<div class="tiq-legend">' + "".join(
        f'<span><span class="sq" style="background:{c}">{tick if checked else ""}</span>{html.escape(n)}</span>' for n, c in items) + "</div>"


# ------------------------------------------------------------------ tables
def table(df: pd.DataFrame, cols: list[tuple], height: int | None = None, chip_mode: str | None = None,
          chip_col: str | None = None, wrap: bool = False) -> None:
    """Row-ruled HTML table in the reference style.
    cols = [(column, header, format, align)]; format is a str.format spec ('{:.1f}') or None; align 'l' or 'r'."""
    head = "".join(f'<th class="{"num" if a == "r" else ""}">{html.escape(h)}</th>' for _, h, _, a in cols)
    rows = []
    for _, r in df.iterrows():
        tds = []
        for i, (c, _, f, a) in enumerate(cols):
            v = r[c]
            if f and pd.notna(v) and not isinstance(v, str):
                txt = f.format(v)
            else:
                txt = "" if (not isinstance(v, str) and pd.isna(v)) else str(v)
            txt = txt if str(txt).startswith("<") else html.escape(txt)
            if i == 0 and chip_col is not None:
                mode = r[chip_mode] if chip_mode in r.index else chip_mode
                txt = f'<span class="tiq-namecell">{route_chip(mode, r[chip_col])}{txt}</span>'
            cls = ("num " if a == "r" else "") + ("strong" if i == 0 else "")
            tds.append(f'<td class="{cls}">{txt}</td>')
        rows.append("<tr>" + "".join(tds) + "</tr>")
    style = f' style="max-height:{height}px"' if height else ""
    st.markdown(f'<div class="tiq-tablewrap"{style}><table class="tiq-table{' wrap' if wrap else ''}"><thead><tr>{head}</tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table></div>', unsafe_allow_html=True)


def table_footer(left: str, right: str = "") -> None:
    st.markdown(f'<div class="tiq-foot"><span>{left}</span><span>{right}</span></div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ notes
def banner(text: str, kind: str = "info") -> None:
    st.markdown(f'<div class="tiq-banner {kind}">{text}</div>', unsafe_allow_html=True)


def note(text: str) -> None:
    st.markdown(f'<div class="tiq-note">{text}</div>', unsafe_allow_html=True)


def how_sure(plain: str, technical: str) -> None:
    banner("<b>How certain is this?</b> " + plain, "info")
    with st.expander("Technical detail"):
        st.markdown(technical)


def limitations(keys: list[str], values: dict) -> None:
    with st.expander("Limitations"):
        for k in keys:
            st.markdown(f"- {content.limitation(k, values)}")


def menu_text(*lines: str):
    """A kebab-menu body that shows explanatory text."""
    def _m():
        for ln in lines:
            st.markdown(ln, unsafe_allow_html=True)
    return _m


def guard_data():
    """Stop the page with setup instructions if the processed data hasn't been built."""
    from dashboard.components import data
    try:
        return data.incidents()
    except DataMissingError as e:
        st.error("The processed data isn't available yet.")
        st.code("python -m src.data.download\npython -m src.data.clean", language="powershell")
        st.caption(str(e))
        st.stop()


def fmt(x: float, d: int = 1) -> str:
    return "n/a" if x is None or pd.isna(x) else f"{x:,.{d}f}"


def paginate(df: pd.DataFrame, key: str, sizes: tuple[int, ...] = (10, 15, 25)):
    """Reference table footer: 'Show by [10]' on the left, 'page / pages' with arrows on the right."""
    size = st.session_state.get(f"{key}_size", sizes[0])
    pages = max(1, int(np.ceil(len(df) / size)))
    page = min(st.session_state.get(f"{key}_page", 1), pages)
    out = df.iloc[(page - 1) * size: page * size]
    return out, pages, page


def paginate_footer(key: str, pages: int, page: int, total: int, sizes: tuple[int, ...] = (10, 15, 25)) -> None:
    def _move(d):
        st.session_state[f"{key}_page"] = min(max(1, st.session_state.get(f"{key}_page", 1) + d), pages)
    with st.container(horizontal=True, vertical_alignment="center", key=f"pg-{key}"):
        st.markdown('<div class="tiq-subtext">Show by</div>', unsafe_allow_html=True)
        st.selectbox("Show by", sizes, key=f"{key}_size", label_visibility="collapsed", width=78,
                     on_change=lambda: st.session_state.update({f"{key}_page": 1}))
        st.markdown(f'<div class="tiq-subtext">{total} rows</div>', unsafe_allow_html=True)
        st.space("stretch")
        st.button("‹", key=f"{key}_prev", on_click=_move, args=(-1,), disabled=page <= 1, type="tertiary")
        st.markdown(f'<div class="tiq-subtext"><b>{page}</b> / {pages}</div>', unsafe_allow_html=True)
        st.button("›", key=f"{key}_next", on_click=_move, args=(1,), disabled=page >= pages, type="tertiary")
