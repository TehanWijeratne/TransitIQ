"""Visual system, based on the reference dashboard design I chose.

Reference traits: grey-green canvas; one white rounded frame with a soft shadow; a top navigation bar
(logo left, underlined tabs centre, outlined button right); a light-grey sub-bar for period and filters;
panels separated by hairline borders (no gaps); small uppercase KPI labels over compact values and mini
charts; data colours vivid green, pink and near-black; lime and grey for segmented share bars; pill tabs;
plain row-ruled tables; Inter-style typography.
"""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

from src.scenarios.common import HYPOTHETICAL, MODEL, OBSERVED

# ------------------------------------------------------------------ palette (sampled from the reference)
CANVAS = "#E9EBE8"        # page background around the frame
FRAME = "#FFFFFF"
SUBBAR = "#F7F7F6"        # date / filter strip under the top bar
LINE = "#EEEEEE"          # hairline dividers
LINE_SOFT = "#F3F3F3"     # table row rules, chart grid
INK = "#111111"           # titles, values, 'net profit' black
TEXT = "#3A3A3A"
MUTED = "#8A8A8A"         # labels, axis text
GREEN = "#21C45D"         # primary data colour
GREEN_FILL = "rgba(33,196,93,0.05)"
LIME = "#C8E13F"
YELLOW = "#F2D94B"
ORANGE = "#F3A62A"
PINK = "#E5486A"
GREY_BAR = "#ECECEC"

# kept names used across the app
NAVY = INK
SLATE = MUTED
MIST = SUBBAR
PAPER = CANVAS
TEAL = GREEN
AMBER = ORANGE
RED = PINK
GRID = LINE_SOFT

MODE_COLORS = {"bus": GREEN, "streetcar": PINK, "subway": INK}
EVIDENCE_COLORS = {OBSERVED: INK, MODEL: GREEN, HYPOTHETICAL: ORANGE}
FONT = "Inter, 'Inter Display', -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

/* ---------- canvas, frame, chrome ---------- */
html, body, [data-testid="stApp"], [data-testid="stApp"] *:not([data-testid="stIconMaterial"]):not([class*="material"]) {{ font-family: {FONT}; }}
[data-testid="stApp"] {{ background: {CANVAS}; color: {INK}; }}
header[data-testid="stHeader"], [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stDecoration"], [data-testid="stToolbar"] {{ display: none !important; }}
[data-testid="stMainBlockContainer"] {{
  max-width: 1360px; padding: 0 !important; margin: 34px auto 48px auto; background: {FRAME};
  border-radius: 14px; box-shadow: 0 1px 2px rgba(17,17,17,.04), 0 10px 32px rgba(17,17,17,.06);
  overflow: hidden; flex-shrink: 0; height: auto !important;
}}
[data-testid="stElementContainer"]:has(style) {{ display: none; }}
[class*="st-key-ph-"] {{ flex-wrap: nowrap !important; align-items: flex-start !important; }}
[class*="st-key-ph-"] > [data-testid="stElementContainer"]:first-child {{ flex: 1 1 auto; min-width: 0; }}
[class*="st-key-ph-"] > [class*="st-key-menu-"] {{ flex: none; margin-top: -2px; }}
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] {{ gap: 0 !important; }}
[data-testid="stColumn"] > [data-testid="stVerticalBlock"] {{ gap: 0 !important; }}
.stMarkdown p {{ margin-bottom: 0; }}
[data-testid="stMarkdownContainer"] > p, [data-testid="stMarkdownContainer"] li {{ font-size: 13px; line-height: 1.55; color: {TEXT}; }}
[data-testid="stMarkdownContainer"] li {{ margin-bottom: 2px; }}
[data-testid="stElementContainer"]:has(> .stHtml:empty) {{ display:none; }}

/* ---------- top bar ---------- */
.st-key-tiq-topbar {{ padding: 10px 14px 10px 14px; border-bottom: 1px solid {LINE}; min-height: 56px; }}
.tiq-logo {{ display:flex; align-items:center; gap:9px; font-weight:600; font-size:15px; color:{INK}; white-space:nowrap; }}
.tiq-logo .mark {{ width:26px; height:26px; border-radius:7px; background:{INK}; display:flex; align-items:center; justify-content:center; }}
.st-key-tiq-nav {{ gap: 26px !important; justify-content: center; }}
.st-key-tiq-nav [data-testid="stPageLink"] a {{
  padding: 17px 0 15px 0; margin: -10px 0 -11px 0; border-radius: 0; background: transparent !important;
  border-bottom: 2px solid transparent;
}}
.st-key-tiq-nav [data-testid="stPageLink"] a p,
.st-key-tiq-nav [data-testid="stPageLink"] a span {{ font-size: 13px !important; color: #6E6E6E !important; font-weight: 500; }}
.st-key-tiq-nav [data-testid="stPageLink"] a:hover p {{ color: {INK} !important; }}

/* ---------- sub-bar ---------- */
.st-key-tiq-subbar {{ background: {SUBBAR}; border-bottom: 1px solid {LINE}; padding: 4px 14px; min-height: 40px; gap: 18px !important; }}
.tiq-subtext {{ font-size: 12px; color: #6E6E6E; white-space: nowrap; display:flex; align-items:center; gap:6px; }}
.tiq-subtext b {{ color: {TEXT}; font-weight: 500; }}
.st-key-tiq-subbar [data-testid="stDateInput"] {{ width: 232px; }}
.st-key-tiq-subbar [data-testid="stDateInput"] [data-baseweb="input"] {{ background: transparent !important; border: none !important; min-height: 28px; }}
.st-key-tiq-subbar [data-testid="stDateInput"] [data-baseweb="input"] svg {{ display: none; }}
.st-key-tiq-subbar [data-testid="stDateInput"] div {{ border-color: transparent !important; background: transparent !important; box-shadow: none !important; }}
[data-testid="stVerticalBlock"]:has(.st-key-tiq-topbar) {{ gap: 0 !important; }}
.st-key-tiq-subbar [data-testid="stButtonGroup"] button[data-selected="true"] {{ background: {FRAME} !important; box-shadow: 0 0 0 1px #E3E3E3, 0 1px 2px rgba(0,0,0,.05) !important; }}
.st-key-tiq-subbar [data-testid="stButtonGroup"] button {{ min-height: 26px; height: 26px; }}
.st-key-tiq-subbar [data-testid="stDateInput"] input {{ font-size: 12px; color: {TEXT}; padding: 2px 4px; height: 26px; background: transparent; }}
.st-key-tiq-subbar [data-baseweb="input"] > div {{ background: transparent; }}
.st-key-tiq-subbar [data-testid="stToggle"] label p {{ font-size: 12px; color: #6E6E6E; }}

/* ---------- panels: hairline grid, no gaps ---------- */
[class*="st-key-panel-"] {{ padding: 20px 22px 20px 22px; border-bottom: 1px solid {LINE}; border-right: 1px solid {LINE};
  background: {FRAME}; gap: 14px !important; }}
[class*="st-key-panel-"] [class*="st-key-panel-"] {{ padding: 0; border: none; }}
.st-key-tiq-content {{ gap: 0 !important; }}
.tiq-ph {{ display:flex; align-items:center; gap:10px; flex-wrap: wrap; margin-bottom: 4px; }}
.tiq-ph .tiq-note {{ font-size: 12px; }}
.tiq-ph .pt {{ font-size: 16.5px !important; font-weight: 600 !important; color: {INK}; margin: 0 !important; padding: 0 !important; letter-spacing: -0.01em; line-height: 1.3; }}
.tiq-ph .sub {{ width:100%; font-size: 12px; color: {MUTED}; margin: 2px 0 6px 0; line-height: 1.45; }}
.tiq-pagehead {{ padding: 20px 22px 16px 22px; border-bottom: 1px solid {LINE}; }}
.tiq-pagehead .pt1 {{ font-size: 22px !important; font-weight: 600 !important; margin: 0 !important; padding: 0 !important; color:{INK}; letter-spacing:-0.015em; }}
.tiq-pagehead p {{ font-size: 13px; color: {MUTED}; margin: 4px 0 0 0; }}

/* kebab popover buttons */
[class*="st-key-menu-"] button {{ border: none !important; background: transparent !important; min-height: 26px; height: 26px;
  padding: 0 6px !important; box-shadow: none !important; }}
[class*="st-key-menu-"] button p {{ font-size: 16px; color: {INK}; font-weight: 700; line-height: 1; }}
[class*="st-key-menu-"] button [data-testid="stIconMaterial"] {{ display:none; }}

/* ---------- KPI blocks ---------- */
.tiq-card {{ padding: 2px 18px 0 18px; border-left: 1px solid {LINE}; height: 100%; }}
[data-testid="stColumn"]:first-child .tiq-card {{ border-left: none; padding-left: 0; }}
.tiq-card .t {{ color: #5F5F5F; font-size: 10.5px; font-weight: 500; text-transform: uppercase; letter-spacing: .055em; }}
.tiq-card .v {{ color: {INK}; font-size: 17px; font-weight: 600; margin: 3px 0 6px 0; letter-spacing: -0.01em; display:inline-block; }}
.tiq-card .d {{ color: {GREEN}; font-size: 11.5px; font-weight: 600; margin-left: 6px; }}
.tiq-card .r {{ color: {MUTED}; font-size: 11.5px; margin-top: -2px; }}
.tiq-card .s {{ color: {MUTED}; font-size: 11.5px; margin-top: 6px; line-height: 1.45; }}
.tiq-card .spark {{ margin: 2px 0 6px 0; }}
.tiq-card.hyp {{ border: 1.5px dashed {ORANGE}; border-radius: 10px; padding: 12px 14px; }}

/* ---------- evidence chips ---------- */
.tiq-badge {{ display:inline-flex; align-items:center; gap:5px; padding: 1px 8px 1px 7px; border-radius: 6px; font-size: 10.5px;
  font-weight: 500; margin: 0 4px 2px 0; vertical-align: middle; white-space: nowrap; line-height: 17px; }}
.tiq-badge::before {{ content:""; width:8px; height:8px; border-radius:2px; display:inline-block; }}
.tiq-obs {{ background:#F2F2F2; color:{INK}; }} .tiq-obs::before {{ background:{INK}; }}
.tiq-mod {{ background:#EAF8EF; color:#0F7A36; }} .tiq-mod::before {{ background:{GREEN}; }}
.tiq-hyp {{ background:#FFF7E8; color:#9A5B00; outline: 1px dashed {ORANGE}; }} .tiq-hyp::before {{ background:{ORANGE}; }}
.tiq-grade {{ background:transparent; color:#6E6E6E; border:1px solid #E6E6E6; }} .tiq-grade::before {{ display:none; }}
.tiq-fixed {{ background:transparent; color:#8A8A8A; border:1px solid #EDEDED; }} .tiq-fixed::before {{ display:none; }}

/* ---------- segmented share header (reference 'Invoices' header) ---------- */
.tiq-seg {{ display:flex; width:100%; gap: 3px; margin-top: 4px; }}
.tiq-seg .cell {{ border-left: 1px solid {LINE}; padding: 0 0 0 10px; display:flex; flex-direction:column; justify-content:space-between; min-height: 82px; }}
.tiq-seg .cell:first-child {{ border-left: none; padding-left: 0; }}
.tiq-seg .lab {{ font-size: 10.5px; color:#5F5F5F; text-transform: uppercase; letter-spacing:.055em; font-weight:500; white-space:nowrap; }}
.tiq-seg .val {{ font-size: 17px; font-weight: 600; color:{INK}; margin-top: 3px; }}
.tiq-seg .pct {{ font-size: 12px; color: {MUTED}; margin: 14px 0 6px 0; }}
.tiq-seg .bar {{ height: 6px; border-radius: 1px; }}

/* ---------- category list (reference 'Costs by category') ---------- */
.tiq-catbar {{ display:flex; gap:3px; margin: 4px 0 12px 0; }}
.tiq-catbar div {{ height: 6px; border-radius: 1px; }}
.tiq-cat {{ display:flex; align-items:center; font-size: 12.5px; color:{TEXT}; padding: 3.5px 0; }}
.tiq-cat .dot {{ width:7px; height:7px; border-radius:50%; margin-right:9px; flex: none; }}
.tiq-cat .lead {{ flex:1; border-bottom: 1px dotted #D6D6D6; margin: 0 8px; transform: translateY(-3px); }}
.tiq-cat .v {{ color:{INK}; font-weight:500; min-width: 64px; text-align:right; white-space:nowrap; }}
.tiq-cat .p {{ color:{MUTED}; min-width: 76px; text-align:right; font-weight: 500; white-space:nowrap; }}

/* ---------- tables (reference invoice table) ---------- */
.tiq-tablewrap {{ overflow:auto; }}
.tiq-table {{ width:100%; border-collapse: collapse; font-size: 12.5px; color:{INK}; }}
.tiq-table th {{ font-weight: 600; font-size: 12px; text-align:left; padding: 9px 8px; border-bottom: 1px solid {LINE};
  white-space: nowrap; position: sticky; top: 0; background: {FRAME}; z-index: 1; }}
.tiq-table td {{ white-space: nowrap; padding: 8px 8px; border-bottom: 1px solid {LINE_SOFT}; vertical-align: middle; color: {TEXT}; }}
.tiq-table.wrap td {{ white-space: normal; line-height: 1.45; }}
.tiq-table, .tiq-table tr, .tiq-table th, .tiq-table td {{ border-left: none !important; border-right: none !important; border-top: none !important; }}
.tiq-table {{ border: none !important; margin: 0 !important; }}
.tiq-table td:last-child {{ white-space: normal; }}
.tiq-table td.num, .tiq-table th.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.tiq-table td.strong {{ color:{INK}; font-weight: 500; }}
.tiq-table td.muted {{ color:{MUTED}; }}
.tiq-chip {{ display:inline-flex; align-items:center; justify-content:center; min-width: 22px; height: 22px; border-radius: 6px;
  font-size: 10px; font-weight: 700; margin-right: 9px; padding: 0 4px; vertical-align: middle; }}
.tiq-namecell {{ display:flex; align-items:center; white-space:nowrap; }}
.tiq-foot {{ display:flex; justify-content: space-between; align-items:center; font-size: 12px; color:{MUTED}; padding-top: 8px; }}

/* ---------- banners, notes ---------- */
.tiq-banner {{ border-radius: 10px; padding: 10px 14px; font-size: 12.5px; line-height: 1.5; }}
.tiq-banner.info {{ background: {SUBBAR}; color: {TEXT}; border: 1px solid {LINE}; }}
.tiq-banner.warn {{ background: #FFF8EC; color: #7A4A00; border: 1px solid #F6DFB4; }}
.tiq-banner.model {{ background: #EEF9F2; color: #0F5A2C; border: 1px solid #CDEFD9; }}
.tiq-big {{ font-size: 26px; font-weight: 600; color:{INK}; letter-spacing:-0.02em; }}
.tiq-note {{ font-size: 12px; color: {MUTED}; line-height: 1.5; }}
.tiq-legend {{ display:flex; gap:16px; flex-wrap:wrap; font-size:12.5px; color:{TEXT}; align-items:center; }}
.tiq-legend span.sq {{ width:14px; height:14px; border-radius:4px; display:inline-flex; align-items:center; justify-content:center; margin-right:6px; vertical-align:-2px; }}
.tiq-finding {{ display:flex; gap: 12px; align-items:flex-start; }}
.tiq-finding .ico {{ width:26px; height:26px; border-radius:7px; flex:none; display:flex; align-items:center; justify-content:center; font-size:11px; font-weight:700; }}
.tiq-finding .pt4 {{ font-size: 13px !important; font-weight: 600 !important; margin: 0 0 2px 0 !important; padding:0 !important; color:{INK}; }}
.tiq-finding p {{ font-size: 12px; color: {TEXT}; margin: 0; line-height: 1.45; }}
.st-key-findings [data-testid="stHorizontalBlock"] {{ border-bottom: 1px solid {LINE_SOFT}; padding: 10px 0; align-items: center; }}

/* ---------- widgets ---------- */
[data-testid="stWidgetLabel"] p {{ font-size: 12px !important; color: #6E6E6E !important; font-weight: 500; }}
[data-baseweb="select"] > div, [data-testid="stDateInput"] [data-baseweb="input"], [data-testid="stTextInput"] [data-baseweb="input"] {{
  min-height: 32px; border-radius: 8px !important; border: 1px solid #E6E6E6 !important; background: {FRAME} !important; font-size: 12.5px; }}
[data-baseweb="select"] span, [data-baseweb="select"] div {{ font-size: 12.5px; }}
[data-baseweb="tag"] {{ background: #F1F1F1 !important; border-radius: 6px !important; }}
[data-baseweb="tag"] span {{ color: {INK} !important; }}
[data-testid="stSlider"] [role="slider"] {{ background: {INK}; box-shadow: none; }}
[data-testid="stSlider"] [data-testid="stSliderThumbValue"] {{ color: {INK}; font-size: 12px; }}

/* pill tabs (reference 'All / Unpaid / Recent request / Paid') */
[data-testid="stTabs"] [role="tablist"] {{ gap: 2px; border-bottom: none !important; box-shadow: none !important; }}
[data-testid="stTabs"] .react-aria-SelectionIndicator {{ display: none !important; }}
[data-testid="stTab"] {{ height: 30px; padding: 0 11px !important; border-radius: 8px; background: transparent; margin: 0; }}
[data-testid="stTab"] p {{ font-size: 12.5px !important; color: #6E6E6E !important; font-weight: 500; }}
[data-testid="stTab"][data-selected="true"] {{ background: #EFEFEF; }}
[data-testid="stTab"][data-selected="true"] p {{ color: {INK} !important; }}
[data-testid="stTab"]:hover {{ background: #F5F5F5; }}
[data-testid="stTabs"] [role="tabpanel"] {{ padding-top: 0; }}
[class*="st-key-tiq-tabs"] [role="tablist"] {{ padding: 12px 18px; border-bottom: 1px solid {LINE} !important; background: {FRAME}; }}
.st-key-tiq-tabs-md [role="tabpanel"] {{ padding: 16px 22px 20px 22px; border-right: 1px solid {LINE}; }}
[class*="st-key-tiq-tabs"] [data-testid="stTabs"] {{ gap: 0; }}

/* segmented controls / pills: same pill language */
[data-testid="stButtonGroup"] button {{ min-height: 28px; height: 28px; padding: 0 11px; border-radius: 8px !important; border: none !important;
  background: transparent; box-shadow: none !important; }}
[data-testid="stButtonGroup"] button p {{ font-size: 12.5px; color: #6E6E6E; font-weight: 500; }}
[data-testid="stButtonGroup"] button[data-selected="true"] {{ background: #EFEFEF !important; }}
[data-testid="stButtonGroup"] button[data-selected="true"] p {{ color: {INK} !important; }}
[data-testid="stButtonGroup"] button:hover {{ background: #F5F5F5; }}
[data-testid="stButtonGroup"] > div {{ gap: 2px; }}

/* outlined button (reference 'Generate Report') */
.st-key-tiq-evidence button {{ border: 1px solid #E3E3E3 !important; border-radius: 8px !important; background: {FRAME} !important;
  box-shadow: 0 1px 2px rgba(0,0,0,.05) !important; min-height: 34px; padding: 0 12px; }}
.st-key-tiq-evidence button p {{ font-size: 12.5px; font-weight: 500; color: {INK}; }}

/* expanders and bordered boxes */
[data-testid="stExpander"] details {{ border: 1px solid {LINE} !important; border-radius: 10px !important; }}
[data-testid="stExpander"] summary p {{ font-size: 12.5px; font-weight: 500; }}
[data-testid="stExpanderDetails"] p, [data-testid="stExpanderDetails"] li {{ font-size: 12.5px; }}
[data-testid="stPopoverBody"] p, [data-testid="stPopoverBody"] li {{ font-size: 12.5px; }}

</style>
"""

_template = go.layout.Template(
    layout=go.Layout(
        font=dict(family=FONT, size=11.5, color=MUTED),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        colorway=[GREEN, PINK, INK, LIME, ORANGE, MUTED],
        xaxis=dict(automargin=True, gridcolor=LINE_SOFT, griddash="dot", zeroline=False, linecolor=LINE_SOFT, showline=False, ticks="",
                   tickfont=dict(size=11, color=MUTED), title=dict(font=dict(size=11, color=MUTED))),
        yaxis=dict(automargin=True, gridcolor=LINE_SOFT, griddash="dot", zeroline=False, showline=False, ticks="",
                   tickfont=dict(size=11, color=MUTED), title=dict(font=dict(size=11, color=MUTED))),
        legend=dict(orientation="h", yanchor="top", y=-0.14, x=0, title_text="", font=dict(size=12, color=TEXT),
                    itemsizing="constant"),
        margin=dict(l=10, r=6, t=10, b=8), hoverlabel=dict(bgcolor="white", bordercolor=LINE, font=dict(size=12, color=INK, family=FONT)),
        hovermode="closest", title=dict(font=dict(size=13, color=INK), x=0, xanchor="left"),
        bargap=0.35,
    )
)
pio.templates["transitiq"] = _template
pio.templates.default = "transitiq"
