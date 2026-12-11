"""10-slide dashboard walkthrough deck (python-pptx), author on every slide.

Run:  python -m src.build_walkthrough   (needs presentation/shots/*.png from the web dashboard)
"""
import json

import pandas as pd
from PIL import Image as PImage
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches

from src import config as C
from src.build_pptx import box, circle_num, rgb, text

AUTHOR = "Olumuyiwa Ayomide Olorunfemi"
import os
URL = os.environ.get("DASHBOARD_URL", "")  # set to your own hosted link, e.g. https://<you>.github.io/upstream-dashboard
LINK = URL or "available in the portfolio repository (web/index.html)"
OR, BLK, INK2, CARD, WHITE, ORL = rgb("#F7931E"), rgb("#151515"), rgb("#6B7079"), rgb("#F6F6F7"), rgb("#FFFFFF"), rgb("#FFF1E0")
SHOTS = C.PRESENTATION / "shots"
TOTAL = 10
M = json.loads((C.OUTPUTS / "metrics.json").read_text())
PDM = json.loads((C.OUTPUTS / "pdm_metrics.json").read_text())
T = lambda n: pd.read_csv(C.TABLES / f"{n}.csv")  # noqa: E731


def crop(name, box_px, out):
    """Crop a region of a 2x screenshot (coords in CSS px) and save; aspect preserved on insert."""
    im = PImage.open(SHOTS / f"{name}.png")
    x0, y0, x1, y1 = [v * 2 for v in box_px]
    p = SHOTS / f"_{out}.png"
    im.crop((x0, y0, x1, y1)).save(p)
    return p


def pic(s, path, x, y, w, h):
    im = PImage.open(path)
    ar = im.height / im.width
    if w * ar > h:
        w2, h2 = h / ar, h
    else:
        w2, h2 = w, w * ar
    xo, yo = x + (w - w2) / 2, y + (h - h2) / 2
    frame = box(s, xo - 0.04, yo - 0.04, w2 + 0.08, h2 + 0.08, fill=rgb("#E6E6EA"), shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.02)
    s.shapes.add_picture(str(path), Inches(xo), Inches(yo), Inches(w2), Inches(h2))
    return xo, yo, w2, h2


def base(prs, n, kicker, title, notes, dark=False):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = BLK if dark else WHITE
    fg, sub = (WHITE, rgb("#A9ADB5")) if dark else (BLK, INK2)
    if title:
        text(s, 0.6, 0.38, 9, 0.3, kicker, size=12, color=OR, bold=True)
        text(s, 0.6, 0.66, 12.1, 0.9, title, size=26, color=fg, bold=True)
    text(s, 0.6, 7.05, 10.5, 0.3, [[("Author: ", {}), (AUTHOR, {"bold": True}),
                                    ("  ·  Upstream Production & Asset Reliability Dashboard  ·  synthetic data, portfolio project", {})]],
         size=10, color=sub)
    text(s, 11.73, 7.05, 1.0, 0.3, f"{n} / {TOTAL}", size=10, color=sub, align=PP_ALIGN.RIGHT)
    s.notes_slide.notes_text_frame.text = notes
    return s


def callouts(s, items, x=9.05, y=1.7, w=3.68):
    """Numbered annotation cards: (headline, detail)."""
    h = (5.15 - 0.18 * (len(items) - 1)) / len(items)
    for i, (hd, dt) in enumerate(items):
        yy = y + i * (h + 0.18)
        box(s, x, yy, w, h, fill=CARD, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
        circle_num(s, x + 0.18, yy + 0.18, i + 1, d=0.4, fill=OR)
        text(s, x + 0.7, yy + 0.16, w - 0.85, 0.5, hd, size=14, bold=True, color=BLK)
        text(s, x + 0.7, yy + 0.62, w - 0.85, h - 0.7, dt, size=12, color=INK2)


def page_slide(prs, n, shot, region, kicker, title, items, notes):
    s = base(prs, n, kicker, title, notes)
    pic(s, crop(shot, region, f"{shot}{n}"), 0.6, 1.7, 8.2, 5.15)
    callouts(s, items)
    return s


def main():
    P, R, PMm, MN = M["production"], M["reliability"], M["pm"], M["maintenance"]
    wf = {r["component"]: r for r in M["losses"]["waterfall"]}
    rel = T("reliability_by_class").set_index("equipment_class")
    g = PDM["test_comparison"]["Gradient boosting (sensors + history)"]
    ru = PDM["test_comparison"]["Baseline A: sensor alarm rule"]
    lift = T("pdm_decile_lift")
    fm = T("forecast_backtest_metrics")
    dec = fm[(fm.series == "Company") & (fm.model == "Decline x uptime")].iloc[0]
    sc = T("scenario_downtime_reduction")
    top = M["losses"]["top_drivers"]
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    prs.core_properties.author = AUTHOR
    prs.core_properties.title = "Upstream Production & Asset Reliability Dashboard - walkthrough"

    # 1 cover
    s = base(prs, 1, "", "", "Introduce yourself and the dashboard: one place to see production, losses, reliability, "
             "maintenance and forecasts for a simulated upstream operator. Every number is computed by the project pipeline.", dark=True)
    text(s, 0.8, 0.75, 8, 0.4, "DASHBOARD WALKTHROUGH · PORTFOLIO PROJECT", size=13, color=OR, bold=True)
    text(s, 0.8, 1.25, 6.4, 2.2, "Upstream Production & Asset Reliability Dashboard", size=40, color=WHITE, bold=True)
    text(s, 0.8, 3.55, 6.2, 1.0, "Eight interactive pages that turn production, maintenance and sensor data into operating decisions",
         size=17, color=rgb("#C9CCD2"))
    box(s, 0.8, 4.85, 5.9, 1.15, fill=rgb("#1E1E20"), shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.12)
    text(s, 1.05, 4.97, 5.5, 0.4, AUTHOR, size=18, color=WHITE, bold=True)
    text(s, 1.05, 5.4, 5.5, 0.5, "Author", size=13, color=OR)
    text(s, 0.8, 6.25, 6.2, 0.5, [[("Live dashboard: ", {"bold": True, "color": WHITE}), (LINK, {"color": rgb("#C9CCD2")})]], size=11)
    pic(s, crop("overview", (232, 0, 1440, 760), "cover"), 7.3, 0.75, 5.45, 5.9)

    # 2 structure
    s = base(prs, 2, "HOW IT FITS TOGETHER", "From raw operational data to eight decision pages",
             "Walk through the pipeline left to right, then the eight pages. Each page answers one management question; "
             "filters for field and period apply across pages.")
    steps = [("Synthetic data", "13 related tables, 24 months, seed 42"), ("Cleaning & SQL", "17 defect types found, 48 checks"),
             ("Analytics & ML", "KPIs, survival, risk model, forecast"), ("Dashboard", "8 pages, field and period filters")]
    for i, (a, b) in enumerate(steps):
        x = 0.6 + i * 3.08
        box(s, x, 1.75, 2.85, 1.15, fill=BLK if i == 3 else CARD, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.12)
        text(s, x + 0.2, 1.87, 2.5, 0.4, a, size=16, bold=True, color=OR if i == 3 else BLK)
        text(s, x + 0.2, 2.3, 2.5, 0.55, b, size=12, color=rgb("#C9CCD2") if i == 3 else INK2)
        if i < 3:
            ar = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + 2.88), Inches(2.22), Inches(0.17), Inches(0.22))
            ar.fill.solid()
            ar.fill.fore_color.rgb = OR
            ar.line.fill.background()
    pages = [("Executive Overview", "Are we delivering the plan?"), ("Production Performance", "Which fields and wells deliver?"),
             ("Loss Intelligence", "Where does the oil go?"), ("Asset Reliability", "What fails, and for how long?"),
             ("Predictive Maintenance", "What fails in the next 14 days?"), ("Maintenance Cost", "Is spend and backlog under control?"),
             ("Forecasting", "What comes in the next 28 days?"), ("Scenario Modelling", "What is reducing downtime worth?")]
    for i, (a, b) in enumerate(pages):
        r_, c_ = divmod(i, 4)
        x, y = 0.6 + c_ * 3.08, 3.3 + r_ * 1.75
        box(s, x, y, 2.85, 1.55, fill=WHITE, line=rgb("#E6E6EA"), shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.1)
        circle_num(s, x + 0.2, y + 0.2, i + 1, d=0.4, fill=OR)
        text(s, x + 0.2, y + 0.7, 2.5, 0.4, a, size=14, bold=True, color=BLK)
        text(s, x + 0.2, y + 1.07, 2.5, 0.4, b, size=12, color=INK2)

    # 3 overview
    page_slide(prs, 3, "overview", (248, 70, 1440, 800), "PAGE 1 · EXECUTIVE OVERVIEW",
               f"Attainment is {P['attainment_pct']:.1f}%, and the gap widened from year 1 to year 2", [
                   ("Hero KPI card", f"{P['attainment_pct']:.1f}% of plan delivered; {P['attainment_y1_pct']:.1f}% in year 1 → "
                                     f"{P['attainment_y2_pct']:.1f}% in year 2."),
                   ("Actual vs target trend", "The orange area falls away from the dashed plan line from mid-2025."),
                   ("Loss donut", f"{M['losses']['by_category']['Unplanned Equipment Failure'] / P['logged_loss_bbl'] * 100:.0f}% equipment failure; "
                                  "the rest is export restriction, planned work, interventions and weather.")],
               "Start here in any review. The hero card gives the answer, the trend shows when the gap opened, and the donut "
               "shows equipment is only about a quarter of logged loss.")
    # 4 production
    kw = T("kpi_by_well").sort_values("attainment_pct")
    page_slide(prs, 4, "production", (248, 70, 1440, 800), "PAGE 2 · PRODUCTION PERFORMANCE",
               f"Wells range from {kw.attainment_pct.min():.0f}% to {kw.attainment_pct.max():.0f}% of plan; the heatmap shows when each slipped", [
                   ("Stacked field trend", "Monthly bopd by field; every field declines, so the issue is portfolio-wide."),
                   ("Productivity vs water cut", f"Each bubble is a well. Water cut rose from {P['water_cut_start_pct']:.0f}% to "
                                                 f"{P['water_cut_end_pct']:.0f}% over the period."),
                   ("Well × month heatmap", "Red cells mark months below plan; the scorecard below ranks wells weakest first.")],
               "Use the field filter to focus on one field. Hover the heatmap to see attainment for any well and month.")
    # 5 losses
    page_slide(prs, 5, "losses", (248, 70, 1440, 830), "PAGE 3 · LOSS INTELLIGENCE",
               f"Export restrictions are the largest single driver at {top[0]['share_pct']:.0f}% of logged loss", [
                   ("Pareto of drivers", f"{top[0]['driver']} {top[0]['share_pct']:.0f}%, well interventions {top[1]['share_pct']:.0f}%, "
                                         f"ESP failures {top[2]['share_pct']:.0f}%."),
                   ("Target-to-actual bridge", f"{wf['Unlogged loss & allocation variance']['share_of_gap_pct']:.0f}% of the "
                                               f"{P['gap_bbl'] / 1e6:.2f}M bbl gap has no loss record."),
                   ("Monthly stack", "Shows which category drove each month's loss, for example turnaround months.")],
               "This page explains the gap. The bridge is the key visual: it separates recorded losses from the unrecorded part.")
    # 6 reliability
    gc, esp = rel.loc["Gas Compressor"], rel.loc["ESP"]
    page_slide(prs, 6, "reliability", (248, 70, 1440, 800), "PAGE 4 · ASSET RELIABILITY",
               f"Gas compressors fail every {gc.mtbf_days:.0f} days on average; ESPs take {esp.mttr_hrs:.0f} hours to restore", [
                   ("KPI row", f"{R['n_failures']} failures, {R['repeat_failure_rate_pct']:.0f}% repeat within 90 days."),
                   ("Failures by class", "Ranked bars with downtime hours: frequency and duration point to different fixes."),
                   ("Survival curves", f"Half of compressors fail again within about 100 days; {R['n_bad_actors']} bad actors cause "
                                       f"{R['bad_actor_failure_share_pct']:.0f}% of failures.")],
               "Frequency (compressors) and duration (ESPs) need different responses: root-cause elimination versus rig and spares readiness.")
    # 7 pdm
    page_slide(prs, 7, "pdm", (248, 70, 1440, 800), "PAGE 5 · PREDICTIVE MAINTENANCE",
               f"Risk-model alerts are {g['precision']:.0%} precise against {ru['precision']:.0%} for a simple sensor rule", [
                   ("Validated honestly", f"Unseen test window (Jun–Nov 2026), PR-AUC {g['pr_auc']:.2f} vs {ru['pr_auc']:.2f} for the rule."),
                   ("Risk register", "Equipment ranked by 14-day failure risk with vibration trend and overdue-PM flag."),
                   ("Decile lift", f"The riskiest 10% of equipment-days fail at {lift.lift_vs_base.iloc[-1]:.1f}× the base rate.")],
               f"Be candid: the model warns of the same {g['events_caught']} of {g['events_total']} failures as the rule; its value is "
               "fewer false alarms and better ranking. About half the simulated failures have no warning sign.")
    # 8 cost + forecast
    s = base(prs, 8, "PAGES 6 & 7 · MAINTENANCE COST AND FORECASTING",
             f"Spend is {MN['corrective_share_pct']:.0f}% reactive, and the 28-day forecast beats a naive baseline by {dec.MAE_skill_vs_naive7_pct:.0f}%",
             "Two operational pages. Cost shows where money goes and whether backlog is growing. Forecasting shows the next 28 days "
             "with an uncertainty band derived from backtest errors.")
    pic(s, crop("cost", (248, 70, 1440, 800), "cost8"), 0.6, 1.7, 6.0, 3.7)
    pic(s, crop("forecast", (248, 70, 1440, 800), "fc8"), 6.73, 1.7, 6.0, 3.7)
    for x, items in [(0.6, [("Cost", f"${MN['cost_y1'] / 1e6:.1f}M → ${MN['cost_y2'] / 1e6:.1f}M year on year; backlog "
                                      f"{MN['backlog_start']['open_wos']:.0f} → {MN['backlog_end']['open_wos']:.0f} work orders.")]),
                     (6.73, [("Forecast", f"MAE {dec.MAE:,.0f} bopd, MAPE {dec.MAPE:.1f}% over 27 weekly backtest origins.")])]:
        box(s, x, 5.6, 6.0, 1.2, fill=CARD, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.1)
        circle_num(s, x + 0.2, 5.78, 1 if x < 1 else 2, d=0.4, fill=OR)
        text(s, x + 0.75, 5.72, 5.1, 0.4, items[0][0], size=14, bold=True, color=BLK)
        text(s, x + 0.75, 6.1, 5.1, 0.65, items[0][1], size=12, color=INK2)
    # 9 scenario
    c20 = sc[(sc.reduction_pct == 20) & sc.scenario.isin(["All unplanned equipment failures", "Third-party export restrictions",
                                                          "Planned maintenance deferment", "Well / reservoir interventions"])]
    page_slide(prs, 9, "scenario", (248, 70, 1440, 820), "PAGE 8 · SCENARIO MODELLING",
               f"A 20% cut in the four main downtime categories is worth about {c20.recovered_bopd.sum():,.0f} bopd", [
                   ("Interactive sliders", "Set a reduction per category (0–30%) or use the 5/10/15/20% presets."),
                   ("Transparent value", f"Value = recovered bbl × an adjustable price (default ${C.ASSUMED_OIL_PRICE_USD:.0f}/bbl), "
                                         "shown as illustrative, not savings."),
                   ("Standard scenarios", "Side-by-side bars compare all categories at every reduction level.")],
               "Use this page to size the prize and set targets. It is linear and excludes the cost of achieving each reduction.")
    # 10 close
    s = base(prs, 10, "", "", "Close with the three takeaways and the link. Invite the audience to open the dashboard and filter it themselves.",
             dark=True)
    text(s, 0.8, 0.8, 10, 0.4, "WHAT THE DASHBOARD TELLS MANAGEMENT", size=13, color=OR, bold=True)
    text(s, 0.8, 1.3, 11.8, 1.0, "Three moves close most of the controllable gap", size=34, color=WHITE, bold=True)
    tk = [("Re-base the plan", f"Year-2 plan was optimistic and {wf['Unlogged loss & allocation variance']['share_of_gap_pct']:.0f}% of the gap is unrecorded."),
          ("Fix repeat failures", f"Compressor MTBF {gc.mtbf_days:.0f} days; ESP MTTR {esp.mttr_hrs:.0f} h; {R['n_bad_actors']} bad actors."),
          ("Restore maintenance discipline", f"PM compliance {PMm['pm_compliance_pct']['Y1']:.0f}% → {PMm['pm_compliance_pct']['Y2']:.0f}%; "
                                             "use the risk register to rank work.")]
    for i, (a, b) in enumerate(tk):
        x = 0.8 + i * 4.05
        box(s, x, 2.75, 3.8, 1.9, fill=rgb("#1E1E20"), shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.1)
        circle_num(s, x + 0.22, 2.95, i + 1, d=0.42, fill=OR)
        text(s, x + 0.8, 2.95, 2.9, 0.45, a, size=16, bold=True, color=WHITE)
        text(s, x + 0.22, 3.55, 3.4, 1.0, b, size=13, color=rgb("#C9CCD2"))
    box(s, 0.8, 5.0, 11.95, 1.75, fill=rgb("#1E1E20"), shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
    text(s, 1.05, 5.15, 11.5, 1.5, [
        [("Explore it live  ", {"bold": True, "color": OR}), (LINK, {"color": WHITE})],
        [("Built by ", {}), (AUTHOR, {"bold": True, "color": WHITE}),
         (" with Python, SQL, scikit-learn, Streamlit/Plotly and a Power BI-ready star schema.", {})],
        [("Disclosure: all data is synthetic (seed 42) and fictional; results are not actual company results; relationships are "
          "associations, not proof of causation.", {"size": 11})]], size=13, color=rgb("#C9CCD2"), spacing=6)
    # make every URL a real clickable hyperlink; add the GitHub link to the closing slide
    GH = "https://github.com/miracleayomide0203-design/upstream-production-intelligence"
    last = prs.slides[TOTAL - 1]
    text(last, 1.05, 6.45, 11.5, 0.3, [[("Code, SQL and Power BI files  ", {"bold": True, "color": OR}), (GH, {"color": WHITE})]], size=12)
    for sl in prs.slides:
        for shp in sl.shapes:
            if shp.has_text_frame:
                for p in shp.text_frame.paragraphs:
                    for r in p.runs:
                        if r.text.strip().startswith("https://"):
                            r.hyperlink.address = r.text.strip()
                            r.font.underline = True
    # link colour = dashboard orange (readable on the dark slides that carry the links)
    import re as _re
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    theme = prs.slide_masters[0].part.part_related_by(RT.THEME)
    xml = theme.blob.decode("utf-8")
    for tag in ("hlink", "folHlink"):
        xml = _re.sub(rf"<a:{tag}>.*?</a:{tag}>", f'<a:{tag}><a:srgbClr val="F7931E"/></a:{tag}>', xml, flags=_re.S)
    theme._blob = xml.encode("utf-8")
    out = C.PRESENTATION / "Dashboard_Walkthrough_Olumuyiwa_Olorunfemi.pptx"
    prs.save(out)
    print("saved", out)


if __name__ == "__main__":
    main()
