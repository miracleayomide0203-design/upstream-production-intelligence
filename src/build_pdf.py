"""Executive summary PDF (ReportLab) + traceable findings register.

Run:  python -m src.build_pdf
Every finding cites the output file it is computed from. The same register is
written to outputs/executive_findings.json and outputs/executive_findings.md.
"""
from __future__ import annotations

import json

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from src import config as C


def img(name, width):
    """Image at its native aspect ratio (never stretched)."""
    from PIL import Image as PILImage
    p = C.CHARTS / f"{name}.png"
    im = PILImage.open(p)
    return Image(str(p), width=width, height=width * im.height / im.width)


def T(n):
    return pd.read_csv(C.TABLES / f"{n}.csv")


def k(v):
    return f"{v / 1e6:.2f}M" if abs(v) >= 1e6 else f"{v / 1e3:,.0f}k"


def build_findings():
    M = json.loads((C.OUTPUTS / "metrics.json").read_text())
    PDM = json.loads((C.OUTPUTS / "pdm_metrics.json").read_text())
    FC = json.loads((C.OUTPUTS / "forecast_metrics.json").read_text())
    P, L, R, PM, MN = M["production"], M["losses"], M["reliability"], M["pm"], M["maintenance"]
    gm = T("gap_decomposition_monthly")
    gm["Y"] = gm.month.ge("2025-12")
    yr = gm.groupby("Y")[["target_oil_bbl", "actual_oil_bbl", "logged_loss_bbl", "plan_variance_bbl", "unlogged_bbl"]].sum()
    y1, y2 = yr.loc[False], yr.loc[True]
    wf = {r["component"]: r for r in L["waterfall"]}
    rel = T("reliability_by_class").set_index("equipment_class")
    gc, esp = rel.loc["Gas Compressor"], rel.loc["ESP"]
    yoy = T("loss_yoy_by_driver").set_index("driver")
    sc = T("scenario_downtime_reduction")
    gbm = PDM["test_comparison"]["Gradient boosting (sensors + history)"]
    rule = PDM["test_comparison"]["Baseline A: sensor alarm rule"]
    lift = T("pdm_decile_lift")
    fct = T("forecast_backtest_metrics")
    fdec = fct[(fct.series == "Company") & (fct.model == "Decline x uptime")].iloc[0]
    wb = T("weibull_by_class").dropna(subset=["beta"])
    wear = wb[wb.beta_p05 > 1].equipment_class.tolist()
    bad = T("bad_actor_equipment")
    top5 = L["top_drivers"][:5]
    ops = [
        (f"Attainment fell from {P['attainment_y1_pct']:.1f}% (Y1) to {P['attainment_y2_pct']:.1f}% (Y2); average oil rate fell "
         f"from {P['avg_bopd_y1']:,.0f} to {P['avg_bopd_y2']:,.0f} bopd.", "outputs/metrics.json → production"),
        (f"In Y2 the business plan exceeded well-test potential by {k(y2.plan_variance_bbl)} bbl "
         f"({100 * y2.plan_variance_bbl / (y2.target_oil_bbl - y2.actual_oil_bbl):.0f}% of the Y2 gap); in Y1 potential beat plan "
         f"by {k(-y1.plan_variance_bbl)} bbl.", "outputs/tables/gap_decomposition_monthly.csv"),
        (f"{wf['Unlogged loss & allocation variance']['share_of_gap_pct']:.0f}% of the 24-month gap "
         f"({k(wf['Unlogged loss & allocation variance']['bbl'])} bbl) is not explained by any loss record.",
         "outputs/tables/gap_decomposition_waterfall.csv"),
        (f"Non-equipment events (export restrictions, interventions, weather) account for "
         f"{100 * (L['by_category']['Third-Party Export Restriction'] + L['by_category']['Well / Reservoir Intervention'] + L['by_category']['Weather / Flooding']) / P['logged_loss_bbl']:.0f}% "
         f"of logged loss; unplanned equipment failure {100 * L['by_category']['Unplanned Equipment Failure'] / P['logged_loss_bbl']:.0f}%.",
         "outputs/tables/loss_by_category.csv"),
        (f"Water cut rose from {P['water_cut_start_pct']:.0f}% to {P['water_cut_end_pct']:.0f}%; failure frequency did not rise "
         f"significantly (Y2/Y1 rate ratio {R['failure_trend']['rate_ratio']:.2f}, 95% CI {R['failure_trend']['rr_ci_low']:.2f}–"
         f"{R['failure_trend']['rr_ci_high']:.2f}).", "outputs/metrics.json → production, reliability.failure_trend"),
    ]
    losses = [(f"{d['driver'].replace('Planned: Planned Turnaround', 'Planned turnaround')}: {k(d['lost_oil_bbl'])} bbl ({d['share_pct']:.1f}% of logged loss)",
               "outputs/tables/loss_pareto_by_driver.csv") for d in top5]
    reli = [
        (f"Gas compressors: {int(gc.n_failures)} failures, MTBF {gc.mtbf_days:.0f} days, {gc.repeat_failure_rate_pct:.0f}% "
         "repeat within 90 days (Weibull β > 1: wear-out).", "outputs/tables/reliability_by_class.csv; weibull_by_class.csv"),
        (f"ESPs: MTTR {esp.mttr_hrs:.0f} h (rig-dependent); ESP loss up {yoy.loc['ESP failure', 'change_pct']:.0f}% in Y2; "
         f"{MN['esp_cost_share_pct']:.0f}% of maintenance spend.", "reliability_by_class.csv; loss_yoy_by_driver.csv; metrics.json"),
        (f"{len(bad)} bad-actor units ({R['bad_actor_share_of_fleet_pct']:.0f}% of fleet) caused "
         f"{R['bad_actor_failure_share_pct']:.0f}% of failures; worst: {bad.iloc[0].equipment_tag} ({int(bad.iloc[0].n_failures)} failures).",
         "outputs/tables/bad_actor_equipment.csv"),
    ]
    mnt = [
        (f"PM compliance fell from {PM['pm_compliance_pct']['Y1']:.0f}% to {PM['pm_compliance_pct']['Y2']:.0f}%; backlog grew from "
         f"{MN['backlog_start']['open_wos']:.0f} to {MN['backlog_end']['open_wos']:.0f} WOs "
         f"({MN['backlog_end']['backlog_crew_weeks']:.0f} crew-weeks; {MN['backlog_end']['open_over_30d']:.0f} older than 30 days).",
         "outputs/metrics.json → pm, maintenance; backlog_weekly.csv"),
        (f"{MN['corrective_share_pct']:.0f}% of spend is corrective and only {MN['preventive_share_pct']:.0f}% preventive; "
         f"wear-out classes where time-based PM is justified: {', '.join(wear)}.",
         "outputs/metrics.json → maintenance; weibull_by_class.csv"),
        (f"A 14-day risk model ranks inspections: alerts {gbm['precision']:.0%} precise (rule {rule['precision']:.0%}), PR-AUC "
         f"{gbm['pr_auc']:.2f} vs {rule['pr_auc']:.2f}; top decile {lift.lift_vs_base.iloc[-1]:.1f}× base failure rate.",
         "outputs/pdm_metrics.json; pdm_decile_lift.csv"),
    ]
    combo = sc[(sc.reduction_pct == 20) & sc.scenario.isin(["All unplanned equipment failures", "Third-party export restrictions",
                                                             "Planned maintenance deferment", "Well / reservoir interventions"])]
    recs = [
        dict(title="Re-base the plan and close the loss-accounting gap",
             problem="Targets are not credible in Y2 and part of the shortfall is invisible.",
             evidence=f"Y2 plan exceeded well-test potential by {k(y2.plan_variance_bbl)} bbl; "
                      f"{wf['Unlogged loss & allocation variance']['share_of_gap_pct']:.0f}% of the gap has no loss record.",
             action="Re-forecast targets from well-test decline; capture all trips automatically from SCADA; reconcile monthly.",
             impact="More credible targets and a measurable loss base; unlogged share driven below 5% of the gap.",
             kpi="Unexplained-gap share; plan vs test-potential variance.",
             limits="Well-test rates carry ±4% noise in this simulation; SCADA auto-capture is assumed feasible."),
        dict(title="Targeted reliability programme for gas compressors, ESPs and bad actors",
             problem="Frequent compressor repeats and long ESP outages drive equipment-related loss.",
             evidence=f"Compressor MTBF {gc.mtbf_days:.0f} d, {gc.repeat_failure_rate_pct:.0f}% repeat; ESP MTTR {esp.mttr_hrs:.0f} h; "
                      f"{len(bad)} bad actors = {R['bad_actor_failure_share_pct']:.0f}% of failures.",
             action="Formal RCA on repeat failures; ESP spares and rig call-off contract; fix-or-replace review of bad actors.",
             impact=f"A 20% reduction in equipment-failure loss ≈ "
                    f"{sc[(sc.reduction_pct == 20) & (sc.scenario == 'All unplanned equipment failures')].recovered_bopd.iloc[0]:.0f} bopd "
                    "(linear scenario).",
             kpi="Compressor MTBF; ESP MTTR; repeat-failure rate.",
             limits="Scenario is linear and excludes programme cost; reliability parameters come from simulated data."),
        dict(title="Restore maintenance discipline with risk-based scheduling",
             problem="Maintenance is mostly reactive; PM slips and backlog is growing.",
             evidence=f"PM compliance {PM['pm_compliance_pct']['Y1']:.0f}% → {PM['pm_compliance_pct']['Y2']:.0f}%; backlog "
                      f"{MN['backlog_start']['open_wos']:.0f} → {MN['backlog_end']['open_wos']:.0f} WOs; "
                      f"{MN['corrective_share_pct']:.0f}% corrective spend.",
             action="Protect PM on wear-out classes; use the risk register to rank weekly inspections; clear WOs older than 30 days.",
             impact="Fewer failures on wear-out equipment and earlier intervention on degrading units.",
             kpi="PM compliance; backlog crew-weeks; corrective cost share.",
             limits=f"Overdue-PM vs failure association is positive but not significant (RR {PM['rate_ratio']:.2f}, "
                    f"p = {PM['p_value']:.2f}); model event recall equals a simple rule ({gbm['events_caught']}/{gbm['events_total']})."),
    ]
    scen = sc[sc.scenario.isin(["All unplanned equipment failures", "Third-party export restrictions", "Planned maintenance deferment",
                                "Well / reservoir interventions", "ESP failures", "Gas compressor failures"])]
    out = dict(operational_findings=ops, loss_contributors=losses, reliability_concerns=reli, maintenance_opportunities=mnt,
               recommendations=recs, combined_20pct=dict(bopd=float(combo.recovered_bopd.sum()),
                                                         attainment_pts=float(combo.attainment_uplift_pts.sum()),
                                                         gross_value_usd=float(combo.illustrative_gross_value_usd.sum())),
               forecast=dict(mae=float(fdec.MAE), skill_pct=float(fdec.MAE_skill_vs_naive7_pct), next_28d_bopd=FC["company_next_28d_bopd"]))
    (C.OUTPUTS / "executive_findings.json").write_text(json.dumps(out, indent=2, default=str))
    md = ["# Executive findings register", "", f"_{C.DISCLAIMER}_", ""]
    for key, title in [("operational_findings", "Five major operational findings"), ("loss_contributors", "Five production-loss contributors"),
                       ("reliability_concerns", "Three asset reliability concerns"), ("maintenance_opportunities", "Three maintenance improvement opportunities")]:
        md += [f"## {title}", ""] + [f"{i}. {t}  \n   _Source: {s}_" for i, (t, s) in enumerate(out[key], 1)] + [""]
    md += ["## Three management recommendations", ""]
    for i, r in enumerate(recs, 1):
        md += [f"### {i}. {r['title']}", ""] + [f"- **{f.capitalize()}:** {r[f]}" for f in
                                                ("problem", "evidence", "action", "impact", "kpi", "limits")] + [""]
    md += ["## Quantified scenario outcomes (trailing 12 months)", "", "| Scenario | −5% | −10% | −15% | −20% |", "|---|---:|---:|---:|---:|"]
    for name, g in scen.groupby("scenario", sort=False):
        md.append(f"| {name} | " + " | ".join(f"{v:.0f} bopd" for v in g.sort_values("reduction_pct").recovered_bopd) + " |")
    md += ["", f"Illustrative value uses a flat USD {C.ASSUMED_OIL_PRICE_USD:.0f}/bbl: value = recovered bbl × price. "
           "No opex, royalty, tax, working interest or cost of achieving the reduction is included."]
    (C.OUTPUTS / "executive_findings.md").write_text("\n".join(md))
    return out, scen, M


def main():
    F, scen, M = build_findings()
    ss = getSampleStyleSheet()
    navy, teal, ink2 = colors.HexColor(C.NAVY), colors.HexColor(C.TEAL), colors.HexColor(C.INK_2)
    H1 = ParagraphStyle("H1", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=navy, alignment=TA_LEFT, spaceAfter=4)
    H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=navy, spaceBefore=10, spaceAfter=5)
    H3 = ParagraphStyle("H3", parent=ss["Heading3"], fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=teal, spaceBefore=6, spaceAfter=3)
    B = ParagraphStyle("B", parent=ss["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13)
    S = ParagraphStyle("S", parent=B, fontSize=7.8, leading=10, textColor=ink2)
    story = [Paragraph("Upstream Production &amp; Asset Reliability Intelligence Platform", H1),
             Paragraph("Executive summary · portfolio project", ParagraphStyle("st", parent=B, fontSize=11, textColor=teal)),
             Spacer(1, 4), Paragraph(C.DISCLAIMER + " Statistical results are associations, not proof of causation.", S), Spacer(1, 8)]
    P = M["production"]
    kp = [[f"{P['attainment_pct']:.1f}%", f"{k(P['gap_bbl'])} bbl", f"{M['reliability']['n_failures']}", f"${M['maintenance']['total_cost_usd'] / 1e6:.1f}M"],
          ["attainment (24 months)", "gap to plan", "unplanned failures", "maintenance spend"]]
    t = Table(kp, colWidths=[44 * mm] * 4)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 16), ("TEXTCOLOR", (0, 0), (-1, 0), navy),
                           ("FONT", (0, 1), (-1, 1), "Helvetica", 8), ("TEXTCOLOR", (0, 1), (-1, 1), ink2),
                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(C.CANVAS)), ("TOPPADDING", (0, 0), (-1, 0), 8),
                           ("BOTTOMPADDING", (0, 1), (-1, 1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    story += [t, Spacer(1, 8), img("actual_vs_target", 170 * mm)]

    def numbered(title, items):
        out = [Paragraph(title, H2)]
        for i, (txt, src) in enumerate(items, 1):
            out.append(Paragraph(f"<b>{i}.</b> {txt}", B))
            out.append(Paragraph(f"Source: {src}", S))
            out.append(Spacer(1, 3))
        return out
    story += numbered("Five major operational findings", F["operational_findings"])
    story += [PageBreak(), img("gap_waterfall", 140 * mm)]
    story += numbered("Five major production-loss contributors", F["loss_contributors"])
    story += numbered("Three asset reliability concerns", F["reliability_concerns"])
    story += numbered("Three maintenance improvement opportunities", F["maintenance_opportunities"])
    story += [Spacer(1, 6), Paragraph("Three management recommendations", H2)]
    for i, r in enumerate(F["recommendations"], 1):
        rows = [[Paragraph(f"<b>{lab}</b>", B), Paragraph(r[key], B)] for lab, key in
                [("Problem", "problem"), ("Evidence", "evidence"), ("Action", "action"), ("Expected impact", "impact"),
                 ("KPI to monitor", "kpi"), ("Assumptions &amp; limits", "limits")]]
        tt = Table(rows, colWidths=[34 * mm, 136 * mm])
        tt.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.HexColor(C.GRID)),
                                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAF6F7"))]))
        story.append(KeepTogether([Paragraph(f"{i}. {r['title']}", H3), tt, Spacer(1, 6)]))
    story += [PageBreak(), Paragraph("Quantified scenario outcomes", H2),
              Paragraph("Recovered oil if logged loss in each category is reduced (basis: Dec 2025 – Nov 2026). Recovered = "
                        "baseline loss × reduction. Linear, no interactions; cost of achieving the reduction is not modelled.", B),
              Spacer(1, 4)]
    rows = [["Scenario", "Baseline loss (bbl/yr)", "−5%", "−10%", "−15%", "−20%"]]
    for name, g in scen.groupby("scenario", sort=False):
        g = g.sort_values("reduction_pct")
        rows.append([name, f"{g.baseline_loss_bbl_12m.iloc[0]:,.0f}"] + [f"{v:.0f} bopd" for v in g.recovered_bopd])
    st = Table(rows, colWidths=[52 * mm, 34 * mm, 21 * mm, 21 * mm, 21 * mm, 21 * mm])
    st.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
                            ("BACKGROUND", (0, 0), (-1, 0), navy), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(C.CANVAS)])]))
    c = F["combined_20pct"]
    story += [st, Spacer(1, 6),
              Paragraph(f"Combined −20% on equipment, export, planned-maintenance and intervention loss: <b>{c['bopd']:.0f} bopd</b>, "
                        f"+{c['attainment_pts']:.2f} attainment points. Illustrative gross value at an assumed USD "
                        f"{C.ASSUMED_OIL_PRICE_USD:.0f}/bbl: USD {c['gross_value_usd'] / 1e6:.2f}M per year (= bbl × price; before opex, "
                        "royalty, tax, working interest and programme cost). This is not a savings estimate.", B),
              Spacer(1, 6), img("scenario", 165 * mm),
              Paragraph("Models", H2),
              Paragraph(f"Production forecast (decline × uptime): company 28-day MAE {F['forecast']['mae']:,.0f} bopd, "
                        f"{F['forecast']['skill_pct']:.0f}% better than a 7-day naive baseline in a 27-origin rolling backtest. "
                        "Predictive maintenance: time-split validation with 14-day embargo; see methodology.md for full metrics.", B),
              Spacer(1, 8), Paragraph(C.DISCLAIMER, S)]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(ink2)
        canvas.drawString(20 * mm, 10 * mm, "Simulated data · independent portfolio project · not actual company results")
        canvas.drawRightString(190 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()
    doc = SimpleDocTemplate(str(C.ROOT / "executive_summary.pdf"), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm, title="Executive summary - Upstream Intelligence (synthetic)")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print("written executive_summary.pdf")


if __name__ == "__main__":
    main()
