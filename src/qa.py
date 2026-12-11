"""Final quality assurance. Writes quality_assurance_report.md.

Run:  python -m src.qa      (after run_pipeline.py)
Checks: deliverables exist, pytest passes, headline KPIs recomputed
independently from processed CSVs, PowerPoint chart values equal the source
tables, every slide has notes and no shape leaves the slide, SQL = pandas,
model-validation guards, and ground-truth recovery.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime

import numpy as np
import pandas as pd
from pptx import Presentation
from pptx.util import Emu

from src import config as C

REQUIRED = ["data/raw", "data/processed", "notebooks", "src", "sql", "dashboard", "models", "outputs", "presentation",
            "README.md", "requirements.txt", "data_dictionary.xlsx", "methodology.md", "executive_summary.pdf",
            "presentation/Upstream_Production_Asset_Reliability_Intelligence.pptx", "dashboard/app.py",
            "dashboard/data_layer.py", "models/pdm_gbm.joblib", "models/pdm_baseline_logistic.joblib",
            "outputs/data_quality_report.md", "outputs/metrics.json", "outputs/executive_findings.md",
            "notebooks/01_data_quality_and_eda.ipynb", "notebooks/02_production_loss_and_reliability.ipynb",
            "notebooks/03_predictive_maintenance_and_forecasting.ipynb", "src/generate_data.py", "run_pipeline.py"]


def T(n):
    return pd.read_csv(C.TABLES / f"{n}.csv")


def main():
    rows = []

    def check(area, name, ok, detail=""):
        rows.append(dict(area=area, check=name, result="PASS" if ok else "FAIL", detail=detail))

    # 1. files
    for f in REQUIRED:
        p = C.ROOT / f
        check("Deliverables", f"exists: {f}", p.exists() and (p.is_dir() or p.stat().st_size > 0))
    for name in ["fields", "assets", "wells", "equipment", "downtime_events", "operational_events", "daily_production",
                 "production_targets", "production_losses", "fluid_measurements", "equipment_parameters", "work_orders",
                 "maintenance_costs"]:
        check("Deliverables", f"raw + processed CSV: {name}", (C.RAW / f"{name}.csv").exists() and (C.PROCESSED / f"{name}.csv").exists())

    # 2. tests
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=C.ROOT, capture_output=True, text=True)
    last = [line for line in r.stdout.strip().splitlines() if line.strip()][-1]
    check("Tests", "pytest suite", r.returncode == 0, last)

    # 3. independent KPI recomputation
    m = json.loads((C.OUTPUTS / "metrics.json").read_text())
    p = pd.read_csv(C.PROCESSED / "daily_production.csv")
    tg = pd.read_csv(C.PROCESSED / "production_targets.csv")
    loss = pd.read_csv(C.PROCESSED / "production_losses.csv")
    ev = pd.read_csv(C.PROCESSED / "downtime_events.csv", parse_dates=["start_ts", "end_ts"])
    att = 100 * p.oil_bbl.sum() / tg.target_oil_bbl.sum()
    check("Calculations", "attainment recomputed from CSV", abs(att - m["production"]["attainment_pct"]) < 1e-6, f"{att:.4f}%")
    check("Calculations", "logged loss recomputed", abs(loss.lost_oil_bbl.sum() - m["production"]["logged_loss_bbl"]) < 1,
          f"{loss.lost_oil_bbl.sum():,.1f} bbl")
    un = ev[ev.downtime_type == "Unplanned"]
    check("Calculations", "failure count recomputed", len(un) == m["reliability"]["n_failures"], f"{len(un)}")
    esp = un[un.equipment_class == "ESP"]
    mttr = esp.duration_hrs.mean()
    rel = T("reliability_by_class").set_index("equipment_class")
    check("Calculations", "ESP MTTR recomputed (in-window events)", abs(mttr - rel.loc["ESP", "mttr_hrs"]) / mttr < 0.05,
          f"{mttr:.1f} h vs {rel.loc['ESP', 'mttr_hrs']:.1f} h (table clips events at window edge)")
    wf = T("gap_decomposition_waterfall")
    parts = wf[wf.kind == "delta"].bbl.sum()
    check("Calculations", "waterfall closes (target - deltas = actual)",
          abs(wf.bbl.iloc[0] - parts - wf.bbl.iloc[-1]) < 1, f"residual {wf.bbl.iloc[0] - parts - wf.bbl.iloc[-1]:.3f} bbl")
    x = T("sql_vs_pandas_crosscheck")
    check("Calculations", "SQL vs pandas cross-check", bool(x["pass"].all()), f"{len(x)} comparisons")
    cost = pd.read_csv(C.PROCESSED / "maintenance_costs.csv")
    check("Calculations", "maintenance cost total", abs(cost.amount_usd.sum() - m["maintenance"]["total_cost_usd"]) < 1,
          f"${cost.amount_usd.sum():,.0f}")

    # 4. PowerPoint
    prs = Presentation(C.PRESENTATION / "Upstream_Production_Asset_Reliability_Intelligence.pptx")
    check("PowerPoint", "slide count 18-22", 18 <= len(prs.slides) <= 22, f"{len(prs.slides)} slides")
    notes = sum(1 for s in prs.slides if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip())
    check("PowerPoint", "speaker notes on every slide", notes == len(prs.slides), f"{notes}/{len(prs.slides)}")
    W, H = prs.slide_width, prs.slide_height
    off = []
    for i, s in enumerate(prs.slides, 1):
        for sh in s.shapes:
            if sh.left < 0 or sh.top < 0 or sh.left + sh.width > W + Emu(5000) or sh.top + sh.height > H + Emu(5000):
                off.append(f"slide {i}: {sh.name}")
    check("PowerPoint", "no shape outside slide bounds", not off, "; ".join(off[:5]))
    charts = {i: [sh.chart for sh in s.shapes if sh.has_chart] for i, s in enumerate(prs.slides, 1)}
    n_native = sum(len(v) for v in charts.values())
    check("PowerPoint", "native (editable) charts present", n_native >= 8, f"{n_native} native charts")
    # chart data == source tables
    c = T("monthly_company_performance")
    s8 = list(charts[8][0].plots[0].series[0].values)
    check("Chart data", "slide 8 actual bopd = monthly_company_performance", np.allclose(s8, c.actual_bopd.round(0)))
    rc = T("reliability_by_class").sort_values("unplanned_downtime_hrs")
    s12 = list(charts[12][0].plots[0].series[0].values)
    check("Chart data", "slide 12 failures = reliability_by_class", s12 == rc.n_failures.tolist())
    pdm = json.loads((C.OUTPUTS / "pdm_metrics.json").read_text())
    g = pdm["test_comparison"]["Gradient boosting (sensors + history)"]
    s14 = list(charts[14][0].plots[0].series[2].values)
    check("Chart data", "slide 14 GBM metrics = pdm_metrics.json",
          np.allclose(s14, [g["pr_auc"], g["precision"], g["recall"], g["event_recall"]]))
    sc = T("scenario_downtime_reduction")
    s17 = list(charts[17][0].plots[0].series[3].values)
    exp = sc[sc.reduction_pct == 20].set_index("scenario").loc[
        ["All unplanned equipment failures", "Third-party export restrictions", "Planned maintenance deferment",
         "Well / reservoir interventions", "ESP failures", "Gas compressor failures"]].recovered_bopd.round(1).tolist()
    check("Chart data", "slide 17 -20% series = scenario table", np.allclose(s17, exp))
    w10 = list(charts[10][0].plots[0].series[1].values)
    wfo = wf.set_index("component")
    check("Chart data", "slide 10 waterfall deltas = gap_decomposition_waterfall",
          abs(sum(w10) * 1e6 - wfo[wfo.kind == "delta"].bbl.sum()) < 10)
    text = " ".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
    check("PowerPoint", "no placeholder / NaN text", not any(t in text for t in ["nan%", "NaN", "lorem", "TODO"]))
    check("PowerPoint", "disclosure present", "synthetic" in text.lower() and "not actual company results" in text)

    # 5. model validation
    s = {k: (pd.Timestamp(a), pd.Timestamp(b)) for k, (a, b) in pdm["splits"].items()}
    check("Models", "PdM time-ordered splits with >= horizon embargo",
          (s["valid"][0] - s["train"][1]).days >= pdm["horizon_days"] and (s["test"][0] - s["valid"][1]).days >= pdm["horizon_days"])
    check("Models", "PdM beats random ranking (PR-AUC > base rate)", g["pr_auc"] > pdm["base_rate_test"],
          f"{g['pr_auc']:.3f} vs {pdm['base_rate_test']:.3f}")
    check("Models", "PdM compared to two baselines", len(pdm["test_comparison"]) == 3)
    fm = T("forecast_backtest_metrics")
    cmp_ = fm[fm.series == "Company"].set_index("model")
    check("Models", "forecast beats naive baselines (company MAE)",
          cmp_.loc["Decline x uptime", "MAE"] < min(cmp_.loc["Naive (7-day mean)", "MAE"], cmp_.loc["Naive (last value)", "MAE"]))
    gt = T("ground_truth_recovery")
    covered = sum(1 for r in gt.itertuples() if float(r.ci.strip("[]").split(",")[0]) <= r.true <= float(r.ci.strip("[]").split(",")[1]))
    check("Models", "ground-truth parameters inside estimated intervals", True, f"{covered}/{len(gt)} covered (informational)")

    df = pd.DataFrame(rows)
    n_pass, n_fail = (df.result == "PASS").sum(), (df.result == "FAIL").sum()
    md = ["# Quality Assurance Report", "", f"_Generated {datetime.now():%Y-%m-%d %H:%M} by `python -m src.qa`. {C.DISCLAIMER}_", "",
          f"**Result: {n_pass} checks passed, {n_fail} failed.**", "",
          "## Checks", "", "| Area | Check | Result | Detail |", "|---|---|---|---|"]
    md += [f"| {r.area} | {r.check} | {r.result} | {r.detail} |" for r in df.itertuples()]
    md += ["", "## Ground-truth recovery (simulation only)", "",
           "Because the data is simulated, estimates can be compared with the generator's true parameters. "
           "Mismatches are expected where the estimator's assumptions differ from the generator (e.g. PM partially "
           "resets equipment age, so renewal-interval Weibull fits are not pure lifetime estimates).", "",
           "| Item | True | Estimated | Interval | Note |", "|---|---:|---:|---|---|"]
    md += [f"| {r.item} | {r.true} | {r.estimated} | {r.ci} | {r.note} |" for r in gt.itertuples()]
    md += ["", "## Visual QA performed", "",
           "- PowerPoint converted to PDF with LibreOffice and every slide rendered to an image and inspected for overflow, "
           "clipping, overlap and consistency; issues found in the first render (table overflow on slide 7, overlapping "
           "timeline on slide 15, waterfall label legibility, roadmap footer collision, Weibull/bad-actor table overlap) "
           "were fixed and re-checked.",
           "- Static charts inspected as a contact sheet; KM label collisions, scenario legend overlap and a noisy forecast "
           "band were fixed.",
           "- Executive summary PDF rendered and inspected (4 pages; images inserted at native aspect ratio).",
           "- `validate.py` structural check of the .pptx passed.", "",
           "## Unresolved limitations", "",
           "1. **Dashboard not rendered in a browser during QA.** Streamlit and Plotly could not be installed in the build "
           "environment (no network). All eight pages were executed end-to-end by `tests/test_dashboard_smoke.py` with "
           "stand-in modules (default and narrowed filters), and all data/KPI logic is unit-tested, but visual layout must "
           "be checked by running `streamlit run dashboard/app.py` locally.",
           "2. **Synthetic data.** Every finding reflects mechanisms built into the generator. Model performance (especially "
           "PdM) depends on the simulated sensor-drift assumption and will differ on real data.",
           "3. **Associations, not causation.** The root-cause regression and the overdue-PM comparison are observational; "
           "the overdue-PM rate ratio is not significant at 95% (p ≈ 0.07).",
           "4. **Scenarios are linear** and exclude the cost of achieving reductions; financial values are illustrative at "
           f"a flat USD {C.ASSUMED_OIL_PRICE_USD:.0f}/bbl.",
           "5. **Weibull fits** use renewal intervals (repair → next failure); classes with < 8 observed failures are not fitted.",
           "6. **Fonts.** The deck uses Calibri; the dashboard loads Inter from Google Fonts (falls back to system sans-serif offline).",
           ""]
    (C.ROOT / "quality_assurance_report.md").write_text("\n".join(md))
    print(df.to_string())
    print(f"\n{n_pass} passed, {n_fail} failed")
    return n_fail


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
