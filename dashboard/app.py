"""Upstream Production & Asset Reliability Intelligence Platform - dashboard.

Run from the project root:
    streamlit run dashboard/app.py

All data is SYNTHETIC (portfolio project). Page structure mirrors a Power BI
report: one page per business question set, global slicers in the sidebar.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import data_layer as DL  # noqa: E402
from src import config as C  # noqa: E402

st.set_page_config(page_title="Upstream Intelligence", page_icon="🛢️", layout="wide",
                   initial_sidebar_state="expanded")

# ------------------------------------------------------------------ design system
NAVY, TEAL, INK, INK2, GRID, CANVAS = C.NAVY, C.TEAL, C.INK, C.INK_2, C.GRID, C.CANVAS
CAT = C.CATEGORICAL
LOSS_COLORS = {"Unplanned Equipment Failure": CAT[0], "Third-Party Export Restriction": CAT[1],
               "Planned Maintenance": CAT[2], "Well / Reservoir Intervention": CAT[3], "Weather / Flooding": CAT[4]}
FIELD_COLORS = {"Aurora": CAT[0], "Boreal": CAT[1], "Cobalt": CAT[2], "Dunmore": CAT[3]}

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stText {{ font-family: 'Inter', sans-serif; }}
.stApp {{ background: {CANVAS}; }}
.block-container {{ padding-top: 1.4rem; padding-bottom: 2rem; max-width: 1500px; }}
section[data-testid="stSidebar"] {{ background: linear-gradient(180deg, {NAVY} 0%, #102a4f 100%); }}
section[data-testid="stSidebar"] * {{ color: #E8EEF7 !important; }}
section[data-testid="stSidebar"] [data-baseweb="select"] * {{ color: {INK} !important; }}
section[data-testid="stSidebar"] [data-baseweb="input"] * {{ color: {INK} !important; }}
section[data-testid="stSidebar"] .stRadio label p {{ font-size: 0.93rem; }}
.brand {{ font-weight:700; font-size:1.05rem; letter-spacing:.2px; margin-bottom:2px; }}
.brand-sub {{ font-size:.74rem; opacity:.7; margin-bottom:14px; }}
.page-title {{ font-size:1.55rem; font-weight:700; color:{INK}; margin:0; }}
.page-q {{ color:{INK2}; font-size:.92rem; margin:2px 0 14px 0; }}
.card {{ background:#fff; border-radius:16px; padding:16px 18px; box-shadow:0 1px 2px rgba(16,24,40,.04),
        0 4px 14px rgba(16,24,40,.06); border:1px solid #EDF0F5; height:100%; }}
.card-hero {{ background: linear-gradient(135deg, {NAVY} 0%, #1d3f73 100%); color:#fff; border:none; }}
.kpi-label {{ font-size:.78rem; color:{INK2}; font-weight:500; text-transform:uppercase; letter-spacing:.4px; }}
.card-hero .kpi-label {{ color:#B9C7DD; }}
.kpi-value {{ font-size:1.7rem; font-weight:700; color:{INK}; line-height:1.25; margin-top:4px; }}
.card-hero .kpi-value {{ color:#fff; }}
.kpi-sub {{ font-size:.78rem; color:{INK2}; margin-top:2px; }}
.card-hero .kpi-sub {{ color:#B9C7DD; }}
.chip {{ display:inline-block; font-size:.74rem; font-weight:600; padding:2px 8px; border-radius:999px; margin-top:6px; }}
.chip-good {{ background:#E7F7EA; color:#0a7a1a; }}
.chip-bad {{ background:#FDECEC; color:#b42318; }}
.chip-neutral {{ background:#EEF2F7; color:{INK2}; }}
.card-hero .chip-good {{ background:rgba(10,172,35,.18); color:#7CF09A; }}
.card-hero .chip-bad {{ background:rgba(220,60,61,.22); color:#FFB4B4; }}
.section {{ font-weight:650; color:{INK}; font-size:1.0rem; margin:6px 0 2px 0; }}
.section-q {{ color:{INK2}; font-size:.82rem; margin-bottom:6px; }}
.note {{ background:#fff; border-left:4px solid {TEAL}; border-radius:10px; padding:12px 14px; font-size:.86rem;
        color:{INK}; box-shadow:0 1px 2px rgba(16,24,40,.04); }}
.disclaimer {{ font-size:.72rem; color:{INK2}; margin-top:18px; }}
div[data-testid="stPlotlyChart"] {{ background:#fff; border-radius:16px; padding:6px 6px 0 6px;
        border:1px solid #EDF0F5; box-shadow:0 1px 2px rgba(16,24,40,.04), 0 4px 14px rgba(16,24,40,.06); }}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


def style(fig, height=340, legend=True, title=None):
    fig.update_layout(
        height=height, margin=dict(l=12, r=12, t=48 if title else 18, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", size=12, color=INK),
        title=dict(text=title, x=0.01, font=dict(size=14, color=INK)) if title else None,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=11)),
        showlegend=legend, hoverlabel=dict(bgcolor="white", font_size=12, font_family="Inter"),
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, tickfont=dict(color=INK2))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont=dict(color=INK2))
    return fig


def _st_version():
    try:
        return tuple(int(x) for x in st.__version__.split(".")[:2])
    except Exception:  # noqa: BLE001
        return (1, 40)


NEW_WIDTH_API = _st_version() >= (1, 50)   # width="stretch" replaces use_container_width


def show(fig, key=None):
    """Plotly chart that works across Streamlit versions."""
    cfg = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]}
    if NEW_WIDTH_API:
        st.plotly_chart(fig, width="stretch", config=cfg, key=key)
    else:
        st.plotly_chart(fig, use_container_width=True, config=cfg, key=key)


def table(df, key=None, height=None):
    kw = dict(hide_index=True, key=key)
    if height:
        kw["height"] = int(height)
    if NEW_WIDTH_API:
        st.dataframe(df, width="stretch", **kw)
    else:
        st.dataframe(df, use_container_width=True, **kw)


def download(df, name, label="Download table (CSV)"):
    st.download_button(label, DL.to_csv_bytes(df), file_name=f"{name}.csv", mime="text/csv", key=f"dl_{name}")


def fmt_num(v, unit="", dec=0):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "n/a"
    if abs(v) >= 1e6:
        return f"{v / 1e6:,.2f}M{unit}"
    if abs(v) >= 1e4:
        return f"{v / 1e3:,.1f}k{unit}"
    return f"{v:,.{dec}f}{unit}"


def kpi(col, label, value, sub="", delta=None, good_when_up=True, hero=False, delta_unit="%"):
    chip = ""
    if delta is not None and not (isinstance(delta, float) and np.isnan(delta)):
        up = delta >= 0
        good = up == good_when_up
        arrow = "▲" if up else "▼"
        word = "better" if good else "worse"
        chip = (f'<span class="chip {"chip-good" if good else "chip-bad"}">{arrow} {abs(delta):,.1f}{delta_unit} '
                f'{word} vs prior period</span>')
    col.markdown(f'<div class="card {"card-hero" if hero else ""}"><div class="kpi-label">{label}</div>'
                 f'<div class="kpi-value">{value}</div><div class="kpi-sub">{sub}</div>{chip}</div>',
                 unsafe_allow_html=True)


def header(title, question):
    st.markdown(f'<p class="page-title">{title}</p><p class="page-q">{question}</p>', unsafe_allow_html=True)


def section(title, question=""):
    st.markdown(f'<div class="section">{title}</div><div class="section-q">{question}</div>', unsafe_allow_html=True)


def note(html):
    st.markdown(f'<div class="note">{html}</div>', unsafe_allow_html=True)


def pct_change(a, b):
    return np.nan if (b is None or b == 0 or np.isnan(b)) else 100 * (a - b) / abs(b)


# ------------------------------------------------------------------ data + filters
@st.cache_data(show_spinner="Loading analytical model…")
def get_data():
    return DL.load_everything()


D = get_data()
dmin, dmax = D["prod"].date.min().date(), D["prod"].date.max().date()
PAGES = ["Executive Overview", "Production Performance", "Production Loss Intelligence", "Asset Reliability",
         "Predictive Maintenance", "Maintenance Cost Analysis", "Production Forecasting", "Scenario Modelling"]

with st.sidebar:
    st.markdown('<div class="brand">Upstream Intelligence</div>'
                '<div class="brand-sub">Production & asset reliability · simulated data</div>', unsafe_allow_html=True)
    page = st.radio("Navigate", PAGES, index=0, label_visibility="collapsed")
    st.markdown("---")
    st.markdown("**Filters**")
    dr = st.date_input("Date range", value=(dmin, dmax), min_value=dmin, max_value=dmax)
    start, end = (dr if isinstance(dr, (tuple, list)) and len(dr) == 2 else (dmin, dmax))
    field_opts = D["fields"].field_id.tolist()
    fields = st.multiselect("Field", field_opts, default=[], format_func=lambda x: f"{x} · {D['field_names'][x]}",
                            placeholder="All fields")
    a_opts, _ = DL.cascade_options(D, fields, [])
    assets = st.multiselect("Asset", a_opts, default=[], placeholder="All assets",
                            format_func=lambda x: D["assets"].set_index("asset_id").loc[x, "asset_name"])
    _, w_opts = DL.cascade_options(D, fields, assets)
    wells = st.multiselect("Well", w_opts, default=[], placeholder="All wells",
                           format_func=lambda x: D["wells"].set_index("well_id").loc[x, "well_name"])
    st.markdown("---")
    st.caption(C.DISCLAIMER)

F = DL.Filters(pd.Timestamp(start), pd.Timestamp(end), fields, assets, wells)
FD = DL.apply(D, F)
K = DL.headline_kpis(FD, F.start, F.end)
PF = DL.previous_period(F, D)
KP = DL.headline_kpis(DL.apply(D, PF), PF.start, PF.end) if PF else None


def delta(key, kind="pct"):
    if KP is None:
        return None
    if kind == "pts":
        return K[key] - KP[key]
    return pct_change(K[key], KP[key])


# ------------------------------------------------------------------ pages
def page_overview():
    header("Executive Overview", "Are we delivering the plan, and what is holding production back?")
    c = st.columns([1.25, 1, 1, 1, 1])
    kpi(c[0], "Production attainment", f"{K['attainment_pct']:.1f}%",
        f"{fmt_num(K['actual_bbl'])} of {fmt_num(K['target_bbl'])} bbl target", delta("attainment_pct", "pts"),
        hero=True, delta_unit=" pts")
    kpi(c[1], "Average oil rate", f"{fmt_num(K['avg_bopd'])} bopd", f"target {fmt_num(K['target_bopd'])} bopd",
        delta("avg_bopd"))
    kpi(c[2], "Logged production loss", f"{fmt_num(K['logged_loss_bbl'])} bbl",
        f"efficiency {K['efficiency_pct']:.1f}% of potential", delta("logged_loss_bbl"), good_when_up=False)
    kpi(c[3], "Critical equipment availability", f"{K['critical_availability_pct']:.1f}%",
        f"{K['n_failures']} unplanned failures", delta("critical_availability_pct", "pts"), delta_unit=" pts")
    kpi(c[4], "Maintenance cost / boe", f"${K['cost_per_boe']:.2f}", f"total ${fmt_num(K['cost_usd'])}",
        delta("cost_per_boe"), good_when_up=False)
    st.write("")
    l, r = st.columns([1.7, 1])
    with l:
        m = DL.monthly_perf(FD)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=m.month, y=m.target_bopd, name="Target", mode="lines",
                                 line=dict(color=C.NEUTRAL, width=2, dash="dash")))
        fig.add_trace(go.Scatter(x=m.month, y=m.actual_bopd, name="Actual", mode="lines+markers", fill="tonexty",
                                 fillcolor="rgba(220,60,61,0.07)", line=dict(color=TEAL, width=3),
                                 marker=dict(size=7), customdata=m.attainment_pct,
                                 hovertemplate="%{x}<br>Actual %{y:,.0f} bopd<br>Attainment %{customdata:.1f}%<extra></extra>"))
        show(style(fig, 360, title="Monthly oil rate vs business-plan target (bopd)"), "ov_trend")
    with r:
        lc = DL.loss_by(FD, D, "loss_category")
        fig = go.Figure(go.Pie(labels=lc.loss_category, values=lc.lost_oil_bbl, hole=0.64, sort=False,
                               marker=dict(colors=[LOSS_COLORS.get(x, C.NEUTRAL) for x in lc.loss_category],
                                           line=dict(color="white", width=2)),
                               textinfo="percent", hovertemplate="%{label}<br>%{value:,.0f} bbl<extra></extra>"))
        fig.add_annotation(text=f"<b>{fmt_num(K['logged_loss_bbl'])}</b><br><span style='font-size:11px'>bbl lost</span>",
                           showarrow=False, font=dict(size=18, color=INK))
        fig = style(fig, 360, title="Where the logged losses come from")
        fig.update_layout(legend=dict(orientation="v", y=0.5, x=1.02, yanchor="middle"))
        show(fig, "ov_donut")
    l, r = st.columns([1, 1])
    with l:
        wt = DL.well_table(FD, D)
        ft = wt.groupby("field").agg(oil=("oil_bbl", "sum"), target=("target_oil_bbl", "sum")).reset_index()
        ft["att"] = 100 * ft.oil / ft.target
        ft = ft.sort_values("att")
        fig = go.Figure(go.Bar(x=ft.att, y=ft.field, orientation="h", marker_color=[FIELD_COLORS[f] for f in ft.field],
                               text=[f"{v:.1f}%" for v in ft.att], textposition="outside",
                               hovertemplate="%{y}: %{x:.1f}% of target<extra></extra>"))
        fig.add_vline(x=100, line_dash="dot", line_color=INK2)
        fig = style(fig, 300, legend=False, title="Attainment by field (%)")
        fig.update_xaxes(range=[min(80, ft.att.min() - 3) if len(ft) else 80, 103])
        show(fig, "ov_field")
    with r:
        mt = D["metrics"]
        top = D["loss_pareto_by_driver"].head(3)
        note(f"""<b>What the data says (full 24 months)</b><br>
        • Attainment fell from <b>{mt['production']['attainment_y1_pct']:.1f}%</b> in year 1 to
          <b>{mt['production']['attainment_y2_pct']:.1f}%</b> in year 2.<br>
        • Top three loss drivers: {', '.join(f"{a} ({b:.0f}%)" for a, b in zip(top.driver, top.share_pct))}.<br>
        • {mt['losses']['waterfall'][-2]['share_of_gap_pct']:.0f}% of the gap to
          target is <b>not explained</b> by any loss record (unlogged trips / allocation).<br>
        • PM compliance dropped from {mt['pm']['pm_compliance_pct']['Y1']:.0f}% to {mt['pm']['pm_compliance_pct']['Y2']:.0f}%;
          open backlog grew from {mt['maintenance']['backlog_start']['open_wos']:.0f} to
          {mt['maintenance']['backlog_end']['open_wos']:.0f} work orders.<br>
        <span style="color:{INK2};font-size:.78rem">Associations in simulated data — not proof of causation.</span>""")


def page_production():
    header("Production Performance", "Which fields and wells are delivering, and how is the reservoir behaving?")
    c = st.columns(4)
    kpi(c[0], "Oil produced", f"{fmt_num(K['actual_bbl'])} bbl", f"{fmt_num(K['avg_bopd'])} bopd average", delta("actual_bbl"))
    kpi(c[1], "Attainment", f"{K['attainment_pct']:.1f}%", f"gap {fmt_num(K['gap_bbl'])} bbl", delta("attainment_pct", "pts"),
        delta_unit=" pts")
    kpi(c[2], "Production efficiency", f"{K['efficiency_pct']:.1f}%", "actual ÷ (actual + logged loss)",
        delta("efficiency_pct", "pts"), delta_unit=" pts")
    kpi(c[3], "Water cut", f"{K['water_cut_pct']:.1f}%", "water ÷ total liquid", delta("water_cut_pct", "pts"),
        good_when_up=False, delta_unit=" pts")
    st.write("")
    t1, t2, t3 = st.tabs(["Trend", "Well drill-down", "Water cut"])
    with t1:
        gran = st.radio("Granularity", ["Daily", "Monthly"], horizontal=True, index=1, key="gran")
        p = FD["prod"].copy()
        p["field"] = p.field_id.map(D["field_names"])
        if gran == "Daily":
            g = p.groupby(["date", "field"])["oil_bbl"].sum().reset_index()
            fig = px.area(g, x="date", y="oil_bbl", color="field", color_discrete_map=FIELD_COLORS)
            ytitle = "Oil, bbl/day"
        else:
            g = p.groupby(["month", "field"]).agg(oil=("oil_bbl", "sum"), days=("date", "nunique")).reset_index()
            g["bopd"] = g.oil / g.days
            fig = px.bar(g, x="month", y="bopd", color="field", color_discrete_map=FIELD_COLORS)
            ytitle = "Oil, bopd (monthly average)"
        fig = style(fig, 380, title="Production by field (stacked)")
        fig.update_yaxes(title_text=ytitle)
        fig.update_xaxes(title_text="")
        show(fig, "pp_trend")
    with t2:
        wt = DL.well_table(FD, D)
        section("Well scorecard", "Which wells are furthest below plan? Click column headers to sort.")
        l, r = st.columns([1.2, 1])
        with l:
            fig = px.scatter(wt, x="water_cut_pct", y="bopd_on_stream", size="oil_bbl", color="field",
                             hover_name="well_name", color_discrete_map=FIELD_COLORS, size_max=38,
                             hover_data={"attainment_pct": ":.1f", "uptime_pct": ":.1f", "oil_bbl": ":,.0f"})
            fig = style(fig, 380, title="Well productivity vs water cut (bubble = volume)")
            fig.update_xaxes(title_text="Water cut, %")
            fig.update_yaxes(title_text="Oil rate while on stream, bopd")
            show(fig, "pp_scatter")
        with r:
            m = FD["prod"].groupby(["well_id", "month"])["oil_bbl"].sum().reset_index().merge(
                FD["targets"][["well_id", "month", "target_oil_bbl"]], on=["well_id", "month"])
            m["att"] = 100 * m.oil_bbl / m.target_oil_bbl
            hm = m.pivot(index="well_id", columns="month", values="att")
            fig = go.Figure(go.Heatmap(z=hm.values, x=hm.columns, y=hm.index, zmin=70, zmax=110, zmid=100,
                                       colorscale=[[0, "#ec4647"], [0.75, "#efefef"], [1, "#257de0"]],
                                       colorbar=dict(title="%", thickness=10),
                                       hovertemplate="%{y} · %{x}<br>%{z:.1f}% of target<extra></extra>"))
            show(style(fig, 380, legend=False, title="Attainment heatmap: well × month"), "pp_heat")
        show_cols = ["well_name", "field", "asset_id", "lift_type", "oil_bbl", "target_oil_bbl", "attainment_pct",
                     "uptime_pct", "bopd_on_stream", "water_cut_pct", "lost_oil_bbl"]
        table(wt[show_cols].round(1), "pp_table", 300)
        download(wt[show_cols].round(2), "well_scorecard")
        sel = st.selectbox("Drill into a well", wt.well_id.tolist(),
                           format_func=lambda x: D["wells"].set_index("well_id").loc[x, "well_name"])
        wp = FD["prod"][FD["prod"].well_id == sel]
        wl = FD["loss"][FD["loss"].well_id == sel].groupby(["date", "loss_category"])["lost_oil_bbl"].sum().reset_index()
        fig = go.Figure()
        for cat, g in wl.groupby("loss_category"):
            fig.add_trace(go.Bar(x=g.date, y=g.lost_oil_bbl, name=cat, marker_color=LOSS_COLORS.get(cat, C.NEUTRAL)))
        fig.add_trace(go.Scatter(x=wp.date, y=wp.oil_bbl, name="Oil produced", line=dict(color=TEAL, width=1.8)))
        fig.update_layout(barmode="stack")
        show(style(fig, 330, title="Daily oil and logged losses for the selected well (bbl/day)"), "pp_well")
    with t3:
        m = DL.monthly_perf(FD)
        ft = D["fluid_measurements"]
        ft = ft[ft.well_id.isin(FD["wells"]) & ft.test_date.between(F.start, F.end)].merge(
            D["wells"][["well_id", "field_id"]], on="well_id")
        ft["field"] = ft.field_id.map(D["field_names"])
        l, r = st.columns(2)
        with l:
            fig = go.Figure(go.Scatter(x=m.month, y=m.water_cut_pct, mode="lines+markers", line=dict(color=CAT[0], width=3)))
            fig = style(fig, 320, legend=False, title="Water cut, allocated (% of liquid)")
            show(fig, "wc_trend")
        with r:
            fig = px.scatter(ft, x="test_date", y="water_cut_pct", color="field", color_discrete_map=FIELD_COLORS,
                             opacity=0.75, trendline=None)
            show(style(fig, 320, title="Well-test water cut (%)"), "wc_tests")
        note("Water cut is rising in every field (reservoir maturity). It is a slow driver of oil decline; "
             "it is <b>not</b> a downtime loss and does not appear in the loss records.")


def page_losses():
    header("Production Loss Intelligence", "Which fields, wells, equipment and event types cost us the most oil?")
    c = st.columns(4)
    kpi(c[0], "Gap to target", f"{fmt_num(K['gap_bbl'])} bbl", f"attainment {K['attainment_pct']:.1f}%", hero=True)
    kpi(c[1], "Logged losses", f"{fmt_num(K['logged_loss_bbl'])} bbl",
        f"{100 * K['logged_loss_bbl'] / K['gap_bbl']:.0f}% of the gap" if K['gap_bbl'] > 0 else "", delta("logged_loss_bbl"),
        good_when_up=False)
    kpi(c[2], "Unexplained gap", f"{fmt_num(K['unexplained_bbl'])} bbl", "gap − logged losses")
    kpi(c[3], "Unplanned downtime", f"{fmt_num(K['unplanned_hrs'])} h", f"{K['n_failures']} failures",
        delta("unplanned_hrs"), good_when_up=False)
    st.write("")
    l, r = st.columns([1.1, 1])
    with l:
        g = DL.loss_by(FD, D, "driver").head(12).iloc[::-1]
        cat_of = FD["loss"].assign(driver=np.where(FD["loss"].loss_category == "Unplanned Equipment Failure",
                                                   FD["loss"].loss_subcategory + " failure",
                                                   np.where(FD["loss"].loss_category == "Planned Maintenance",
                                                            "Planned: " + FD["loss"].loss_subcategory,
                                                            FD["loss"].loss_subcategory))).groupby("driver")["loss_category"].first()
        fig = go.Figure(go.Bar(x=g.lost_oil_bbl, y=g.driver, orientation="h",
                               marker_color=[LOSS_COLORS.get(cat_of.get(x), C.NEUTRAL) for x in g.driver],
                               text=[f"{v / 1e3:,.0f}k · {s:.0f}%" for v, s in zip(g.lost_oil_bbl, g.share_pct)],
                               textposition="outside", hovertemplate="%{y}<br>%{x:,.0f} bbl<extra></extra>"))
        fig = style(fig, 440, legend=False, title="Pareto of loss drivers (bbl)")
        fig.update_xaxes(range=[0, g.lost_oil_bbl.max() * 1.3 if len(g) else 1])
        show(fig, "lo_pareto")
    with r:
        h = DL.loss_hierarchy(FD, D)
        if len(h):
            fig = px.treemap(h, path=[px.Constant("All fields"), "field", "asset_id", "well_id", "loss_category"],
                             values="lost_oil_bbl", color="loss_category", color_discrete_map=LOSS_COLORS)
            fig.update_traces(root_color="#F4F6FA", hovertemplate="%{label}<br>%{value:,.0f} bbl<extra></extra>")
            show(style(fig, 440, legend=False, title="Drill-down: field → asset → well → category (click to zoom)"), "lo_tree")
    l, r = st.columns(2)
    with l:
        w = D["gap_decomposition_waterfall"]
        labels = ["Target", "Plan vs potential", "Equipment failure", "Export restriction", "Planned maint.",
                  "Well intervention", "Weather", "Unlogged / allocation", "Actual"]
        order = ["Business-plan target", "Plan vs test potential (decline / plan optimism)", "Unplanned Equipment Failure",
                 "Third-Party Export Restriction", "Planned Maintenance", "Well / Reservoir Intervention",
                 "Weather / Flooding", "Unlogged loss & allocation variance", "Actual production"]
        w = w.set_index("component").loc[order]
        vals = [w.bbl.iloc[0]] + [-v for v in w.bbl.iloc[1:-1]] + [w.bbl.iloc[-1]]
        fig = go.Figure(go.Waterfall(x=labels, y=vals, measure=["absolute"] + ["relative"] * 7 + ["total"],
                                     decreasing=dict(marker=dict(color="#dc3c3d")),
                                     increasing=dict(marker=dict(color="#0aac23")),
                                     totals=dict(marker=dict(color=TEAL)), connector=dict(line=dict(color=GRID)),
                                     text=[fmt_num(abs(v)) for v in vals], textposition="outside"))
        fig = style(fig, 380, legend=False, title="Target → actual bridge, full 24 months (bbl)")
        fig.update_yaxes(range=[w.bbl.iloc[-1] * 0.9, w.bbl.iloc[0] * 1.02])
        show(fig, "lo_wf")
        st.caption("Bridge uses well-test potential to split plan variance from unlogged loss. Shown for the full "
                   "portfolio (not filtered). Y-axis does not start at zero.")
    with r:
        y = D["loss_yoy_by_driver"].copy()
        y = y.reindex(y.change_bbl.abs().sort_values(ascending=False).index).head(10).iloc[::-1]
        fig = go.Figure(go.Bar(x=y.change_bbl, y=y.driver, orientation="h",
                               marker_color=["#dc3c3d" if v > 0 else "#0aac23" for v in y.change_bbl],
                               hovertemplate="%{y}<br>%{x:+,.0f} bbl vs year 1<extra></extra>"))
        show(style(fig, 380, legend=False, title="Year-2 vs year-1 change in loss (bbl, ▲ red = worse)"), "lo_yoy")
    g = DL.loss_by(FD, D, "driver")
    download(g.round(2), "loss_pareto_filtered")


def page_reliability():
    header("Asset Reliability", "Which equipment fails most, takes longest to fix, and keeps coming back?")
    ev, eq = FD["events"], FD["equipment"]
    from src import kpis as KP_
    rel = KP_.reliability_table(ev, eq, F.start, F.end) if len(eq) else pd.DataFrame()
    c = st.columns(4)
    kpi(c[0], "Critical equipment availability", f"{K['critical_availability_pct']:.2f}%", "class A equipment", hero=True)
    kpi(c[1], "Unplanned failures", f"{K['n_failures']}", f"{fmt_num(K['unplanned_hrs'])} h downtime", delta("n_failures"),
        good_when_up=False)
    fleet_mtbf = rel.operating_hrs.sum() / max(1, rel.n_failures.sum()) / 24 if len(rel) else np.nan
    kpi(c[2], "Fleet MTBF", f"{fleet_mtbf:,.0f} days", "operating time ÷ failures")
    kpi(c[3], "Repeat-failure rate", f"{K['repeat_rate_pct']:.0f}%", "failure within 90 days of last repair",
        good_when_up=False)
    st.write("")
    if len(rel):
        rel = rel[rel.n_failures > 0].sort_values("unplanned_downtime_hrs", ascending=True)
        l, r = st.columns(2)
        with l:
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=rel.mtbf_days, y=rel.mttr_hrs, mode="markers+text", text=rel.equipment_class,
                                     textposition="top center", marker=dict(size=np.sqrt(rel.unplanned_downtime_hrs) * 1.6 + 6,
                                                                            color=CAT[0], opacity=0.75,
                                                                            line=dict(color="white", width=2)),
                                     hovertemplate="%{text}<br>MTBF %{x:,.0f} d · MTTR %{y:,.0f} h<extra></extra>"))
            fig = style(fig, 400, legend=False, title="Reliability map: MTBF vs MTTR (bubble = downtime)")
            fig.update_xaxes(title_text="MTBF, days (higher = better)", type="log")
            fig.update_yaxes(title_text="MTTR, hours (lower = better)", type="log")
            show(fig, "re_map")
        with r:
            fig = go.Figure(go.Bar(x=rel.unplanned_downtime_hrs, y=rel.equipment_class, orientation="h",
                                   marker_color=CAT[1], text=[f"{v:,.0f} h" for v in rel.unplanned_downtime_hrs],
                                   textposition="outside"))
            fig = style(fig, 400, legend=False, title="Unplanned downtime by equipment class (hours)")
            fig.update_xaxes(range=[0, rel.unplanned_downtime_hrs.max() * 1.25])
            show(fig, "re_dt")
        cols = ["equipment_class", "n_equipment", "n_failures", "availability_pct", "mtbf_days", "mttr_hrs",
                "failures_per_eq_year", "repeat_failure_rate_pct", "unplanned_downtime_hrs"]
        table(rel.sort_values("unplanned_downtime_hrs", ascending=False)[cols].round(2), "re_table")
        download(rel[cols].round(3), "reliability_by_class_filtered")
    l, r = st.columns(2)
    with l:
        km = D["kaplan_meier_by_class"]
        pick = st.multiselect("Survival curves for", sorted(km.equipment_class.unique()),
                              default=["Gas Compressor", "ESP", "Crude Export Pump"], key="km_pick", max_selections=4)
        fig = go.Figure()
        for i, cl in enumerate(pick):
            k = km[km.equipment_class == cl]
            fig.add_trace(go.Scatter(x=k.t, y=k.survival, name=cl, mode="lines", line=dict(shape="hv", width=2.5, color=CAT[i])))
        fig = style(fig, 360, title="Kaplan-Meier: probability still running after repair (full period)")
        fig.update_yaxes(tickformat=".0%", range=[0, 1.02])
        fig.update_xaxes(title_text="Days since repair")
        show(fig, "re_km")
    with r:
        wb = D["weibull_by_class"][["equipment_class", "n_failures", "beta", "beta_p05", "beta_p95", "eta_days", "pattern"]]
        section("Failure pattern (censored Weibull fit)", "β > 1 = wear-out (time-based PM helps); β ≈ 1 = random "
                "(condition monitoring helps). 90% bootstrap interval.")
        table(wb.round(2), "re_wb", 360)
    section("Bad-actor equipment", "≥ 3 failures and ≥ 2× its class average in 24 months")
    bad = D["bad_actor_equipment"]
    bad = bad[bad.equipment_id.isin(eq.equipment_id)]
    table(bad[["equipment_tag", "equipment_class", "asset_id", "n_failures", "unplanned_downtime_hrs", "mttr_hrs",
               "repeat_failure_rate_pct"]].round(1), "re_bad")


def page_pdm():
    header("Predictive Maintenance", "Which equipment is most likely to fail in the next 14 days?")
    pm = D["pdm_metrics"]
    comp = D["pdm_model_comparison"].set_index("model")
    g = comp.loc["Gradient boosting (sensors + history)"]
    b = comp.loc["Baseline A: sensor alarm rule"]
    c = st.columns(4)
    kpi(c[0], "PR-AUC (test window)", f"{g.pr_auc:.2f}", f"rule baseline {b.pr_auc:.2f} · base rate {pm['base_rate_test']:.1%}",
        hero=True)
    kpi(c[1], "Alert precision", f"{g.precision:.0%}", f"rule baseline {b.precision:.0%}")
    kpi(c[2], "Failures warned ≥1 day ahead", f"{int(g.events_caught)} / {int(g.events_total)}",
        f"event recall {g.event_recall:.0%}")
    kpi(c[3], "Alert load", f"{g.alerts_per_week:.0f} / week", "equipment-days flagged")
    st.write("")
    reg = D["pdm_risk_register"]
    reg = reg[reg.asset_id.isin(FD["assets"])]
    l, r = st.columns([1.35, 1])
    with l:
        section("Current risk register", f"Scored on the last day of data ({D['prod'].date.max().date()}). "
                                         "Use it to rank inspections, not as a certainty.")
        show_cols = ["equipment_tag", "equipment_class", "asset_id", "criticality", "failure_risk_14d", "risk_band",
                     "vibration_mm_s_rel7", "temperature_c_rel7", "days_since_failure", "pm_overdue"]
        table(reg[show_cols].round(3).head(25), "pdm_reg", 420)
        download(reg[show_cols].round(4), "pdm_risk_register")
    with r:
        imp = D["pdm_feature_importance"].head(10).iloc[::-1]
        fig = go.Figure(go.Bar(x=imp.importance, y=imp.feature, orientation="h", marker_color=CAT[0],
                               error_x=dict(type="data", array=imp["std"], color=INK2, thickness=1)))
        show(style(fig, 460, legend=False, title="What drives the risk score (permutation importance, PR-AUC drop)"), "pdm_imp")
    l, r = st.columns(2)
    with l:
        cv = D["pdm_curves"]
        fig = go.Figure()
        for i, m in enumerate(["Sensor alarm rule", "History-only logistic", "Gradient boosting"]):
            d = cv[(cv.model == m) & (cv.curve == "PR")]
            fig.add_trace(go.Scatter(x=d.x, y=d.y, name=m, mode="lines", line=dict(color=CAT[i], width=2.5)))
        fig = style(fig, 340, title="Precision-recall on unseen test window (Jun–Nov 2026)")
        fig.update_xaxes(title_text="Recall", range=[0, 1])
        fig.update_yaxes(title_text="Precision", range=[0, 1.02])
        show(fig, "pdm_pr")
    with r:
        lift = D["pdm_decile_lift"]
        fig = go.Figure(go.Bar(x=lift.decile, y=lift.failure_rate_pct, marker_color=[CAT[0] if d == 10 else "#9dc8f7" for d in lift.decile],
                               text=[f"{v:.1f}%" for v in lift.failure_rate_pct], textposition="outside"))
        fig.add_hline(y=100 * pm["base_rate_test"], line_dash="dot", line_color=INK2, annotation_text="base rate")
        fig = style(fig, 340, legend=False, title="Observed 14-day failure rate by risk decile (10 = highest risk)")
        fig.update_xaxes(title_text="Risk decile", dtick=1)
        show(fig, "pdm_lift")
    table(D["pdm_model_comparison"].round(3), "pdm_cmp")
    note("<b>How it was validated.</b> Time-based split with a 14-day embargo between train (Dec 2024–Feb 2026), "
         "validation (Mar–May 2026, threshold selection only) and test (Jun–Nov 2026). Features use only data up to "
         "the scoring day; days when the unit is already down are excluded. <b>Limitation:</b> about half of the "
         "simulated failures have no sensor precursor, so no sensor model can warn of them; the model and the "
         "simple rule catch the same share of failure events, but the model's alerts are more precise.")


def page_cost():
    header("Maintenance Cost Analysis", "Where is maintenance money going, and is the backlog under control?")
    cost, wo = FD["cost"], FD["wo"]
    corr = cost[cost.wo_type == "Corrective"].amount_usd.sum()
    tot = cost.amount_usd.sum()
    from src import kpis as KP_
    c = st.columns(4)
    kpi(c[0], "Maintenance spend", f"${fmt_num(tot)}", "labour, parts, rig, logistics", delta("cost_usd"),
        good_when_up=False, hero=True)
    kpi(c[1], "Cost per boe", f"${K['cost_per_boe']:.2f}", "maintenance only", delta("cost_per_boe"), good_when_up=False)
    kpi(c[2], "Reactive share", f"{100 * corr / tot:.0f}%" if tot else "n/a", "corrective after failure")
    pmc = KP_.pm_compliance(wo[(wo.scheduled_date >= F.start) & (wo.scheduled_date <= F.end)])
    kpi(c[3], "PM compliance", f"{pmc:.0f}%" if not np.isnan(pmc) else "n/a", "done within 7 days of due date")
    st.write("")
    l, r = st.columns([1.4, 1])
    with l:
        cm = cost.assign(month=cost.cost_date.dt.to_period("M").astype(str)).groupby(["month", "wo_type"])["amount_usd"].sum().reset_index()
        fig = px.bar(cm, x="month", y="amount_usd", color="wo_type",
                     color_discrete_map={"Corrective": CAT[0], "Preventive": CAT[1], "Corrective (Deferrable)": CAT[2]})
        fig = style(fig, 360, title="Monthly maintenance cost by work type (USD)")
        fig.update_xaxes(title_text="")
        fig.update_yaxes(title_text="")
        show(fig, "co_month")
    with r:
        bc = cost.groupby("equipment_class")["amount_usd"].sum().sort_values().reset_index()
        fig = go.Figure(go.Bar(x=bc.amount_usd, y=bc.equipment_class, orientation="h", marker_color=CAT[0],
                               text=[f"${v / 1e6:.2f}M" if v >= 1e6 else f"${v / 1e3:.0f}k" for v in bc.amount_usd],
                               textposition="outside"))
        fig = style(fig, 360, legend=False, title="Spend by equipment class")
        fig.update_xaxes(range=[0, bc.amount_usd.max() * 1.25 if len(bc) else 1])
        show(fig, "co_class")
    l, r = st.columns(2)
    with l:
        weeks = pd.date_range(F.start, F.end, freq="W-SUN")
        bl = KP_.backlog_series(wo, weeks, D["metrics"]["maintenance"]["backlog_crew_capacity_hrs_per_week"]) if len(weeks) else pd.DataFrame()
        if len(bl):
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=bl.date, y=bl.open_wos, name="Open work orders", line=dict(color=CAT[1], width=2.5)))
            fig.add_trace(go.Scatter(x=bl.date, y=bl.open_over_30d, name="Open > 30 days", line=dict(color=CAT[0], width=2.5)))
            show(style(fig, 330, title="Maintenance backlog (weekly)"), "co_bl")
    with r:
        cpb = D["cost_per_boe_monthly"]
        fig = go.Figure(go.Scatter(x=cpb.month, y=cpb.cost_per_boe, mode="lines+markers", line=dict(color=TEAL, width=2.5)))
        fig = style(fig, 330, legend=False, title="Maintenance cost per boe, portfolio (USD/boe)")
        fig.update_yaxes(tickprefix="$")
        show(fig, "co_cpb")
    pmo = D["pm_overdue_association"]
    section("Overdue PM vs failure rate (association)", "Failures per 1,000 equipment-days while a PM is >7 days "
            "overdue vs. otherwise. Small samples: read with the confidence interval on the Methodology page.")
    table(pmo.round(2), "co_pmo")
    download(cost.round({"amount_usd": 2}), "maintenance_cost_lines_filtered", "Download filtered cost lines (CSV)")


def page_forecast():
    header("Production Forecasting", "What should we expect over the next 28 days, and how much should we trust it?")
    fm = D["forecast_backtest_metrics"]
    names = {"Company": "Company total", **{k: f"{k} · {v}" for k, v in D["field_names"].items()}}
    s = st.selectbox("Series", list(names), format_func=lambda x: names[x])
    m = fm[fm.series == s].set_index("model")
    dec, n7 = m.loc["Decline x uptime"], m.loc["Naive (7-day mean)"]
    f = D["forecast_forward_28d"]
    f = f[f.series == s]
    c = st.columns(4)
    kpi(c[0], "Next 28 days (mean)", f"{fmt_num(f.forecast.mean())} bopd",
        f"P10–P90 {fmt_num(f.p10.mean())}–{fmt_num(f.p90.mean())}", hero=True)
    kpi(c[1], "Backtest MAE", f"{dec.MAE:,.0f} bopd", f"naive 7-day mean {n7.MAE:,.0f}")
    kpi(c[2], "Skill vs naive", f"{dec.MAE_skill_vs_naive7_pct:+.1f}%", "MAE reduction")
    kpi(c[3], "Backtest MAPE", f"{dec.MAPE:.1f}%" if not np.isnan(dec.MAPE) else "n/a",
        "n/a where daily volume can hit zero")
    st.write("")
    h = D["forecast_history"]
    h = h[(h.series == s)].tail(150)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=h.date, y=h.actual, name="Actual", line=dict(color=INK2, width=1.3)))
    fig.add_trace(go.Scatter(x=f.date, y=f.p90, name="P90", line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=f.date, y=f.p10, name="P10–P90 band", fill="tonexty", fillcolor="rgba(14,143,155,0.18)",
                             line=dict(width=0)))
    fig.add_trace(go.Scatter(x=f.date, y=f.forecast, name="Forecast (decline × uptime)", line=dict(color=TEAL, width=3)))
    show(style(fig, 380, title="Daily oil: last 150 days and 28-day forecast (bbl/day)"), "fc_main")
    l, r = st.columns(2)
    with l:
        bh = D["forecast_mae_by_horizon"]
        fig = go.Figure()
        for i, mdl in enumerate(["Naive (last value)", "Naive (7-day mean)", "Decline x uptime"]):
            d = bh[bh.model == mdl]
            fig.add_trace(go.Scatter(x=d.horizon, y=d.MAE, name=mdl, line=dict(color=CAT[i], width=2.5)))
        fig = style(fig, 320, title="Company backtest error by horizon (MAE, bopd)")
        fig.update_xaxes(title_text="Days ahead")
        show(fig, "fc_h")
    with r:
        table(fm[fm.series == s][["model", "MAE", "RMSE", "MAPE", "MAE_skill_vs_naive7_pct", "n_forecasts"]].round(2), "fc_tbl")
        note("Rolling-origin backtest: 27 weekly origins (May–Nov 2026), each forecasting 28 days using only data "
             "available at the origin. Decline × uptime = reservoir decline fitted on high-uptime days × median "
             "recent uptime.")
        download(fm.round(3), "forecast_backtest_metrics")


def page_scenario():
    header("Scenario Modelling", "How much oil could we recover by reducing selected downtime categories?")
    loss12 = FD["loss"][FD["loss"].date >= pd.Timestamp(F.end) - pd.Timedelta(days=364)]
    cats = {
        "ESP failures": loss12[(loss12.loss_category == "Unplanned Equipment Failure") & (loss12.loss_subcategory == "ESP")],
        "Gas compressor failures": loss12[(loss12.loss_category == "Unplanned Equipment Failure") & (loss12.loss_subcategory == "Gas Compressor")],
        "Other equipment failures": loss12[(loss12.loss_category == "Unplanned Equipment Failure") & (~loss12.loss_subcategory.isin(["ESP", "Gas Compressor"]))],
        "Third-party export restrictions": loss12[loss12.loss_category == "Third-Party Export Restriction"],
        "Planned maintenance deferment": loss12[loss12.loss_category == "Planned Maintenance"],
        "Well / reservoir interventions": loss12[loss12.loss_category == "Well / Reservoir Intervention"],
    }
    base = {k: float(v.lost_oil_bbl.sum()) for k, v in cats.items()}
    tg12 = FD["targets"][pd.PeriodIndex(FD["targets"].month, freq="M").end_time >= pd.Timestamp(F.end) - pd.Timedelta(days=364)].target_oil_bbl.sum()
    l, r = st.columns([1, 2])
    with l:
        section("Set reductions", "Trailing 12 months ending at the selected end date")
        preset = st.radio("Preset", ["Custom", "5%", "10%", "15%", "20%"], horizontal=True, index=2)
        red = {}
        for k in base:
            dv = 10 if preset == "Custom" else int(preset.rstrip("%"))
            red[k] = st.slider(k, 0, 30, dv, 5, key=f"sl_{k}_{preset}", disabled=preset != "Custom")
        price = st.number_input("Illustrative oil price (USD/bbl)", 20.0, 150.0, C.ASSUMED_OIL_PRICE_USD, 5.0)
    sc = DL.scenario_calc(base, red, tg12, price)
    with r:
        c = st.columns(3)
        kpi(c[0], "Oil recovered", f"{fmt_num(sc.recovered_bbl.sum())} bbl/yr", f"{sc.recovered_bopd.sum():,.0f} bopd", hero=True)
        kpi(c[1], "Attainment uplift", f"+{sc.attainment_uplift_pts.sum():.2f} pts", "vs trailing-12-month target")
        kpi(c[2], "Illustrative gross value", f"${fmt_num(sc.illustrative_value_usd.sum())}",
            f"= bbl × ${price:.0f}; before costs, royalties, WI")
        fig = go.Figure(go.Bar(x=sc.recovered_bopd, y=sc.category, orientation="h", marker_color=CAT[0],
                               text=[f"{v:,.0f} bopd" for v in sc.recovered_bopd], textposition="outside"))
        fig = style(fig, 330, legend=False, title="Recovered oil by lever (bopd)")
        fig.update_xaxes(range=[0, max(1, sc.recovered_bopd.max()) * 1.3])
        show(fig, "sc_bar")
    table(sc.round(1), "sc_tbl")
    download(sc.round(2), "scenario_custom")
    section("Standard scenarios (full portfolio, Dec 2025 – Nov 2026)")
    std = D["scenario_downtime_reduction"]
    pv = std.pivot(index="scenario", columns="reduction_pct", values="recovered_bopd").round(1)
    pv.columns = [f"-{c}% (bopd)" for c in pv.columns]
    table(pv.reset_index(), "sc_std")
    note("<b>Assumptions.</b> Recovered oil = baseline logged loss × reduction %. Linear, no interaction between "
         "categories, no change to reservoir potential, and the cost of achieving each reduction is <b>not</b> "
         "modelled. Value is an illustration at a user-set flat price, not a savings estimate.")


ROUTES = dict(zip(PAGES, [page_overview, page_production, page_losses, page_reliability, page_pdm, page_cost,
                          page_forecast, page_scenario]))
ROUTES[page]()
st.markdown(f'<div class="disclaimer">{C.DISCLAIMER}</div>', unsafe_allow_html=True)
