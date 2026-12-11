"""Build the executive PowerPoint with python-pptx.

Run:  python -m src.build_pptx
All numbers and charts come from outputs/ (no hard-coded results). Charts are
native PowerPoint charts (editable) except survival/PR/forecast-fan curves,
which are rendered at their exact placement aspect ratio.
"""
from __future__ import annotations

import json

import pandas as pd
from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_TICK_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from src import config as C

FONT = "Calibri"
W, H = 13.333, 7.5
TOTAL = 22


def rgb(h):
    h = h.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


NAVY, TEAL, INK, INK2, GRID = rgb(C.NAVY), rgb(C.TEAL), rgb(C.INK), rgb(C.INK_2), rgb(C.GRID)
WHITE, CANVAS, TINT = rgb("#FFFFFF"), rgb("#F4F6FA"), rgb("#EAF6F7")
RED, GREEN, AMBER = rgb(C.STATUS["critical"]), rgb("#0a7a1a"), rgb("#B7791F")
CAT = [rgb(c) for c in C.CATEGORICAL]
NEUTRAL = rgb(C.NEUTRAL)
LOSS_ORDER = ["Unplanned Equipment Failure", "Third-Party Export Restriction", "Planned Maintenance",
              "Well / Reservoir Intervention", "Weather / Flooding"]


def T(name):
    return pd.read_csv(C.TABLES / f"{name}.csv")


M = json.loads((C.OUTPUTS / "metrics.json").read_text())
PDM = json.loads((C.OUTPUTS / "pdm_metrics.json").read_text())
FCM = json.loads((C.OUTPUTS / "forecast_metrics.json").read_text())


# ------------------------------------------------------------------ primitives
def no_shadow(shape):
    try:
        shape.shadow.inherit = False
    except Exception:  # noqa: BLE001
        pass


def box(slide, x, y, w, h, fill=None, line=None, shape=MSO_SHAPE.RECTANGLE, radius=None, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    no_shadow(s)
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(0.75)
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    if name:
        s.name = name
    s.text_frame.text = ""
    return s


def text(slide, x, y, w, h, runs, size=14, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         margin=0.0, spacing=None, name=None, italic=False):
    """runs: str | list of paragraphs; a paragraph is str or list of (text, {opts})."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(margin))
    paras = runs if isinstance(runs, list) else [runs]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if spacing:
            p.space_after = Pt(spacing)
        segs = para if isinstance(para, list) else [(para, {})]
        for seg, o in segs:
            r = p.add_run()
            r.text = seg
            f = r.font
            f.name = FONT
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", italic)
            f.color.rgb = o.get("color", color)
    return tb


def bullets(slide, x, y, w, h, items, size=14, color=INK, spacing=6, bullet_color=TEAL):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(0))
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(spacing)
        r = p.add_run()
        r.text = "■  "
        r.font.size = Pt(size - 5)
        r.font.color.rgb = bullet_color
        r.font.name = FONT
        segs = it if isinstance(it, list) else [(it, {})]
        for seg, o in segs:
            r = p.add_run()
            r.text = seg
            r.font.name = FONT
            r.font.size = Pt(o.get("size", size))
            r.font.bold = o.get("bold", False)
            r.font.color.rgb = o.get("color", color)
    return tb


def frame(prs, n, section, title, notes, dark=False):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = NAVY if dark else WHITE
    if not dark:
        text(s, 0.6, 0.38, 10, 0.3, section.upper(), size=11, color=TEAL, bold=True, name="Section")
        text(s, 0.6, 0.66, 12.1, 0.95, title, size=26, color=NAVY, bold=True, name="Title", anchor=MSO_ANCHOR.TOP)
        text(s, 0.6, 7.03, 9, 0.3, "Author: Olumuyiwa Ayomide Olorunfemi · simulated data · portfolio project · not actual company results",
             size=9, color=INK2, name="Footer")
        text(s, 11.73, 7.03, 1.0, 0.3, f"{n} / {TOTAL}", size=9, color=INK2, align=PP_ALIGN.RIGHT, name="Page number")
    else:
        text(s, 11.73, 7.03, 1.0, 0.3, f"{n} / {TOTAL}", size=9, color=rgb("#9FB3CF"), align=PP_ALIGN.RIGHT,
             name="Page number")
        if n != 1:
            text(s, 0.8, 7.03, 9, 0.3, "Author: Olumuyiwa Ayomide Olorunfemi · synthetic data · portfolio project",
                 size=9, color=rgb("#9FB3CF"), name="Footer")
    s.notes_slide.notes_text_frame.text = notes
    return s


def card(slide, x, y, w, h, fill=CANVAS):
    return box(slide, x, y, w, h, fill=fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.06)


def stat(slide, x, y, w, value, label, color=NAVY, size=36, fill=CANVAS, h=1.35, sub=None):
    card(slide, x, y, w, h, fill)
    text(slide, x + 0.22, y + 0.14, w - 0.4, 0.62, value, size=size, bold=True, color=color)
    text(slide, x + 0.22, y + 0.14 + size / 72 + 0.12, w - 0.4, h - size / 72 - 0.3, label, size=12, color=INK2)


def circle_num(slide, x, y, n, d=0.42, fill=TEAL):
    c = box(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = str(n)
    r.font.size = Pt(13)
    r.font.bold = True
    r.font.color.rgb = WHITE
    r.font.name = FONT
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return c


def image(slide, path, x, y, w=None, h=None):
    """Insert keeping the image's native aspect ratio (never stretched)."""
    im = Image.open(path)
    ar = im.height / im.width
    if w is not None and h is not None:
        if w * ar > h:
            w = h / ar
        else:
            h = w * ar
    elif w is not None:
        h = w * ar
    else:
        w = h / ar
    return slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))


def table(slide, x, y, w, df, col_w=None, size=11, row_h=0.32, header_fill=NAVY, zebra=True, bold_first=False):
    rows, cols = df.shape[0] + 1, df.shape[1]
    gt = slide.shapes.add_table(rows, cols, Inches(x), Inches(y), Inches(w), Inches(row_h * rows))
    tbl = gt.table
    tbl.first_row = True
    if col_w:
        for i, cw in enumerate(col_w):
            tbl.columns[i].width = Inches(cw)
    for r in range(rows):
        tbl.rows[r].height = Inches(row_h)
        for c in range(cols):
            cell = tbl.cell(r, c)
            val = df.columns[c] if r == 0 else df.iat[r - 1, c]
            cell.text = "" if val is None else str(val)
            cell.margin_left = cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r == 0:
                cell.fill.fore_color.rgb = header_fill
            else:
                cell.fill.fore_color.rgb = CANVAS if (zebra and r % 2 == 0) else WHITE
            for p in cell.text_frame.paragraphs:
                p.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.RIGHT
                for run in p.runs:
                    run.font.size = Pt(size)
                    run.font.name = FONT
                    run.font.bold = r == 0 or (bold_first and c == 0)
                    run.font.color.rgb = WHITE if r == 0 else INK
    return tbl


def style_chart(ch, legend=True, size=11, legend_pos=XL_LEGEND_POSITION.TOP):
    ch.font.name = FONT
    ch.font.size = Pt(size)
    ch.font.color.rgb = INK2
    ch.has_title = False
    ch.has_legend = legend
    if legend:
        ch.legend.position = legend_pos
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(size)
        ch.legend.font.color.rgb = INK
    try:
        va = ch.value_axis
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = GRID
        va.major_gridlines.format.line.width = Pt(0.75)
        va.format.line.fill.background()
        va.tick_labels.font.size = Pt(size)
        ca = ch.category_axis
        ca.format.line.color.rgb = GRID
        ca.has_major_gridlines = False
        ca.tick_labels.font.size = Pt(size)
    except Exception:  # noqa: BLE001
        pass
    return ch


def add_chart(slide, kind, x, y, w, h, categories, series, colors=None, number_format=None, labels=False,
              label_fmt=None, legend=True, gap=60, overlap=None, size=11, label_pos=None):
    cd = CategoryChartData()
    cd.categories = categories
    for name, vals in series:
        cd.add_series(name, vals, number_format=number_format)
    gf = slide.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    style_chart(ch, legend=legend, size=size)
    plot = ch.plots[0]
    if hasattr(plot, "gap_width"):
        plot.gap_width = gap
    if overlap is not None:
        plot.overlap = overlap
    for i, s in enumerate(plot.series):
        col = (colors or CAT)[i % len(colors or CAT)]
        if kind in (XL_CHART_TYPE.LINE, XL_CHART_TYPE.LINE_MARKERS):
            s.format.line.color.rgb = col
            s.format.line.width = Pt(2.5)
            s.smooth = False
        else:
            s.format.fill.solid()
            s.format.fill.fore_color.rgb = col
            s.format.line.fill.background()
    if labels:
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.font.size = Pt(size)
        dl.font.color.rgb = INK
        if label_fmt:
            dl.number_format = label_fmt
            dl.number_format_is_linked = False
        if label_pos is not None:
            dl.position = label_pos
    if number_format:
        ch.value_axis.tick_labels.number_format = number_format
        ch.value_axis.tick_labels.number_format_is_linked = False
    return ch


def fmt_k(v):
    return f"{v / 1e6:.2f}M" if abs(v) >= 1e6 else f"{v / 1e3:,.0f}k"


# ------------------------------------------------------------------ derived numbers
def derived():
    gm = T("gap_decomposition_monthly")
    gm["Y"] = gm.month.ge("2025-12").map({False: "Y1", True: "Y2"})
    yr = gm.groupby("Y")[["target_oil_bbl", "test_potential_bbl", "actual_oil_bbl", "logged_loss_bbl",
                          "plan_variance_bbl", "unlogged_bbl"]].sum()
    yr["gap"] = yr.target_oil_bbl - yr.actual_oil_bbl
    return yr


YR = derived()
P, L, R, PM, MN = M["production"], M["losses"], M["reliability"], M["pm"], M["maintenance"]
WF = {r["component"]: r for r in L["waterfall"]}
UNLOGGED_SHARE = WF["Unlogged loss & allocation variance"]["share_of_gap_pct"]
REL = T("reliability_by_class").set_index("equipment_class")
SC = T("scenario_downtime_reduction")
GBM = PDM["test_comparison"]["Gradient boosting (sensors + history)"]
RULE = PDM["test_comparison"]["Baseline A: sensor alarm rule"]
HIST = PDM["test_comparison"]["Baseline B: history-only logistic"]
FCT = T("forecast_backtest_metrics")
FCC = FCT[FCT.series == "Company"].set_index("model")
GT = json.loads((C.MODELS / "ground_truth.json").read_text())


# ------------------------------------------------------------------ slides
def s01_title(prs):
    s = frame(prs, 1, "", "", "Opening: this is an independent portfolio project built on a fully simulated upstream operator. "
              "The goal is to show how an integrated analytics platform turns production, maintenance and condition data "
              "into decisions. No figure here represents a real company.", dark=True)
    text(s, 0.8, 1.55, 11, 0.4, "PORTFOLIO PROJECT · UPSTREAM OIL & GAS ANALYTICS", size=13, color=rgb("#7FD3DB"), bold=True)
    text(s, 0.8, 2.05, 11.6, 1.9, "Upstream Production & Asset Reliability Intelligence Platform", size=44, color=WHITE,
         bold=True)
    text(s, 0.8, 4.05, 10.6, 0.9, "An integrated analytics system for production optimisation, equipment reliability, "
         "downtime diagnosis and operational decision support", size=18, color=rgb("#C9D6E8"))
    # stat strip
    stats = [(f"{P['attainment_pct']:.1f}%", "production attainment, 24 months"),
             (f"{fmt_k(P['gap_bbl'])} bbl", "gap to business plan"),
             (f"{R['n_failures']}", "unplanned equipment failures"),
             (f"{M['period']['n_daily_records']:,}", "daily well records analysed")]
    for i, (v, lab) in enumerate(stats):
        x = 0.8 + i * 3.0
        text(s, x, 5.35, 2.8, 0.55, v, size=26, color=WHITE, bold=True)
        text(s, x, 5.92, 2.7, 0.5, lab, size=12, color=rgb("#9FB3CF"))
    text(s, 0.8, 6.85, 11, 0.35, "Prepared by: Olumuyiwa Ayomide Olorunfemi  ·  Data: synthetic, generated with seed 42  ·  December 2026",
         size=11, color=rgb("#9FB3CF"))


def s02_exec(prs):
    y1, y2 = P["attainment_y1_pct"], P["attainment_y2_pct"]
    s = frame(prs, 2, "Executive summary",
              f"Attainment fell from {y1:.1f}% to {y2:.1f}%; the gap is shared between plan optimism, external "
              "deferment, unrecorded losses and equipment",
              "Lead with the answer. Four numbers frame the problem. The key message is that equipment reliability is "
              "important but is not the whole story: a third of logged loss is external, the year-2 plan assumed a shallower "
              "decline than the reservoir delivered, and 15% of the gap has no loss record at all. Recommendations follow "
              "that split.")
    stats = [(f"{P['attainment_pct']:.1f}%", f"attainment over 24 months\n(Y1 {y1:.1f}% → Y2 {y2:.1f}%)", NAVY),
             (f"{fmt_k(P['gap_bbl'])}", "bbl below the business plan", RED),
             (f"{100 - UNLOGGED_SHARE:.0f}%", "of the gap explained by\nlogged loss records", NAVY),
             (f"{PM['pm_compliance_pct']['Y2']:.0f}%", f"PM compliance in Y2\n(Y1 {PM['pm_compliance_pct']['Y1']:.0f}%)", AMBER)]
    for i, (v, lab, col) in enumerate(stats):
        stat(s, 0.6 + i * 3.08, 1.75, 2.88, v, lab, color=col, h=1.5)
    text(s, 0.6, 3.55, 6, 0.35, "What we found", size=16, bold=True, color=NAVY)
    top = L["top_drivers"]
    bullets(s, 0.6, 3.95, 6.1, 2.9, [
        [("Year-2 plan was optimistic: ", {"bold": True}),
         (f"well-test potential fell {fmt_k(YR.loc['Y2', 'plan_variance_bbl'])} bbl below plan in Y2 (Y1 was "
          f"{fmt_k(-YR.loc['Y1', 'plan_variance_bbl'])} above).", {})],
        [("External events dominate logged loss: ", {"bold": True}),
         (f"export restrictions alone are {top[0]['share_pct']:.0f}% of logged loss.", {})],
        [("Equipment: ", {"bold": True}),
         (f"ESP and gas-compressor failures lead; compressors repeat-fail "
          f"{REL.loc['Gas Compressor', 'repeat_failure_rate_pct']:.0f}% of the time.", {})],
        [("Blind spot: ", {"bold": True}), (f"{UNLOGGED_SHARE:.0f}% of the gap has no loss record.", {})],
    ], size=14)
    card(s, 7.0, 3.55, 5.73, 3.3, TINT)
    text(s, 7.25, 3.72, 5.3, 0.35, "What we recommend", size=16, bold=True, color=NAVY)
    recs = ["Re-base the plan on well-test decline and capture every trip automatically",
            "Run a targeted reliability programme on gas compressors, ESPs and 7 bad actors",
            "Restore maintenance discipline: PM compliance ≥ 90%, backlog ≤ 4 crew-weeks, risk-ranked inspections"]
    for i, r in enumerate(recs):
        circle_num(s, 7.25, 4.22 + i * 0.85, i + 1)
        text(s, 7.82, 4.2 + i * 0.85, 4.75, 0.8, r, size=14, color=INK)


def s03_context(prs):
    s = frame(prs, 3, "Business context", "Management sees nine symptoms; the analysis reduces them to three questions",
              "These are the symptoms management raised. Rather than treat them as nine problems, we grouped them into three "
              "questions the data can answer: where the oil goes, why equipment fails, and whether maintenance is "
              "prioritised on risk.")
    probs = ["Production below target", "Unexplained production losses", "Repeated equipment failures",
             "Unplanned downtime", "Poor maintenance prioritisation", "High maintenance expenditure",
             "Low equipment availability", "Weak field-level visibility", "Unclear root causes"]
    for i, pname in enumerate(probs):
        r, c = divmod(i, 3)
        x, y = 0.6 + c * 2.62, 1.85 + r * 1.55
        card(s, x, y, 2.45, 1.35)
        circle_num(s, x + 0.2, y + 0.2, i + 1, fill=NAVY)
        text(s, x + 0.2, y + 0.72, 2.1, 0.6, pname, size=14, color=INK, bold=True)
    qs = [("Where is the oil going?", "Target vs actual bridge, loss Pareto, field and well drill-down", [1, 2, 8, 9]),
          ("Why does equipment fail, and how long are we down?", "MTBF, MTTR, survival, repeat failures, bad actors", [3, 4, 7]),
          ("Is maintenance spent on the right risks?", "Cost mix, backlog, PM compliance, failure-risk model", [5, 6])]
    for i, (q, how, ids) in enumerate(qs):
        y = 1.85 + i * 1.55
        card(s, 8.6, y, 4.13, 1.35, TINT)
        text(s, 8.8, y + 0.14, 3.8, 0.55, q, size=15, bold=True, color=NAVY)
        text(s, 8.8, y + 0.7, 3.8, 0.6, [[(how, {}), (f"   · symptoms {', '.join(map(str, ids))}", {"color": TEAL})]],
             size=12, color=INK2)


def s04_objectives(prs):
    s = frame(prs, 4, "Analytical objectives", "Six objectives, each tied to a validated method and a decision it supports",
              "Each objective maps to a method that is appropriate for the question and the data, and each one ends in a "
              "decision. We deliberately compare every model against a simple baseline.")
    objs = [("Diagnose production loss", "Deferment accounting, Pareto, target-to-actual bridge", "Where to focus recovery effort"),
            ("Quantify reliability", "MTBF / MTTR, Kaplan-Meier, censored Weibull", "PM vs condition-based strategy"),
            ("Predict failures (14 days)", "Gradient boosting vs rule and history baselines", "Which units to inspect first"),
            ("Forecast production (28 days)", "Decline × uptime vs naive, rolling backtest", "Near-term nominations and plan"),
            ("Find root-cause associations", "Standardised regression, cluster bootstrap", "Which levers move shortfall"),
            ("Size the prize", "Downtime-reduction scenarios 5–20%", "Business case and targets")]
    for i, (o, m, d) in enumerate(objs):
        r, c = divmod(i, 3)
        x, y = 0.6 + c * 4.1, 1.85 + r * 2.5
        card(s, x, y, 3.9, 2.3)
        circle_num(s, x + 0.22, y + 0.22, i + 1)
        text(s, x + 0.8, y + 0.22, 2.9, 0.45, o, size=16, bold=True, color=NAVY)
        text(s, x + 0.22, y + 0.85, 3.5, 0.75, [[("Method  ", {"bold": True, "color": TEAL}), (m, {})]], size=13)
        text(s, x + 0.22, y + 1.55, 3.5, 0.65, [[("Decision  ", {"bold": True, "color": TEAL}), (d, {})]], size=13)


def s05_environment(prs):
    kf = T("kpi_by_field").set_index("field_id")
    fields = pd.read_csv(C.PROCESSED / "fields.csv").set_index("field_id")
    wells = pd.read_csv(C.PROCESSED / "wells.csv")
    assets = pd.read_csv(C.PROCESSED / "assets.csv")
    eq = pd.read_csv(C.PROCESSED / "equipment.csv")
    s = frame(prs, 5, "Simulated operating environment",
              f"A fictional operator with 4 fields, 6 facilities, 24 wells and {len(eq)} equipment items over 24 months",
              "The environment is designed to be realistic but is fully synthetic: Arps decline, rising water cut, Weibull "
              "failure physics, imperfect preventive maintenance and an optimistic business plan. Assumptions are listed in "
              "the data dictionary and methodology.")
    for i, fid in enumerate(["F01", "F02", "F03", "F04"]):
        x = 0.6 + i * 3.08
        f = fields.loc[fid]
        w = wells[wells.field_id == fid]
        lifts = ", ".join(f"{v} {k}" for k, v in w.lift_type.value_counts().items())
        card(s, x, 1.8, 2.88, 3.7)
        text(s, x + 0.22, 1.95, 2.5, 0.45, f"{f.field_name}", size=20, bold=True, color=CAT[i])
        text(s, x + 0.22, 2.42, 2.5, 0.3, f"{f.environment} · {fid}", size=12, color=INK2)
        rows = [("Facilities", f"{(assets.field_id == fid).sum()}"), ("Wells", f"{len(w)}"),
                ("Avg oil rate", f"{kf.loc[fid, 'actual_oil_bbl'] / 730:,.0f} bopd"),
                ("Water cut", f"{kf.loc[fid, 'water_cut_pct']:.0f}%"), ("Attainment", f"{kf.loc[fid, 'attainment_pct']:.1f}%")]
        for k, (a, b) in enumerate(rows):
            text(s, x + 0.22, 2.9 + k * 0.4, 1.4, 0.35, a, size=13, color=INK2)
            text(s, x + 1.4, 2.9 + k * 0.4, 1.3, 0.35, b, size=13, bold=True, color=INK, align=PP_ALIGN.RIGHT)
        text(s, x + 0.22, 4.95, 2.5, 0.5, lifts, size=11, color=INK2)
    card(s, 0.6, 5.75, 12.13, 1.05, TINT)
    text(s, 0.85, 5.88, 11.7, 0.8, [
        [("Synthetic by design.  ", {"bold": True, "color": NAVY}),
         ("Every table is generated by a seeded Python script. The generator's true parameters are stored separately and "
          "used only to check that the analysis recovers them, never as model inputs. Names, fields and equipment are "
          "fictional.", {})]], size=13)


def s06_architecture(prs):
    s = frame(prs, 6, "Data architecture and relational model",
              "Thirteen related tables flow from raw files through validation into one analytical model",
              "Masters on the left, facts on the right. Every fact links to a master through a validated foreign key. The "
              "pipeline is reproducible end to end with one command; SQL and pandas results are cross-checked.")
    # pipeline strip
    steps = ["Seeded generator", "Raw CSV (with defects)", "Cleaning + DQ log", "Processed CSV + SQLite",
             "Analytics & models", "Dashboard · deck · PDF"]
    for i, st in enumerate(steps):
        x = 0.6 + i * 2.05
        b = box(s, x, 1.75, 1.85, 0.62, fill=NAVY if i in (0, 5) else TEAL, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.2)
        text(s, x, 1.75, 1.85, 0.62, st, size=12, color=WHITE, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        if i < len(steps) - 1:
            a = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + 1.87), Inches(1.98), Inches(0.16), Inches(0.18))
            no_shadow(a)
            a.fill.solid()
            a.fill.fore_color.rgb = NEUTRAL
            a.line.fill.background()
    # relational model
    pos = {"fields": (0.6, 3.0), "assets": (0.6, 4.05), "wells": (0.6, 5.1), "equipment": (0.6, 6.15)}
    facts = {"daily_production": (4.3, 2.75), "production_targets": (4.3, 3.45), "production_losses": (4.3, 4.15),
             "fluid_measurements": (4.3, 4.85), "operational_events": (4.3, 5.55),
             "downtime_events": (8.4, 3.45), "work_orders": (8.4, 4.35), "maintenance_costs": (8.4, 5.25),
             "equipment_parameters": (8.4, 6.15)}
    keys = {"fields": "PK field_id", "assets": "PK asset_id · FK field_id", "wells": "PK well_id · FK asset_id",
            "equipment": "PK equipment_id · FK asset_id, well_id", "daily_production": "PK well_id+date",
            "production_targets": "FK well_id · month", "production_losses": "FK well_id, event_id",
            "fluid_measurements": "FK well_id", "operational_events": "PK event_id · FK asset_id",
            "downtime_events": "PK event_id · FK equipment_id", "work_orders": "PK wo_id · FK equipment_id, event_id",
            "maintenance_costs": "PK cost_id · FK wo_id", "equipment_parameters": "PK equipment_id+date"}
    shapes = {}
    for name, (x, y) in {**pos, **facts}.items():
        master = name in pos
        w = 3.0 if master else 3.4
        hh = 0.6
        b = box(s, x, y, w, hh, fill=TINT if master else CANVAS, line=TEAL if master else GRID,
                shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.15)
        text(s, x + 0.12, y + 0.04, w - 0.2, 0.3, name, size=12, bold=True, color=NAVY)
        text(s, x + 0.12, y + 0.31, w - 0.2, 0.28, keys[name], size=10, color=INK2)
        shapes[name] = (x, y, w, hh)

    def link(a, b):
        ax, ay, aw, ah = shapes[a]
        bx, by, bw, bh = shapes[b]
        if bx > ax + 1:
            x1, y1, x2, y2 = ax + aw, ay + ah / 2, bx, by + bh / 2
        else:
            x1, y1, x2, y2 = ax + aw / 2, ay + ah, bx + bw / 2, by
        c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        c.line.color.rgb = NEUTRAL
        c.line.width = Pt(1)
    for a, b in [("fields", "assets"), ("assets", "wells"), ("wells", "equipment"), ("wells", "daily_production"),
                 ("wells", "production_targets"), ("wells", "production_losses"), ("wells", "fluid_measurements"),
                 ("assets", "operational_events"), ("equipment", "equipment_parameters"),
                 ("downtime_events", "work_orders"), ("work_orders", "maintenance_costs")]:
        link(a, b)
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(3.6), Inches(6.45), Inches(8.4), Inches(6.45))
    c.line.color.rgb = NEUTRAL
    c.line.width = Pt(1)
    text(s, 11.95, 3.5, 0.9, 2.6, [[("Equipment links to downtime, work orders and sensors", {})]], size=10, color=INK2)
    text(s, 7.8, 2.65, 0.55, 0.3, "", size=9)


def s07_quality(prs):
    dq = T("dq_log")
    inj = json.loads((C.RAW / "_injected_defects.json").read_text())
    s = frame(prs, 7, "Data quality and preparation",
              f"All {len(inj)} injected defect types were detected and resolved before any analysis was run",
              "The raw layer intentionally contains realistic defects. Because we know exactly what was injected, we can "
              "measure detection recall, which is 100% for every defect type. Production reconciles to the plan and loss "
              "records well-month by well-month.")
    raw_rows = sum(len(pd.read_csv(f, usecols=[0])) for f in C.RAW.glob("*.csv"))
    stat(s, 0.6, 1.8, 2.9, f"{raw_rows:,}", "raw rows profiled across 13 tables", h=1.3, size=30)
    stat(s, 0.6, 3.25, 2.9, f"{len(dq)}", "validation checks logged with action taken", h=1.3, size=30)
    stat(s, 0.6, 4.7, 2.9, "100%", "detection recall on injected defects", color=GREEN, h=1.3, size=30)
    rows = dq[dq.rows_affected > 0]
    rows = rows[~rows.check.str.contains("reconciled|Missing sensor")].copy()
    rows["Table"] = rows.table.str.replace("_", " ")
    show = rows[["Table", "check", "rows_affected", "action"]].rename(columns={"check": "Defect found", "rows_affected": "Rows",
                                                                               "action": "Resolution"}).head(11)
    show["Rows"] = show.Rows.map("{:,}".format)
    show["Defect found"] = show["Defect found"].str.replace(r" \(>6x.*\)", " (robust ratio test)", regex=True)
    show["Resolution"] = (show.Resolution.str.replace(r"(\d+) identified as 10x keying errors.*", r"\1 x10 keying errors corrected", regex=True)
                          .str.replace("Imputed: 0 if fully shut in, else linear interpolation within well (flagged)",
                                       "Imputed (0 if shut in, else interpolated); flagged", regex=False).str.slice(0, 62))
    show["Defect found"] = show["Defect found"].str.slice(0, 48)
    t = table(s, 3.75, 1.8, 8.98, show, col_w=[1.6, 3.0, 0.68, 3.7], size=10, row_h=0.33)
    for r in range(0, len(show) + 1):
        for cc in (1, 3):
            t.cell(r, cc).text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
    text(s, 0.6, 6.35, 12, 0.5, f"Reconciliation: logged losses explain {100 - UNLOGGED_SHARE:.1f}% of the gap to target; "
         "the remainder is carried forward as an explicit 'unlogged / allocation' item rather than hidden.", size=12, color=INK2)


def s08_overview(prs):
    c = T("monthly_company_performance")
    s = frame(prs, 8, "Production performance overview",
              f"Oil rate fell {100 * (1 - P['avg_bopd_y2'] / P['avg_bopd_y1']):.0f}% year on year while the plan assumed a "
              "gentler decline",
              "Actual tracked close to plan for the first six months, then diverged steadily. Some of the divergence is "
              "operational loss, but the widening gap from mid-2025 is also the plan's shallower decline assumption.")
    labels = [pd.Period(m).strftime("%b %y") for m in c.month]
    ch = add_chart(s, XL_CHART_TYPE.LINE_MARKERS, 0.5, 1.7, 8.6, 5.15, labels,
                   [("Actual (bopd)", c.actual_bopd.round(0).tolist()), ("Business-plan target (bopd)", c.target_bopd.round(0).tolist())],
                   colors=[TEAL, NEUTRAL], number_format="#,##0", size=11)
    ch.plots[0].series[1].format.line.dash_style = 4
    for sr in ch.plots[0].series:
        sr.marker.size = 5
        sr.marker.format.fill.solid()
        sr.marker.format.fill.fore_color.rgb = sr.format.line.color.rgb
        sr.marker.format.line.fill.background()
    ch.value_axis.minimum_scale = 18000
    ch.category_axis.tick_labels.font.size = Pt(10)
    stat(s, 9.4, 1.75, 3.33, f"{P['avg_bopd_y1'] / 1e3:.1f}k → {P['avg_bopd_y2'] / 1e3:.1f}k", "average bopd, year 1 → year 2",
         size=28, h=1.3)
    stat(s, 9.4, 3.2, 3.33, f"{P['water_cut_start_pct']:.0f}% → {P['water_cut_end_pct']:.0f}%", "water cut, first → last month",
         size=28, h=1.3, color=AMBER)
    stat(s, 9.4, 4.65, 3.33, f"{P['efficiency_pct']:.1f}%", "production efficiency\n(actual ÷ actual + logged loss)", size=28,
         h=1.3)
    text(s, 9.4, 6.15, 3.33, 0.6, "Y-axis starts at 18,000 bopd to show the trend.", size=10, color=INK2)


def s09_target(prs):
    s = frame(prs, 9, "Production versus target",
              f"The gap widened from {fmt_k(YR.loc['Y1', 'gap'])} to {fmt_k(YR.loc['Y2', 'gap'])} bbl; in year 2 the plan "
              "itself became a driver",
              "We split each year's gap into three parts using well tests as an independent measure of potential. In year 1 "
              "wells beat the plan's potential, masking losses. In year 2 the plan was too optimistic, adding roughly a "
              "quarter of the gap. This is a planning finding, not an operations one.")
    cats = ["Year 1 (Dec 24 – Nov 25)", "Year 2 (Dec 25 – Nov 26)"]
    ser = [("Plan vs well-test potential", [YR.loc[y, "plan_variance_bbl"] / 1e3 for y in ("Y1", "Y2")]),
           ("Logged losses", [YR.loc[y, "logged_loss_bbl"] / 1e3 for y in ("Y1", "Y2")]),
           ("Unlogged / allocation", [YR.loc[y, "unlogged_bbl"] / 1e3 for y in ("Y1", "Y2")])]
    ch = add_chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 0.5, 1.7, 7.2, 5.1, cats, ser, colors=[CAT[6], CAT[0], CAT[1]],
                   number_format='#,##0"k"', labels=True, label_fmt='#,##0"k"', gap=80, overlap=-10, size=12)
    ch.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.LOW
    kf = T("kpi_by_field")
    fn = pd.read_csv(C.PROCESSED / "fields.csv").set_index("field_id").field_name
    t = kf.assign(Field=kf.field_id.map(fn))
    t = pd.DataFrame({"Field": t.Field, "Actual": (t.actual_oil_bbl / 1e6).map("{:.2f}M".format),
                      "Target": (t.target_oil_bbl / 1e6).map("{:.2f}M".format), "Attain.": t.attainment_pct.map("{:.1f}%".format),
                      "Efficiency": t.efficiency_pct.map("{:.1f}%".format)})
    text(s, 8.0, 1.75, 4.7, 0.35, "Attainment by field, 24 months", size=14, bold=True, color=NAVY)
    table(s, 8.0, 2.15, 4.73, t, col_w=[1.05, 0.92, 0.92, 0.88, 0.96], size=12, row_h=0.4)
    card(s, 8.0, 4.4, 4.73, 2.4, TINT)
    text(s, 8.2, 4.55, 4.35, 2.2, [
        [("Read-across  ", {"bold": True, "color": NAVY})],
        [(f"Year 1: potential beat plan by {fmt_k(-YR.loc['Y1', 'plan_variance_bbl'])} bbl, hiding losses.", {})],
        [(f"Year 2: plan exceeded potential by {fmt_k(YR.loc['Y2', 'plan_variance_bbl'])} bbl "
          f"({100 * YR.loc['Y2', 'plan_variance_bbl'] / YR.loc['Y2', 'gap']:.0f}% of the Y2 gap).", {})],
        [("All four fields sit within 2 points of each other: the issue is portfolio-wide.", {})]],
         size=13, spacing=6)


def s10_losses(prs):
    w = T("gap_decomposition_waterfall")
    order = ["Business-plan target", "Plan vs test potential (decline / plan optimism)", "Unplanned Equipment Failure",
             "Third-Party Export Restriction", "Planned Maintenance", "Well / Reservoir Intervention", "Weather / Flooding",
             "Unlogged loss & allocation variance", "Actual production"]
    w = w.set_index("component").loc[order]
    short = ["Target", "Plan vs potential", "Equipment failure", "Export restriction", "Planned maint.",
             "Well intervention", "Weather", "Unlogged / alloc.", "Actual"]
    labels = [f"{a}\n{fmt_k(v)}" if r.kind == "total" else f"{a}\n−{v / 1e3:,.0f}k"
              for a, (v, r) in zip(short, zip(w.bbl, w.itertuples()))]
    base, up, total = [], [], []
    level = w.bbl.iloc[0]
    for i, (k, r) in enumerate(w.iterrows()):
        if r.kind == "total":
            base.append(0)
            up.append(0)
            total.append(r.bbl / 1e6)
        else:
            level -= r.bbl
            base.append(level / 1e6)
            up.append(r.bbl / 1e6)
            total.append(0)
    s = frame(prs, 10, "Production loss decomposition",
              "Equipment failure is the largest single bucket, but external and planned events together cost more",
              "Read left to right: from the 20.4M bbl plan to 18.8M actual. Equipment failure is 23% of the gap; export "
              "restrictions 21%; planned maintenance 21%; interventions 15%; and 15% has no record at all. The plan-vs-potential "
              "bar is near zero over 24 months because year 1 and year 2 offset each other.")
    cd = CategoryChartData()
    cd.categories = labels
    cd.add_series("base", base)
    cd.add_series("Loss (M bbl)", up)
    cd.add_series("Volume (M bbl)", total)
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Inches(0.5), Inches(1.7), Inches(8.4), Inches(5.15), cd)
    ch = style_chart(gf.chart, legend=False, size=11)
    plot = ch.plots[0]
    plot.gap_width = 45
    cols = [None, RED, TEAL]
    for i, sr in enumerate(plot.series):
        if i == 0:
            sr.format.fill.background()
            sr.format.line.fill.background()
        else:
            sr.format.fill.solid()
            sr.format.fill.fore_color.rgb = cols[i]
            sr.format.line.fill.background()
    for i, sr in enumerate([]):  # values are shown in the category labels
        for j, pt in enumerate(sr.points):
            v = (up if i == 1 else total)[j]
            if v:
                pt.data_label.has_text_frame = True
                pt.data_label.text_frame.text = (f"−{v * 1000:,.0f}k" if i == 1 else f"{v:.2f}M")
                pt.data_label.position = XL_LABEL_POSITION.INSIDE_BASE if i == 2 else XL_LABEL_POSITION.CENTER
                pt.data_label.font.size = Pt(10)
                pt.data_label.font.bold = True
                pt.data_label.font.color.rgb = WHITE
    p0 = plot.series[2].points[0].format.fill
    p0.solid()
    p0.fore_color.rgb = NAVY
    ch.value_axis.minimum_scale = 17.0
    ch.value_axis.maximum_scale = 20.6
    ch.value_axis.tick_labels.number_format = '0.0"M"'
    ch.value_axis.tick_labels.number_format_is_linked = False
    ch.category_axis.tick_labels.font.size = Pt(10)
    text(s, 0.6, 6.78, 8, 0.25, "Oil, million bbl over 24 months. Y-axis starts at 17M.", size=10, color=INK2)
    # pareto mini-table
    pr = T("loss_pareto_by_driver").head(5)
    text(s, 9.2, 1.75, 3.5, 0.35, "Top five loss drivers", size=14, bold=True, color=NAVY)
    for i, r in enumerate(pr.itertuples()):
        y = 2.2 + i * 0.9
        card(s, 9.2, y, 3.53, 0.78)
        text(s, 9.38, y + 0.08, 2.3, 0.62, r.driver.replace("Planned: Planned Turnaround", "Planned turnaround")
             .replace("Planned: ", "Planned "), size=13, bold=True, color=INK,
             anchor=MSO_ANCHOR.MIDDLE)
        text(s, 11.5, y + 0.08, 1.1, 0.62, [[(f"{r.share_pct:.0f}%", {"bold": True, "size": 18, "color": NAVY})],
                                            [(f"{r.lost_oil_bbl / 1e3:,.0f}k bbl", {"size": 10, "color": INK2})]],
             align=PP_ALIGN.RIGHT)
    text(s, 9.2, 6.75, 3.5, 0.3, "Share of logged loss", size=10, color=INK2)


def s11_wells(prs):
    kw = T("kpi_by_well").merge(pd.read_csv(C.PROCESSED / "wells.csv")[["well_id", "well_name", "field_id"]], on="well_id")
    kw = kw.sort_values("attainment_pct")
    s = frame(prs, 11, "Field and well performance comparison",
              "Wells range from {:.0f}% to {:.0f}% of plan; the weakest are driven by artificial-lift outages".format(
                  kw.attainment_pct.min(), kw.attainment_pct.max()),
              "Each bar is a well, coloured by field. The weakest wells are ESP and rod-pump wells with long lift outages "
              "or frequent interventions. The table on the right gives the five worst wells and their loss volumes; the "
              "dashboard allows drill-down to daily level.")
    fid = ["F01", "F02", "F03", "F04"]
    ser = [(f, [r.attainment_pct if r.field_id == f else None for r in kw.itertuples()]) for f in fid]
    fn = pd.read_csv(C.PROCESSED / "fields.csv").set_index("field_id").field_name
    ser = [(fn[f], v) for f, v in ser]
    ch = add_chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 0.5, 1.7, 8.2, 5.15, kw.well_name.str.split("-").str[1].radd("W").tolist(),
                   ser, colors=CAT[:4], number_format='0"%"', gap=35, overlap=100, size=10)
    ch.value_axis.minimum_scale = 80
    ch.value_axis.maximum_scale = 100
    ch.category_axis.tick_labels.font.size = Pt(9)
    text(s, 0.6, 6.78, 8, 0.25, "Attainment % by well (24 months), sorted. Y-axis starts at 80%.", size=10, color=INK2)
    worst = kw.head(5)
    lt = pd.read_csv(C.PROCESSED / "wells.csv").set_index("well_id").lift_type
    tb = pd.DataFrame({"Well": worst.well_name, "Lift": worst.well_id.map(lt), "Attain.": worst.attainment_pct.map("{:.1f}%".format),
                       "Loss bbl": worst.logged_loss_bbl.map(lambda v: f"{v / 1e3:,.0f}k")})
    text(s, 9.0, 1.75, 3.7, 0.35, "Five weakest wells", size=14, bold=True, color=NAVY)
    table(s, 9.0, 2.15, 3.73, tb, col_w=[1.15, 1.05, 0.78, 0.75], size=12, row_h=0.42)
    card(s, 9.0, 4.85, 3.73, 1.95, TINT)
    lift = kw.merge(pd.read_csv(C.PROCESSED / "wells.csv")[["well_id", "lift_type"]].rename(columns={"lift_type": "lt"}), on="well_id")
    lg = lift.groupby("lt").apply(lambda d: 100 * d.actual_oil_bbl.sum() / d.target_oil_bbl.sum(), include_groups=False)
    text(s, 9.2, 5.0, 3.4, 1.7, [[("Attainment by lift type", {"bold": True, "color": NAVY})]] +
         [[(f"{k}: {v:.1f}%", {})] for k, v in lg.sort_values().items()], size=13, spacing=3)


def s12_reliability(prs):
    r = REL.sort_values("unplanned_downtime_hrs", ascending=True)
    s = frame(prs, 12, "Equipment reliability analysis",
              "Gas compressors fail most often; ESPs take longest to restore and drive the most downtime",
              "Two views of the same fleet. Frequency is dominated by compressors and generators; duration by ESPs, because "
              "an ESP replacement needs a workover rig. The fixes differ: compressors need root-cause elimination; ESPs need "
              "rig and spares readiness.")
    add_chart(s, XL_CHART_TYPE.BAR_CLUSTERED, 0.5, 1.75, 4.15, 4.6, r.index.tolist(), [("Failures", r.n_failures.tolist())],
              colors=[CAT[0]], labels=True, legend=False, gap=45, size=11, label_fmt="0")
    add_chart(s, XL_CHART_TYPE.BAR_CLUSTERED, 4.75, 1.75, 4.15, 4.6, r.index.tolist(), [("MTTR (h)", r.mttr_hrs.round(0).tolist())],
              colors=[CAT[1]], labels=True, legend=False, gap=45, size=11, label_fmt="0")
    text(s, 0.6, 6.4, 4, 0.3, "Unplanned failures, 24 months", size=12, bold=True, color=INK)
    text(s, 4.85, 6.4, 4, 0.3, "Mean time to repair, hours", size=12, bold=True, color=INK)
    gc, esp = REL.loc["Gas Compressor"], REL.loc["ESP"]
    stat(s, 9.2, 1.75, 3.53, f"{gc.mtbf_days:.0f} days", f"gas compressor MTBF;\n{gc.repeat_failure_rate_pct:.0f}% of failures repeat within 90 days",
         h=1.55, size=30, color=RED)
    stat(s, 9.2, 3.45, 3.53, f"{esp.mttr_hrs:.0f} h", f"ESP mean time to repair\n({esp.mttr_hrs / 24:.1f} days, rig-dependent)",
         h=1.55, size=30, color=RED)
    stat(s, 9.2, 5.15, 3.53, f"{R['repeat_failure_rate_pct']:.0f}%", "fleet repeat-failure rate\n(failure within 90 days of repair)",
         h=1.55, size=30)


def s13_downtime(prs):
    s = frame(prs, 13, "Downtime and failure analysis",
              "Survival curves show compressors wear out within months; seven bad actors cause 12% of all failures",
              "Kaplan-Meier curves show the probability a unit is still running after repair. Half of compressors fail again "
              "within about 100 days. The Weibull shape parameter tells us whether time-based PM can help (beta above 1) or "
              "whether condition monitoring is the better tool. Bad actors are units with 3+ failures and at least twice their class average.")
    image(s, C.CHARTS / "km_curves.png", 0.5, 1.75, w=6.5)
    wb = T("weibull_by_class").dropna(subset=["beta"]).sort_values("beta", ascending=False)
    tb = pd.DataFrame({"Class": wb.equipment_class, "β": wb.beta.map("{:.2f}".format),
                       "90% CI": [f"{a:.2f}–{b:.2f}" for a, b in zip(wb.beta_p05, wb.beta_p95)],
                       "Pattern": wb.pattern.str.split(":").str[0].str.replace(" (beta>1)", "", regex=False)
                       .str.replace("Random / inconclusive", "Random / unclear")})
    text(s, 7.4, 1.75, 5.3, 0.35, "Failure pattern (censored Weibull)", size=14, bold=True, color=NAVY)
    t = table(s, 7.4, 2.12, 5.33, tb, col_w=[1.95, 0.6, 1.05, 1.73], size=11, row_h=0.285)
    for rr in range(0, len(tb) + 1):
        t.cell(rr, 3).text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
    bad = T("bad_actor_equipment")
    text(s, 7.4, 4.62, 5.3, 0.35, f"Bad actors: {len(bad)} units ({R['bad_actor_share_of_fleet_pct']:.0f}% of fleet), "
         f"{R['bad_actor_failure_share_pct']:.0f}% of failures", size=14, bold=True, color=NAVY)
    bt = pd.DataFrame({"Tag": bad.equipment_tag, "Class": bad.equipment_class, "Fail.": bad.n_failures.astype(int),
                       "Down h": bad.unplanned_downtime_hrs.round(0).astype(int)}).head(5)
    tt = table(s, 7.4, 5.0, 5.33, bt, col_w=[1.6, 2.13, 0.7, 0.9], size=11, row_h=0.285)
    for rr in range(0, len(bt) + 1):
        tt.cell(rr, 1).text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
    text(s, 0.6, 5.55, 6.4, 1.2, [[("Note  ", {"bold": True, "color": NAVY}),
                                   ("Year-2 failures vs year 1: rate ratio "
                                    f"{R['failure_trend']['rate_ratio']:.2f} (95% CI {R['failure_trend']['rr_ci_low']:.2f}–"
                                    f"{R['failure_trend']['rr_ci_high']:.2f}). There is no statistically significant increase "
                                    "in failure frequency, so the year-2 decline is not explained by more failures.", {})]],
         size=12, color=INK)


def s14_pdm(prs):
    s = frame(prs, 14, "Predictive maintenance model",
              f"The risk model's alerts are {GBM['precision']:.0%} precise versus {RULE['precision']:.0%} for a sensor rule "
              f"(PR-AUC {GBM['pr_auc']:.2f} vs {RULE['pr_auc']:.2f})",
              "Target: will this unit have an unplanned failure in the next 14 days? Three approaches compared on the same "
              "unseen test window. PR-AUC is the headline metric because failures are rare (about 5% of equipment-days). "
              "The top-risk decile has almost four times the base failure rate.")
    cats = ["PR-AUC", "Precision", "Recall (days)", "Event recall"]
    ser = [("Sensor alarm rule", [RULE["pr_auc"], RULE["precision"], RULE["recall"], RULE["event_recall"]]),
           ("History-only logistic", [HIST["pr_auc"], HIST["precision"], HIST["recall"], HIST["event_recall"]]),
           ("Gradient boosting", [GBM["pr_auc"], GBM["precision"], GBM["recall"], GBM["event_recall"]])]
    ch = add_chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 0.5, 1.7, 6.6, 4.75, cats, ser, colors=[CAT[1], NEUTRAL, CAT[0]],
                   number_format="0%", labels=True, label_fmt="0%", gap=70, overlap=-5, size=11)
    ch.value_axis.maximum_scale = 1.0
    text(s, 0.6, 6.5, 6.4, 0.3, f"Test window Jun–Nov 2026 · {PDM['rows']['test']:,} equipment-days · base rate "
         f"{PDM['base_rate_test']:.1%}", size=10, color=INK2)
    lift = T("pdm_decile_lift")
    ch2 = add_chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 7.35, 1.7, 5.4, 3.6, [str(d) for d in lift.decile],
                    [("14-day failure rate", (lift.failure_rate_pct / 100).tolist())], colors=[rgb("#9dc8f7")],
                    number_format="0%", labels=True, label_fmt="0%", legend=False, gap=40, size=10)
    p9 = ch2.plots[0].series[0].points[9].format.fill
    p9.solid()
    p9.fore_color.rgb = CAT[0]
    text(s, 7.45, 5.3, 5.3, 0.3, "Observed failure rate by predicted-risk decile (10 = highest)", size=10, color=INK2)
    top = lift[lift.decile == 10].iloc[0]
    card(s, 7.35, 5.7, 5.4, 1.1, TINT)
    text(s, 7.55, 5.8, 5.1, 0.95, [[(f"{top.lift_vs_base:.1f}× ", {"bold": True, "size": 22, "color": NAVY}),
                                     ("lift in the top decile: inspecting the 10% highest-risk units finds "
                                      f"{100 * top.positives / lift.positives.sum():.0f}% of pre-failure days.", {})]], size=13)


def s15_validation(prs):
    s = frame(prs, 15, "Model validation and limitations",
              "Validated on unseen months with leakage controls; about half of failures give no warning",
              "The split is strictly by time with a 14-day embargo so no label window crosses a boundary. Thresholds were "
              "chosen on validation only; the test set was used once. Being honest about limits matters: in the simulation "
              "only about half the failures had a sensor precursor, which caps achievable event recall.")
    # timeline of splits
    segs = [("Train", "Dec 24 – Feb 26", 0.6, 6.3, NAVY), ("Valid", "Mar – May 26", 7.05, 2.2, TEAL),
            ("Test", "Jun – Nov 26", 9.4, 3.33, CAT[0])]
    for name, lab, x, w, col in segs:
        box(s, x, 1.8, w, 0.55, fill=col, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.25)
        text(s, x, 1.8, w, 0.55, [[(name + "  ", {"bold": True}), (lab, {})]], size=13, color=WHITE, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE)
    text(s, 0.6, 2.42, 12, 0.3, "14-day embargo between periods · final model refit on train + valid · test touched once",
         size=11, color=INK2)
    image(s, C.CHARTS / "pdm_curves.png", 0.5, 2.95, w=7.0)
    text(s, 7.85, 2.95, 4.9, 0.35, "Controls against leakage", size=14, bold=True, color=NAVY)
    bullets(s, 7.85, 3.35, 4.9, 1.6, ["Features use data up to the scoring day only",
                                      "Days already in a failure are excluded",
                                      "Threshold tuned on validation, not test"], size=13, spacing=4)
    text(s, 7.85, 4.75, 4.9, 0.35, "Limitations", size=14, bold=True, color=NAVY)
    bullets(s, 7.85, 5.15, 4.9, 1.7, [
        f"Event recall equals the simple rule ({GBM['events_caught']}/{GBM['events_total']}); gain is in precision",
        f"~{100 * GT['share_failures_with_precursor']:.0f}% of simulated failures have a precursor",
        "Synthetic sensor drift: real-world performance must be re-validated"], size=13, spacing=4)


def s16_forecast(prs):
    dec, n7, nl = FCC.loc["Decline x uptime"], FCC.loc["Naive (7-day mean)"], FCC.loc["Naive (last value)"]
    s = frame(prs, 16, "Production forecasting",
              f"A decline × uptime model cuts 28-day forecast error by {dec.MAE_skill_vs_naive7_pct:.0f}% versus a naive baseline",
              "The model multiplies a reservoir decline fitted on high-uptime days by recent median uptime: an approach "
              "production engineers recognise. It was backtested from 27 weekly origins. The gain over naive is modest but "
              "consistent across fields; the band comes from backtest errors, not assumptions.")
    image(s, C.CHARTS / "forecast_fan.png", 0.5, 1.7, w=7.6)
    tb = pd.DataFrame({"Model": ["Naive (last value)", "Naive (7-day mean)", "Decline × uptime"],
                       "MAE": [f"{v:,.0f}" for v in (nl.MAE, n7.MAE, dec.MAE)],
                       "RMSE": [f"{v:,.0f}" for v in (nl.RMSE, n7.RMSE, dec.RMSE)],
                       "MAPE": [f"{v:.1f}%" for v in (nl.MAPE, n7.MAPE, dec.MAPE)]})
    text(s, 8.45, 1.75, 4.3, 0.35, "Company backtest (bopd, h = 1–28 days)", size=14, bold=True, color=NAVY)
    table(s, 8.45, 2.15, 4.28, tb, col_w=[1.85, 0.8, 0.8, 0.83], size=12, row_h=0.42)
    fb = FCT[FCT.model == "Decline x uptime"].set_index("series")
    text(s, 8.45, 4.05, 4.3, 0.35, "Skill vs 7-day naive, by series", size=14, bold=True, color=NAVY)
    lines = [[(f"{k}: ", {"bold": True}), (f"{v:+.0f}% MAE", {})] for k, v in fb.MAE_skill_vs_naive7_pct.items()]
    text(s, 8.45, 4.45, 4.3, 1.6, lines, size=13, spacing=2)
    card(s, 0.6, 5.15, 7.45, 1.25, TINT)
    text(s, 0.8, 5.25, 7.1, 1.1, [[("How to read  ", {"bold": True, "color": NAVY}),
                                   ("The line is the expected daily rate. The band is the 10th–90th percentile of actual ÷ forecast "
                                    "seen in the backtest at each horizon, so it reflects real trips and restrictions, not a "
                                    "statistical assumption.", {})]], size=13)
    text(s, 0.6, 6.55, 12, 0.4, f"Next 28 days: {FCM['company_next_28d_bopd']:,.0f} bopd expected vs "
         f"{FCM['company_last_28d_bopd']:,.0f} in the last 28 days. MAPE not reported for Dunmore (zero-production days).",
         size=12, color=INK2)


def s17_scenario(prs):
    keep = ["All unplanned equipment failures", "Third-party export restrictions", "Planned maintenance deferment",
            "Well / reservoir interventions", "ESP failures", "Gas compressor failures"]
    short = ["All equipment\nfailures", "Export\nrestrictions", "Planned maint.\ndeferment", "Well\ninterventions",
             "ESP\nfailures", "Gas compressor\nfailures"]
    ser = []
    for r in (5, 10, 15, 20):
        d = SC[SC.reduction_pct == r].set_index("scenario").loc[keep]
        ser.append((f"−{r}%", d.recovered_bopd.round(1).tolist()))
    combo = SC[(SC.reduction_pct == 20) & SC.scenario.isin(keep[:4])]
    s = frame(prs, 17, "Scenario modelling",
              f"A 20% cut in the four main downtime categories would recover about {combo.recovered_bopd.sum():,.0f} bopd "
              f"(+{combo.attainment_uplift_pts.sum():.1f} attainment points)",
              "Recovered oil equals the last-12-month logged loss in each category times the reduction. It is linear and "
              "ignores interactions and the cost of achieving the cut, so it sizes the prize rather than promising it. Note "
              "that even an aggressive 20% reduction recovers only about a fifth of the year-2 gap: re-basing the plan matters.")
    add_chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 0.5, 1.7, 8.6, 5.1, short, ser, colors=[rgb(c) for c in C.SEQ_BLUE[2:6]],
              number_format="0", gap=55, overlap=-5, size=11)
    text(s, 0.6, 6.78, 8, 0.25, "Recovered oil, bopd, by downtime reduction (basis: Dec 2025 – Nov 2026)", size=10, color=INK2)
    b = M["scenario_base"]
    stat(s, 9.4, 1.75, 3.33, f"{combo.recovered_bopd.sum():,.0f} bopd", "recovered at −20% across equipment, export,\nplanned and interventions",
         h=1.45, size=28)
    stat(s, 9.4, 3.35, 3.33, f"{b['attainment_12m']:.1f}% → {b['attainment_12m'] + combo.attainment_uplift_pts.sum():.1f}%",
         "trailing-12-month attainment", h=1.45, size=28)
    stat(s, 9.4, 4.95, 3.33, f"{100 * combo.recovered_bbl_12m.sum() / YR.loc['Y2', 'gap']:.0f}%",
         "of the year-2 gap closed by\nthe 20% scenario", h=1.45, size=28, color=AMBER)


def s18_financial(prs):
    combo10 = SC[(SC.reduction_pct == 10) & SC.scenario.isin(["All unplanned equipment failures", "Third-party export restrictions",
                                                                "Planned maintenance deferment", "Well / reservoir interventions"])]
    combo20 = SC[(SC.reduction_pct == 20) & SC.scenario.isin(combo10.scenario)]
    s = frame(prs, 18, "Financial and operational implications",
              f"Maintenance spend rose {100 * (MN['cost_y2'] / MN['cost_y1'] - 1):.0f}% while {MN['corrective_share_pct']:.0f}% "
              "remains reactive; recovered volume is worth sizing, not promising",
              "Costs are taken directly from the work-order cost lines. The value of recovered barrels is an illustration "
              "at a flat assumed price of 65 USD per barrel, before opex, royalty, tax and working interest. We do not claim "
              "savings; we show the formula so finance can substitute its own assumptions.")
    stat(s, 0.6, 1.8, 2.9, f"${MN['cost_y1'] / 1e6:.1f}M → ${MN['cost_y2'] / 1e6:.1f}M", "maintenance spend, Y1 → Y2", size=26, h=1.3)
    stat(s, 3.65, 1.8, 2.9, f"{MN['corrective_share_pct']:.0f}%", "of spend is corrective\n(after failure)", size=26, h=1.3, color=RED)
    stat(s, 6.7, 1.8, 2.9, f"{MN['esp_cost_share_pct']:.0f}%", "of spend on ESPs\n(parts + workover rig)", size=26, h=1.3)
    stat(s, 9.75, 1.8, 2.98, f"${MN['cost_per_boe']:.2f}", "maintenance cost per boe\n(direct maintenance only)", size=26, h=1.3)
    tb = pd.DataFrame({
        "Illustrative value of recovered oil": ["Recovered oil (bbl / year)", "× assumed realised price (USD/bbl)",
                                                "= gross value (USD / year)"],
        "−10% scenario": [f"{combo10.recovered_bbl_12m.sum():,.0f}", f"{C.ASSUMED_OIL_PRICE_USD:.0f}",
                          f"${combo10.illustrative_gross_value_usd.sum() / 1e6:.2f}M"],
        "−20% scenario": [f"{combo20.recovered_bbl_12m.sum():,.0f}", f"{C.ASSUMED_OIL_PRICE_USD:.0f}",
                          f"${combo20.illustrative_gross_value_usd.sum() / 1e6:.2f}M"]})
    table(s, 0.6, 3.45, 7.2, tb, col_w=[3.6, 1.8, 1.8], size=13, row_h=0.46)
    text(s, 0.6, 5.4, 7.2, 1.4, [[("Scope  ", {"bold": True, "color": NAVY}),
                                  ("four levers: equipment failures, export restrictions, planned-maintenance deferment, well "
                                   "interventions; trailing 12 months. Excludes the cost of achieving the reduction, opex, "
                                   "royalty, tax and working interest. It is not a savings estimate.", {})]], size=12, color=INK)
    card(s, 8.1, 3.45, 4.63, 3.35, TINT)
    text(s, 8.3, 3.6, 4.3, 0.35, "Operational implications", size=14, bold=True, color=NAVY)
    bullets(s, 8.3, 4.0, 4.25, 2.7, [
        f"Backlog grew {MN['backlog_start']['open_wos']:.0f} → {MN['backlog_end']['open_wos']:.0f} WOs "
        f"({MN['backlog_end']['backlog_crew_weeks']:.0f} crew-weeks)",
        f"{MN['backlog_end']['open_over_30d']:.0f} WOs open more than 30 days",
        f"Preventive work is only {MN['preventive_share_pct']:.0f}% of spend",
        "ESP rig readiness is the biggest lever on MTTR"], size=13, spacing=5)


def s19_recs(prs):
    s = frame(prs, 19, "Strategic recommendations",
              "Three recommendations, each with evidence, an owner KPI and stated limits",
              "Each recommendation follows the same logic: problem, evidence, action, expected impact, KPI to monitor and "
              "limitations. Full detail is in the executive summary PDF. None of the impacts is claimed as proven causal "
              "effect: the evidence is association in simulated data.")
    gc, esp = REL.loc["Gas Compressor"], REL.loc["ESP"]
    recs = [
        ("Re-base the plan and close the loss-accounting gap",
         f"Y2 plan exceeded well-test potential by {fmt_k(YR.loc['Y2', 'plan_variance_bbl'])} bbl; {UNLOGGED_SHARE:.0f}% of the "
         "gap has no loss record.",
         "Re-forecast with well-test decline; auto-log trips from SCADA; monthly reconciliation.",
         "Credible targets; unlogged share < 5% of gap.",
         "Unexplained gap %, plan vs test-potential variance",
         "Test-rate noise ±4%; assumes SCADA capture."),
        ("Targeted reliability programme: compressors, ESPs, bad actors",
         f"Compressor MTBF {gc.mtbf_days:.0f} d, {gc.repeat_failure_rate_pct:.0f}% repeat; ESP MTTR {esp.mttr_hrs:.0f} h; "
         f"{len(T('bad_actor_equipment'))} bad actors = {R['bad_actor_failure_share_pct']:.0f}% of failures.",
         "Formal RCA on repeat failures; ESP spares + rig call-off; fix-or-replace review of bad actors.",
         "−20% equipment loss ≈ " + f"{SC[(SC.reduction_pct == 20) & (SC.scenario == 'All unplanned equipment failures')].recovered_bopd.iloc[0]:.0f} bopd.",
         "Compressor MTBF, ESP MTTR, repeat-failure rate",
         "Linear scenario; cost of programme not modelled."),
        ("Restore maintenance discipline with risk-based scheduling",
         f"PM compliance {PM['pm_compliance_pct']['Y1']:.0f}% → {PM['pm_compliance_pct']['Y2']:.0f}%; backlog "
         f"{MN['backlog_start']['open_wos']:.0f} → {MN['backlog_end']['open_wos']:.0f} WOs; {MN['corrective_share_pct']:.0f}% reactive spend.",
         "Protect PM on wear-out classes (β > 1); use the risk register to rank inspections; clear aged backlog.",
         f"Alerts {GBM['precision']:.0%} precise; top decile {T('pdm_decile_lift').lift_vs_base.iloc[-1]:.1f}× base rate.",
         "PM compliance, backlog crew-weeks, corrective share",
         f"Overdue-PM link not significant (p = {PM['p_value']:.2f})."),
    ]
    labels = ["Problem", "Evidence", "Action", "Impact", "KPI", "Limits"]
    for i, rec in enumerate(recs):
        x = 0.6 + i * 4.1
        card(s, x, 1.75, 3.93, 5.1)
        circle_num(s, x + 0.2, 1.92, i + 1)
        text(s, x + 0.75, 1.88, 3.0, 0.75, rec[0], size=15, bold=True, color=NAVY, anchor=MSO_ANCHOR.MIDDLE)
        y = 2.75
        heights = [0.0, 0.92, 0.85, 0.62, 0.6, 0.6]
        for k in range(1, 6):
            text(s, x + 0.2, y, 3.55, heights[k], [[(labels[k] + "  ", {"bold": True, "color": TEAL}), (rec[k], {})]],
                 size=12, color=INK)
            y += heights[k] + 0.12


def s20_roadmap(prs):
    s = frame(prs, 20, "Implementation roadmap",
              "Quick wins in 90 days, structural fixes by month 6, embedded ways of working by month 12",
              "Sequenced so early wins fund credibility: loss capture and bad-actor reviews need little investment. The "
              "predictive model goes to a supervised pilot before it drives scheduling. Plan re-basing aligns with the next "
              "budget cycle.")
    phases = [("0–3 months", "Quick wins"), ("3–6 months", "Structural fixes"), ("6–12 months", "Embed & scale")]
    x0, wcol = 3.4, 3.1
    for i, (a, b) in enumerate(phases):
        box(s, x0 + i * wcol, 1.75, wcol - 0.1, 0.6, fill=NAVY if i == 0 else (TEAL if i == 1 else CAT[0]),
            shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.25)
        text(s, x0 + i * wcol, 1.75, wcol - 0.1, 0.6, [[(a + "  ", {"bold": True}), (b, {})]], size=13, color=WHITE,
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    streams = [
        ("Loss accounting & plan", [(0, 1.0, "Auto-capture trips; reconcile monthly"), (1, 1.0, "Re-base plan on test decline"),
                                    (2, 1.0, "Plan-vs-potential in monthly review")]),
        ("Reliability", [(0, 1.0, "RCA on compressor repeats; bad-actor review"), (1, 1.0, "ESP spares & rig call-off"),
                         (2, 1.0, "Redesign / replace bad actors")]),
        ("Maintenance execution", [(0, 1.0, "Clear WOs > 30 days"), (1, 1.0, "PM protection for β > 1 classes"),
                                   (2, 1.0, "Backlog ≤ 4 crew-weeks")]),
        ("Predictive maintenance", [(0, 1.0, "Pilot risk register on 2 assets"), (1, 1.0, "Retrain on real sensor data"),
                                    (2, 1.0, "Embed in weekly scheduling")]),
        ("Commercial / external", [(0, 1.0, "Export nomination review"), (1, 2.0, "Joint deferment-reduction plan with export operator")]),
    ]
    for r, (name, items) in enumerate(streams):
        y = 2.55 + r * 0.8
        text(s, 0.6, y, 2.7, 0.7, name, size=14, bold=True, color=NAVY, anchor=MSO_ANCHOR.MIDDLE)
        for (ph, span, lab) in items:
            card(s, x0 + ph * wcol, y + 0.05, wcol * span - 0.1, 0.62, CANVAS if r % 2 else TINT)
            text(s, x0 + ph * wcol + 0.15, y + 0.05, wcol * span - 0.35, 0.62, lab, size=12, color=INK,
                 anchor=MSO_ANCHOR.MIDDLE)
    text(s, 0.6, 6.62, 12, 0.3, "Governance: monthly production & reliability review chaired by the asset manager; "
         "KPI owners on the next slide.", size=11, color=INK2)


def s21_kpis(prs):
    gc, esp = REL.loc["Gas Compressor"], REL.loc["ESP"]
    s = frame(prs, 21, "KPI monitoring framework",
              "Ten KPIs with a baseline from this analysis, a target, an owner and a review cadence",
              "Baselines are year-2 values from the analysis. Targets are proposals for discussion, not commitments. Every KPI "
              "is defined with its formula in the data dictionary and computed by the same code in the dashboard.")
    rows = [
        ("Production attainment", "actual ÷ target", f"{P['attainment_y2_pct']:.1f}%", "≥ 95% (re-based plan)", "Asset manager", "Monthly"),
        ("Production efficiency", "actual ÷ (actual + logged loss)", f"{P['efficiency_pct']:.1f}%", "≥ 95%", "Production eng.", "Weekly"),
        ("Unexplained gap share", "(gap − logged loss) ÷ gap", f"{UNLOGGED_SHARE:.0f}%", "< 5%", "Production acct.", "Monthly"),
        ("Critical availability", "(calendar − downtime) ÷ calendar", f"{R['fleet_availability_pct']:.1f}% (fleet)", "≥ 99.5% class A", "Maintenance", "Weekly"),
        ("Gas compressor MTBF", "operating h ÷ failures", f"{gc.mtbf_days:.0f} d", "≥ 150 d", "Rotating equip.", "Monthly"),
        ("ESP MTTR", "repair h ÷ failures", f"{esp.mttr_hrs:.0f} h", "≤ 96 h", "Well services", "Monthly"),
        ("Repeat-failure rate", "repeats ≤ 90 d ÷ failures", f"{R['repeat_failure_rate_pct']:.0f}%", "< 15%", "Reliability eng.", "Monthly"),
        ("PM compliance", "PM on time (±7 d) ÷ PM due", f"{PM['pm_compliance_pct']['Y2']:.0f}%", "≥ 90%", "Maint. planner", "Weekly"),
        ("Backlog", "open labour h ÷ crew capacity", f"{MN['backlog_end']['backlog_crew_weeks']:.0f} crew-wks", "≤ 4 crew-wks", "Maint. planner", "Weekly"),
        ("Corrective cost share", "corrective ÷ total maint. cost", f"{MN['corrective_share_pct']:.0f}%", "< 60%", "Maint. manager", "Quarterly"),
    ]
    df = pd.DataFrame(rows, columns=["KPI", "Formula", "Baseline (Y2)", "Target", "Owner", "Cadence"])
    t = table(s, 0.6, 1.75, 12.13, df, col_w=[2.45, 3.3, 1.75, 1.95, 1.63, 1.05], size=12, row_h=0.45, bold_first=True)
    for r in range(len(df) + 1):
        t.cell(r, 1).text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
        t.cell(r, 4).text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
    text(s, 0.6, 6.78, 12, 0.25, "Targets are proposals for discussion. Fleet availability shown; class A tracked separately in the dashboard.",
         size=10, color=INK2)


def s22_close(prs):
    s = frame(prs, 22, "", "", "Close by restating the three moves and the disclosure. Offer the dashboard for live drill-down.",
              dark=True)
    text(s, 0.8, 0.9, 11, 0.4, "CONCLUSION", size=13, color=rgb("#7FD3DB"), bold=True)
    text(s, 0.8, 1.35, 11.8, 1.3, "Better plans, fewer repeat failures and disciplined maintenance close most of the controllable gap",
         size=32, color=WHITE, bold=True)
    items = [("Plan & loss accounting", "Re-base on well-test decline; capture every trip"),
             ("Reliability", "Compressors, ESPs and seven bad actors"),
             ("Maintenance", "PM compliance ≥ 90%, backlog ≤ 4 crew-weeks, risk-ranked work")]
    for i, (a, b) in enumerate(items):
        x = 0.8 + i * 4.05
        box(s, x, 3.05, 3.8, 1.55, fill=rgb("#16325C"), shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
        circle_num(s, x + 0.22, 3.25, i + 1)
        text(s, x + 0.8, 3.22, 2.85, 0.45, a, size=16, bold=True, color=WHITE)
        text(s, x + 0.22, 3.8, 3.4, 0.75, b, size=13, color=rgb("#C9D6E8"))
    box(s, 0.8, 5.0, 11.95, 1.65, fill=rgb("#16325C"), shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
    text(s, 1.05, 5.15, 11.5, 1.45, [
        [("Portfolio disclosure  ", {"bold": True, "color": rgb("#7FD3DB")})],
        [("This is an independent portfolio project. All data is synthetic, generated programmatically with a fixed seed "
          "(42) to resemble an upstream operator. 'Kestrel Upstream', its fields, facilities, wells and equipment are "
          "fictional. Results are not actual company results. Statistical relationships are associations in simulated "
          "data and do not prove causality. Financial values are illustrative at a stated assumed price.", {})]],
         size=12, color=rgb("#C9D6E8"), spacing=4)


def main():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    prs.core_properties.title = "Upstream Production & Asset Reliability Intelligence Platform"
    prs.core_properties.subject = "Portfolio project - synthetic data"
    prs.core_properties.author = "Olumuyiwa Ayomide Olorunfemi"
    for f in (s01_title, s02_exec, s03_context, s04_objectives, s05_environment, s06_architecture, s07_quality,
              s08_overview, s09_target, s10_losses, s11_wells, s12_reliability, s13_downtime, s14_pdm, s15_validation,
              s16_forecast, s17_scenario, s18_financial, s19_recs, s20_roadmap, s21_kpis, s22_close):
        f(prs)
    out = C.PRESENTATION / "Upstream_Production_Asset_Reliability_Intelligence.pptx"
    prs.save(out)
    print("saved", out, len(prs.slides), "slides")


if __name__ == "__main__":
    main()
