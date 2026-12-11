"""Report layer for the Power BI project (legacy report.json format used by PBIP):
base + custom theme, and 8 pages of visuals bound to the semantic model.
Run after src.build_pbip:  python -m src.build_pbip_report
"""
import json
import shutil
import uuid

from src import config as C

RP = C.ROOT / "powerbi" / "UpstreamIQ.Report"
AUTHOR = "Olumuyiwa Ayomide Olorunfemi"
OR, BLK, CARD, GREY = "#F7931E", "#151515", "#F6F6F7", "#7C818B"
W, H = 1280, 720


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def color(c):
    return {"solid": {"color": lit(f"'{c}'")}}


def col(t, c):
    return ("col", t, c)


def mea(t, m):
    return ("mea", t, m)


def agg(t, c, fn):
    return ("agg", t, c, fn)


class Q:
    """Build prototypeQuery + projections."""
    def __init__(self):
        self.src, self.sel, self.proj = {}, [], {}

    def alias(self, t):
        if t not in self.src:
            self.src[t] = f"t{len(self.src)}"
        return self.src[t]

    def add(self, role, f, active=False):
        kind, t = f[0], f[1]
        s = {"SourceRef": {"Source": self.alias(t)}}
        if kind == "col":
            ref = f"{t}.{f[2]}"
            item = {"Column": {"Expression": s, "Property": f[2]}, "Name": ref, "NativeReferenceName": f[2]}
        elif kind == "mea":
            ref = f"{t}.{f[2]}"
            item = {"Measure": {"Expression": s, "Property": f[2]}, "Name": ref, "NativeReferenceName": f[2]}
        else:
            fn = {"sum": 0, "avg": 1, "min": 3, "max": 4}[f[3]]
            ref = f"{f[3].capitalize()}({t}.{f[2]})"
            item = {"Aggregation": {"Expression": {"Column": {"Expression": s, "Property": f[2]}}, "Function": fn},
                    "Name": ref, "NativeReferenceName": f[2]}
        if ref not in [x["Name"] for x in self.sel]:
            self.sel.append(item)
        p = {"queryRef": ref}
        if active:
            p["active"] = True
        self.proj.setdefault(role, []).append(p)
        return self

    def query(self):
        return {"Version": 2, "From": [{"Name": a, "Entity": t, "Type": 0} for t, a in self.src.items()], "Select": self.sel}


Z = [0]


def container(x, y, w, h, single):
    Z[0] += 1
    name = uuid.uuid4().hex[:20]
    cfg = {"name": name, "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": Z[0], "width": w, "height": h, "tabOrder": Z[0]}}],
           "singleVisual": single}
    return {"x": x, "y": y, "z": Z[0], "width": w, "height": h, "config": json.dumps(cfg), "filters": "[]"}


def vc(title=None, bg=CARD, title_color=BLK):
    o = {"background": [{"properties": {"show": lit("true"), "color": color(bg), "transparency": lit("0D")}}],
         "border": [{"properties": {"show": lit("false")}}],
         "visualHeader": [{"properties": {"show": lit("false")}}]}
    if title:
        o["title"] = [{"properties": {"show": lit("true"), "text": lit("'" + title.replace("'", "''") + "'"),
                                      "fontColor": color(title_color), "fontSize": lit("12D"), "bold": lit("true")}}]
    else:
        o["title"] = [{"properties": {"show": lit("false")}}]
    return o


def visual(vtype, roles, title=None, bg=CARD, objects=None, title_color=BLK):
    q = Q()
    for role, fields in roles.items():
        for i, f in enumerate(fields):
            q.add(role, f, active=(role in ("Category", "Rows") and i == 0))
    sv = {"visualType": vtype, "projections": q.proj, "prototypeQuery": q.query(), "drillFilterOtherVisuals": True,
          "vcObjects": vc(title, bg, title_color)}
    if objects:
        sv["objects"] = objects
    return sv


def textbox(runs, bg=None):
    paras = [{"textRuns": [{"value": t, "textStyle": {"fontWeight": "bold" if b else "normal", "fontSize": f"{s}pt",
                                                       "color": c}} for t, s, b, c in line]} for line in runs]
    sv = {"visualType": "textbox", "drillFilterOtherVisuals": True, "objects": {"general": [{"properties": {"paragraphs": paras}}]},
          "vcObjects": {"background": [{"properties": {"show": lit("true" if bg else "false"), **({"color": color(bg), "transparency": lit("0D")} if bg else {})}}]}}
    return sv


def slicer(field, title):
    return visual("slicer", {"Values": [field]}, title, bg="#FFFFFF",
                  objects={"data": [{"properties": {"mode": lit("'Dropdown'")}}], "header": [{"properties": {"show": lit("false")}}]})


def card(measure_or_agg, title, hero=False):
    o = {"labels": [{"properties": {"color": color("#FFFFFF" if hero else BLK), "fontSize": lit("26D")}}],
         "categoryLabels": [{"properties": {"show": lit("false")}}]}
    return visual("card", {"Values": [measure_or_agg]}, title, bg=BLK if hero else CARD, objects=o,
                  title_color="#FFFFFF" if hero else GREY)


def colors_for(n):
    return [OR, BLK, "#FBBF24", "#BDBEC3", "#FFD9A8", "#B85F00"][:n]


M_ = "_Measures"
PAGES = []


def page(title, question, visuals):
    vcs = [container(16, 8, 820, 40, textbox([[(title, 22, True, BLK)]])),
           container(16, 46, 860, 30, textbox([[(f"{question}   ·   Author: {AUTHOR}", 10, False, GREY)]])),
           container(900, 10, 176, 60, slicer(col("fields", "field_name"), "Field")),
           container(1088, 10, 176, 60, slicer(col("DimDate", "Year Label"), "Period"))]
    vcs += [container(*pos, sv) for pos, sv in visuals]
    vcs.append(container(16, 694, 1248, 22, textbox([[("Synthetic data (seed 42) · independent portfolio project · not actual company results", 8, False, GREY)]])))
    PAGES.append((title, vcs))


def cards4(items):
    return [((16 + i * 316, 84, 304, 108), card(m, t, hero=(i == 0))) for i, (m, t) in enumerate(items)]


def build():
    Z[0] = 0
    PAGES.clear()
    lc_obj = lambda n: {"dataPoint": [{"properties": {"fill": color(c)}, "selector": {"metadata": None}} for c in []]}  # noqa
    page("Executive Overview", "Are we delivering the plan, and what is holding production back?",
         cards4([(mea(M_, "Attainment %"), "Production attainment"), (mea(M_, "Avg Oil Rate (bopd)"), "Average oil rate (bopd)"),
                 (mea(M_, "Logged Loss (bbl)"), "Logged production loss (bbl)"), (mea(M_, "Water Cut %"), "Water cut")]) + [
             ((16, 204, 820, 296), visual("lineChart", {"Category": [col("DimDate", "Month")],
                                                        "Y": [mea(M_, "Avg Oil Rate (bopd)"), mea(M_, "Target Rate (bopd)")]},
                                          "Monthly oil rate vs business-plan target (bopd)")),
             ((848, 204, 416, 296), visual("donutChart", {"Category": [col("production_losses", "loss_category")],
                                                          "Y": [mea(M_, "Logged Loss (bbl)")]}, "Losses by category")),
             ((16, 512, 404, 176), visual("clusteredBarChart", {"Category": [col("production_losses", "loss_subcategory")],
                                                                "Y": [mea(M_, "Logged Loss (bbl)")]}, "Top loss drivers (bbl)")),
             ((432, 512, 404, 176), visual("tableEx", {"Values": [col("wells", "well_name"), col("wells", "lift_type"),
                                                                  mea(M_, "Attainment %")]}, "Well attainment", bg="#FFFFFF")),
             ((848, 512, 416, 176), visual("clusteredBarChart", {"Category": [col("fields", "field_name")],
                                                                 "Y": [mea(M_, "Attainment %")]}, "Attainment by field"))])
    page("Production Performance", "Which fields and wells deliver, and how is the reservoir behaving?",
         cards4([(mea(M_, "Oil Actual (bbl)"), "Oil produced (bbl)"), (mea(M_, "Production Efficiency %"), "Production efficiency"),
                 (mea(M_, "Gap to Target (bbl)"), "Gap to target (bbl)"), (mea(M_, "Total boe"), "Total boe")]) + [
             ((16, 204, 760, 250), visual("columnChart", {"Category": [col("DimDate", "Month")], "Series": [col("fields", "field_name")],
                                                          "Y": [mea(M_, "Avg Oil Rate (bopd)")]}, "Oil rate by field (bopd, stacked)")),
             ((788, 204, 476, 250), visual("scatterChart", {"Category": [col("wells", "well_name")], "X": [mea(M_, "Water Cut %")],
                                                            "Y": [mea(M_, "Avg Oil Rate (bopd)")], "Size": [mea(M_, "Oil Actual (bbl)")]},
                                           "Well productivity vs water cut")),
             ((16, 466, 760, 222), visual("pivotTable", {"Rows": [col("wells", "well_name")], "Columns": [col("DimDate", "Month")],
                                                         "Values": [mea(M_, "Attainment %")]}, "Attainment heatmap: well × month", bg="#FFFFFF")),
             ((788, 466, 476, 222), visual("tableEx", {"Values": [col("wells", "well_name"), mea(M_, "Oil Actual (bbl)"),
                                                                  mea(M_, "Attainment %"), mea(M_, "Logged Loss (bbl)")]},
                                           "Well scorecard", bg="#FFFFFF"))])
    page("Loss Intelligence", "Which fields, wells, equipment and events cost the most oil?",
         cards4([(mea(M_, "Gap to Target (bbl)"), "Gap to target (bbl)"), (mea(M_, "Logged Loss (bbl)"), "Logged losses (bbl)"),
                 (mea(M_, "Unexplained Gap (bbl)"), "Unexplained gap (bbl)"), (mea(M_, "Production Efficiency %"), "Production efficiency")]) + [
             ((16, 204, 620, 296), visual("clusteredBarChart", {"Category": [col("production_losses", "loss_subcategory")],
                                                                "Y": [mea(M_, "Logged Loss (bbl)")]}, "Pareto of loss drivers (bbl)")),
             ((648, 204, 616, 296), visual("clusteredBarChart", {"Category": [col("gap_decomposition_waterfall", "component")],
                                                                 "Y": [agg("gap_decomposition_waterfall", "bbl", "sum")]},
                                           "Target-to-actual bridge components (bbl, 24 months)")),
             ((16, 512, 1248, 176), visual("columnChart", {"Category": [col("DimDate", "Month")], "Series": [col("production_losses", "loss_category")],
                                                           "Y": [mea(M_, "Logged Loss (bbl)")]}, "Monthly logged loss by category (bbl)"))])
    page("Asset Reliability", "Which equipment fails most, takes longest to fix and keeps coming back?",
         cards4([(mea(M_, "Failures"), "Unplanned failures"), (mea(M_, "MTBF (days)"), "MTBF (days)"),
                 (mea(M_, "MTTR (h)"), "MTTR (hours)"), (mea(M_, "Availability %"), "Equipment availability")]) + [
             ((16, 204, 520, 296), visual("clusteredBarChart", {"Category": [col("equipment", "equipment_class")],
                                                                "Y": [mea(M_, "Failures")]}, "Failures by equipment class")),
             ((548, 204, 716, 296), visual("lineChart", {"Category": [col("kaplan_meier_by_class", "t")],
                                                         "Series": [col("kaplan_meier_by_class", "equipment_class")],
                                                         "Y": [agg("kaplan_meier_by_class", "survival", "avg")]},
                                           "Survival after repair (Kaplan-Meier)")),
             ((16, 512, 760, 176), visual("tableEx", {"Values": [col("reliability_by_class", "equipment_class"),
                                                                 agg("reliability_by_class", "n_failures", "sum"),
                                                                 agg("reliability_by_class", "mtbf_days", "avg"),
                                                                 agg("reliability_by_class", "mttr_hrs", "avg"),
                                                                 agg("reliability_by_class", "repeat_failure_rate_pct", "avg")]},
                                          "Reliability scorecard", bg="#FFFFFF")),
             ((788, 512, 476, 176), visual("tableEx", {"Values": [col("weibull_by_class", "equipment_class"),
                                                                  agg("weibull_by_class", "beta", "avg"), col("weibull_by_class", "pattern")]},
                                           "Failure pattern (Weibull)", bg="#FFFFFF"))])
    page("Predictive Maintenance", "Which equipment is most likely to fail in the next 14 days?",
         cards4([(agg("pdm_model_comparison", "pr_auc", "max"), "PR-AUC (best model)"),
                 (agg("pdm_model_comparison", "precision", "max"), "Alert precision (best model)"),
                 (agg("pdm_decile_lift", "lift_vs_base", "max"), "Top-decile lift (x)"),
                 (agg("pdm_risk_register", "failure_risk_14d", "max"), "Highest 14-day risk")]) + [
             ((16, 204, 760, 484), visual("tableEx", {"Values": [col("pdm_risk_register", "equipment_tag"),
                                                                 col("pdm_risk_register", "equipment_class"),
                                                                 col("pdm_risk_register", "asset_id"),
                                                                 agg("pdm_risk_register", "failure_risk_14d", "max"),
                                                                 col("pdm_risk_register", "risk_band")]},
                                          "Current risk register (14-day failure risk)", bg="#FFFFFF")),
             ((788, 204, 476, 236), visual("clusteredColumnChart", {"Category": [col("pdm_model_comparison", "model")],
                                                                    "Y": [agg("pdm_model_comparison", "pr_auc", "max"),
                                                                          agg("pdm_model_comparison", "precision", "max")]},
                                           "Model comparison (test window)")),
             ((788, 452, 476, 236), visual("clusteredColumnChart", {"Category": [col("pdm_decile_lift", "decile")],
                                                                    "Y": [agg("pdm_decile_lift", "failure_rate_pct", "max")]},
                                           "Failure rate by risk decile (%)"))])
    page("Maintenance Cost", "Where does maintenance money go, and is the backlog under control?",
         cards4([(mea(M_, "Maintenance Cost (USD)"), "Maintenance spend (USD)"), (mea(M_, "Cost per boe"), "Cost per boe"),
                 (mea(M_, "Corrective Share %"), "Reactive (corrective) share"), (mea(M_, "PM Compliance %"), "PM compliance")]) + [
             ((16, 204, 820, 296), visual("columnChart", {"Category": [col("DimDate", "Month")], "Series": [col("work_orders", "wo_type")],
                                                          "Y": [mea(M_, "Maintenance Cost (USD)")]}, "Monthly maintenance cost by work type")),
             ((848, 204, 416, 296), visual("clusteredBarChart", {"Category": [col("equipment", "equipment_class")],
                                                                 "Y": [mea(M_, "Maintenance Cost (USD)")]}, "Spend by equipment class")),
             ((16, 512, 1248, 176), visual("lineChart", {"Category": [col("DimDate", "Month")], "Y": [mea(M_, "Open Work Orders")]},
                                           "Maintenance backlog (open work orders at month end)"))])
    page("Forecasting", "What should we expect over the next 28 days, and how far can we trust it?",
         [((16, 84, 1248, 300), visual("lineChart", {"Category": [col("forecast_forward_28d", "date")],
                                                     "Series": [col("forecast_forward_28d", "series")],
                                                     "Y": [agg("forecast_forward_28d", "forecast", "sum")]},
                                       "28-day forecast by series (bopd, decline x uptime)")),
          ((16, 396, 620, 292), visual("lineChart", {"Category": [col("forecast_history", "date")],
                                                     "Series": [col("forecast_history", "series")],
                                                     "Y": [agg("forecast_history", "actual", "sum")]}, "Daily oil history (bopd)")),
          ((648, 396, 616, 292), visual("tableEx", {"Values": [col("forecast_backtest_metrics", "series"), col("forecast_backtest_metrics", "model"),
                                                               agg("forecast_backtest_metrics", "MAE", "avg"),
                                                               agg("forecast_backtest_metrics", "MAPE", "avg"),
                                                               agg("forecast_backtest_metrics", "MAE_skill_vs_naive7_pct", "avg")]},
                                        "Backtest metrics", bg="#FFFFFF"))])
    page("Scenario Modelling", "How much oil could we recover by reducing selected downtime?",
         [((16, 84, 304, 108), slicer(col("Reduction %", "Reduction %"), "Downtime reduction")),
          ((332, 84, 304, 108), card(mea(M_, "Recovered (bopd)"), "Oil recovered (bopd)", hero=True)),
          ((648, 84, 304, 108), card(mea(M_, "Recovered Oil (bbl)"), "Recovered oil (bbl)")),
          ((960, 84, 304, 108), card(mea(M_, "Illustrative Value (USD)"), "Illustrative value at $65/bbl")),
          ((16, 204, 620, 484), visual("clusteredBarChart", {"Category": [col("production_losses", "loss_category")],
                                                             "Y": [mea(M_, "Recovered (bopd)")]}, "Recovered oil by lever (bopd)")),
          ((648, 204, 616, 484), visual("clusteredColumnChart", {"Category": [col("scenario_downtime_reduction", "scenario")],
                                                                 "Series": [col("scenario_downtime_reduction", "reduction_pct")],
                                                                 "Y": [agg("scenario_downtime_reduction", "recovered_bopd", "sum")]},
                                        "Standard scenarios: recovered bopd at -5/-10/-15/-20%"))])


def main():
    build()
    theme = json.loads((C.ROOT / "powerbi" / "Upstream_Theme.json").read_text())
    if RP.exists():
        shutil.rmtree(RP)
    (RP / "StaticResources" / "SharedResources" / "BaseThemes").mkdir(parents=True)
    (RP / "StaticResources" / "RegisteredResources").mkdir(parents=True)
    base = dict(theme, name="CY24SU10")
    (RP / "StaticResources" / "SharedResources" / "BaseThemes" / "CY24SU10.json").write_text(json.dumps(base, indent=2))
    (RP / "StaticResources" / "RegisteredResources" / "Upstream_Theme.json").write_text(json.dumps(theme, indent=2))
    (RP / "definition.pbir").write_text(json.dumps({"version": "1.0", "datasetReference": {
        "byPath": {"path": "../UpstreamIQ.SemanticModel"}, "byConnection": None}}, indent=2))
    sections = [{"name": f"ReportSection{i:02d}", "displayName": t, "displayOption": 1, "width": W, "height": H,
                 "config": json.dumps({"objects": {"background": [{"properties": {"color": color("#FFFFFF"), "transparency": lit("0D")}}],
                                                   "outspace": [{"properties": {"color": color("#0E0E0F")}}]}}),
                 "filters": "[]", "ordinal": i, "visualContainers": v} for i, (t, v) in enumerate(PAGES)]
    cfg = {"version": "5.61", "themeCollection": {"baseTheme": {"name": "CY24SU10", "version": "5.61", "type": 2},
                                                  "customTheme": {"name": "Upstream_Theme.json", "version": "5.61", "type": 1}},
           "activeSectionIndex": 0, "defaultDrillFilterOtherVisuals": True,
           "settings": {"useNewFilterPaneExperience": True, "allowChangeFilterTypes": True, "useStylableVisualContainerHeader": True,
                        "exportDataMode": 1, "useEnhancedTooltips": True}}
    report = {"config": json.dumps(cfg), "layoutOptimization": 0,
              "resourcePackages": [
                  {"resourcePackage": {"name": "SharedResources", "type": 2, "disabled": False,
                                       "items": [{"type": 202, "path": "BaseThemes/CY24SU10.json", "name": "CY24SU10"}]}},
                  {"resourcePackage": {"name": "RegisteredResources", "type": 1, "disabled": False,
                                       "items": [{"type": 201, "path": "Upstream_Theme.json", "name": "Upstream_Theme.json"}]}}],
              "sections": sections}
    (RP / "report.json").write_text(json.dumps(report, indent=2))
    print("report:", len(sections), "pages,", sum(len(v) for _, v in PAGES), "visuals")


if __name__ == "__main__":
    main()
