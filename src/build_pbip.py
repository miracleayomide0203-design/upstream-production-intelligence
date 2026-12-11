"""Generate a Power BI Project (.pbip): semantic model (TMSL model.bim) with
Power Query CSV imports, star-schema relationships, a DAX date table and
measures, plus a report with the 8 dashboard pages.

Run:  python -m src.build_pbip
Open powerbi/UpstreamIQ.pbip in Power BI Desktop and click Refresh (data is embedded;
no file paths needed), then
File > Save as .pbix.
"""
import base64
import json
import shutil
import zlib

import pandas as pd

from src import config as C

OUT = C.ROOT / "powerbi"
NAME = "UpstreamIQ"
TABLES = {  # name: (relative path, date columns)
    "fields": ("data\\processed\\fields.csv", []), "assets": ("data\\processed\\assets.csv", []),
    "wells": ("data\\processed\\wells.csv", ["completion_date"]),
    "equipment": ("data\\processed\\equipment.csv", ["install_date"]),
    "daily_production": ("data\\processed\\daily_production.csv", ["date"]),
    "production_targets": ("data\\processed\\production_targets.csv", []),
    "production_losses": ("data\\processed\\production_losses.csv", ["date"]),
    "downtime_events": ("data\\processed\\downtime_events.csv", ["start_ts", "end_ts"]),
    "operational_events": ("data\\processed\\operational_events.csv", ["start_ts", "end_ts"]),
    "work_orders": ("data\\processed\\work_orders.csv", ["created_ts", "scheduled_date", "actual_start_ts", "actual_finish_ts", "cancelled_ts"]),
    "maintenance_costs": ("data\\processed\\maintenance_costs.csv", ["cost_date"]),
    "fluid_measurements": ("data\\processed\\fluid_measurements.csv", ["test_date"]),
    "pdm_risk_register": ("outputs\\tables\\pdm_risk_register.csv", []),
    "pdm_model_comparison": ("outputs\\tables\\pdm_model_comparison.csv", []),
    "pdm_decile_lift": ("outputs\\tables\\pdm_decile_lift.csv", []),
    "forecast_history": ("outputs\\tables\\forecast_history.csv", ["date"]),
    "forecast_forward_28d": ("outputs\\tables\\forecast_forward_28d.csv", ["date"]),
    "forecast_backtest_metrics": ("outputs\\tables\\forecast_backtest_metrics.csv", []),
    "kaplan_meier_by_class": ("outputs\\tables\\kaplan_meier_by_class.csv", []),
    "weibull_by_class": ("outputs\\tables\\weibull_by_class.csv", []),
    "gap_decomposition_waterfall": ("outputs\\tables\\gap_decomposition_waterfall.csv", []),
    "scenario_downtime_reduction": ("outputs\\tables\\scenario_downtime_reduction.csv", []),
    "reliability_by_class": ("outputs\\tables\\reliability_by_class.csv", []),
}
EXTRA_COLS = {  # computed in Power Query for date relationships
    "production_targets": [("MonthStart", "each Date.FromText([month] & \"-01\")", "type date", "dateTime")],
    "downtime_events": [("StartDate", "each Date.From([start_ts])", "type date", "dateTime")],
    "work_orders": [("ScheduledDate", "each Date.From([scheduled_date])", "type date", "dateTime")],
}
MEASURES = [
    ("Oil Actual (bbl)", "SUM ( daily_production[oil_bbl] )", "#,0"),
    ("Oil Target (bbl)", "SUM ( production_targets[target_oil_bbl] )", "#,0"),
    ("Attainment %", "DIVIDE ( [Oil Actual (bbl)], [Oil Target (bbl)] )", "0.0%"),
    ("Gap to Target (bbl)", "[Oil Target (bbl)] - [Oil Actual (bbl)]", "#,0"),
    ("Days in Context", "COUNTROWS ( VALUES ( DimDate[Date] ) )", "0"),
    ("Avg Oil Rate (bopd)", "DIVIDE ( [Oil Actual (bbl)], [Days in Context] )", "#,0"),
    ("Target Rate (bopd)", "DIVIDE ( [Oil Target (bbl)], [Days in Context] )", "#,0"),
    ("Water (bbl)", "SUM ( daily_production[water_bbl] )", "#,0"),
    ("Water Cut %", "DIVIDE ( [Water (bbl)], [Water (bbl)] + [Oil Actual (bbl)] )", "0.0%"),
    ("Total boe", "SUM ( daily_production[boe] )", "#,0"),
    ("Logged Loss (bbl)", "SUM ( production_losses[lost_oil_bbl] )", "#,0"),
    ("Production Efficiency %", "DIVIDE ( [Oil Actual (bbl)], [Oil Actual (bbl)] + [Logged Loss (bbl)] )", "0.0%"),
    ("Unexplained Gap (bbl)", "[Gap to Target (bbl)] - [Logged Loss (bbl)]", "#,0"),
    ("Failures", "CALCULATE ( COUNTROWS ( downtime_events ), downtime_events[downtime_type] = \"Unplanned\" )", "0"),
    ("Unplanned Downtime (h)", "CALCULATE ( SUM ( downtime_events[duration_hrs] ), downtime_events[downtime_type] = \"Unplanned\" )", "#,0"),
    ("Planned Downtime (h)", "CALCULATE ( SUM ( downtime_events[duration_hrs] ), downtime_events[downtime_type] = \"Planned\" )", "#,0"),
    ("Equipment Count", "DISTINCTCOUNT ( equipment[equipment_id] )", "0"),
    ("Calendar Hours", "[Equipment Count] * [Days in Context] * 24", "#,0"),
    ("Operating Hours", "[Calendar Hours] - [Unplanned Downtime (h)] - [Planned Downtime (h)]", "#,0"),
    ("Availability %", "DIVIDE ( [Operating Hours], [Calendar Hours] )", "0.00%"),
    ("MTBF (days)", "DIVIDE ( [Operating Hours], [Failures] ) / 24", "#,0"),
    ("MTTR (h)", "DIVIDE ( [Unplanned Downtime (h)], [Failures] )", "#,0.0"),
    ("Maintenance Cost (USD)", "SUM ( maintenance_costs[amount_usd] )", "\\$#,0"),
    ("Cost per boe", "DIVIDE ( [Maintenance Cost (USD)], [Total boe] )", "\\$#,0.00"),
    ("Corrective Share %", "DIVIDE ( CALCULATE ( [Maintenance Cost (USD)], work_orders[wo_type] = \"Corrective\" ), [Maintenance Cost (USD)] )", "0.0%"),
    ("Open Work Orders", "VAR d = MAX ( DimDate[Date] ) RETURN CALCULATE ( COUNTROWS ( work_orders ), work_orders[status] <> \"Cancelled\", "
                         "work_orders[created_ts] <= d, OR ( ISBLANK ( work_orders[actual_finish_ts] ), work_orders[actual_finish_ts] > d ), ALL ( DimDate ) )", "0"),
    ("PM Compliance %", "VAR pm = FILTER ( work_orders, work_orders[wo_type] = \"Preventive\" && work_orders[status] <> \"Open\" ) "
                        "VAR ontime = FILTER ( pm, NOT ISBLANK ( work_orders[actual_start_ts] ) && "
                        "DATEDIFF ( work_orders[scheduled_date], work_orders[actual_start_ts], DAY ) <= 7 ) "
                        "RETURN DIVIDE ( COUNTROWS ( ontime ), COUNTROWS ( pm ) )", "0.0%"),
    ("Recovered Oil (bbl)", "[Logged Loss (bbl)] * SELECTEDVALUE ( 'Reduction %'[Reduction %], 0.1 )", "#,0"),
    ("Recovered (bopd)", "DIVIDE ( [Recovered Oil (bbl)], [Days in Context] )", "#,0.0"),
    ("Illustrative Value (USD)", "[Recovered Oil (bbl)] * 65", "\\$#,0"),
]
RELS = [("wells", "asset_id", "assets", "asset_id"), ("assets", "field_id", "fields", "field_id"),
        ("daily_production", "well_id", "wells", "well_id"), ("production_targets", "well_id", "wells", "well_id"),
        ("production_losses", "well_id", "wells", "well_id"), ("fluid_measurements", "well_id", "wells", "well_id"),
        ("equipment", "asset_id", "assets", "asset_id"), ("downtime_events", "equipment_id", "equipment", "equipment_id"),
        ("work_orders", "equipment_id", "equipment", "equipment_id"), ("maintenance_costs", "wo_id", "work_orders", "wo_id"),
        ("daily_production", "date", "DimDate", "Date"), ("production_losses", "date", "DimDate", "Date"),
        ("production_targets", "MonthStart", "DimDate", "Date"), ("downtime_events", "StartDate", "DimDate", "Date"),
        ("maintenance_costs", "cost_date", "DimDate", "Date")]
PAGES = ["Executive Overview", "Production Performance", "Loss Intelligence", "Asset Reliability", "Predictive Maintenance",
         "Maintenance Cost", "Forecasting", "Scenario Modelling"]


def col_types(df, dates):
    out = []
    for c in df.columns:
        if c in dates:
            out.append((c, "dateTime", "type datetime"))
        elif pd.api.types.is_bool_dtype(df[c]):
            out.append((c, "boolean", "type logical"))
        elif pd.api.types.is_integer_dtype(df[c]):
            out.append((c, "int64", "Int64.Type"))
        elif pd.api.types.is_float_dtype(df[c]):
            out.append((c, "double", "type number"))
        else:
            out.append((c, "string", "type text"))
    return out


def table_def(name, rel, dates):
    df = pd.read_csv(C.ROOT / rel.replace("\\", "/"), nrows=5000, low_memory=False)
    ct = col_types(df, dates)
    types = ", ".join(f'{{"{c}", {m}}}' for c, _, m in ct)
    raw = (C.ROOT / rel.replace("\\", "/")).read_bytes()
    co = zlib.compressobj(9, zlib.DEFLATED, -15)
    b64 = base64.b64encode(co.compress(raw) + co.flush()).decode()
    steps = [f'    Source = Csv.Document(Binary.Decompress(Binary.FromText("{b64}", BinaryEncoding.Base64), Compression.Deflate), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
             '    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),',
             f'    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-US")']
    last = "Typed"
    cols = [dict(name=c, dataType=t, sourceColumn=c, summarizeBy="sum" if t in ("double", "int64") and not c.endswith("_id") else "none")
            for c, t, _ in ct]
    for i, (cn, expr, mt, dt) in enumerate(EXTRA_COLS.get(name, [])):
        steps[-1] += ","
        steps.append(f'    Add{i} = Table.AddColumn({last}, "{cn}", {expr}, {mt})')
        last = f"Add{i}"
        cols.append(dict(name=cn, dataType=dt, sourceColumn=cn, summarizeBy="none"))
    m = ["let"] + steps + ["in", f"    {last}"]
    return dict(name=name, columns=cols, partitions=[dict(name=f"{name}-p", mode="import", source=dict(type="m", expression=m))])


def main():
    if (OUT / f"{NAME}.SemanticModel").exists():
        shutil.rmtree(OUT / f"{NAME}.SemanticModel")
    if (OUT / f"{NAME}.Report").exists():
        shutil.rmtree(OUT / f"{NAME}.Report")
    tables = [table_def(n, r, d) for n, (r, d) in TABLES.items()]
    tables.append(dict(name="DimDate", columns=[
        dict(name="Date", dataType="dateTime", isNameInferred=True, sourceColumn="[Date]", type="calculatedTableColumn", formatString="yyyy-mm-dd"),
        dict(name="Month", dataType="string", isNameInferred=True, sourceColumn="[Month]", type="calculatedTableColumn"),
        dict(name="Month Label", dataType="string", isNameInferred=True, sourceColumn="[Month Label]", type="calculatedTableColumn", sortByColumn="Month"),
        dict(name="Year Label", dataType="string", isNameInferred=True, sourceColumn="[Year Label]", type="calculatedTableColumn")],
        partitions=[dict(name="DimDate-p", mode="import", source=dict(type="calculated", expression=
            'ADDCOLUMNS ( CALENDAR ( DATE ( 2024, 12, 1 ), DATE ( 2026, 11, 30 ) ), "Month", FORMAT ( [Date], "YYYY-MM" ), '
            '"Month Label", FORMAT ( [Date], "MMM YY" ), "Year Label", IF ( [Date] < DATE ( 2025, 12, 1 ), "Year 1", "Year 2" ) )'))],
        dataCategory="Time"))
    tables.append(dict(name="Reduction %", columns=[dict(name="Reduction %", dataType="double", isNameInferred=True,
                                                         sourceColumn="[Value]", type="calculatedTableColumn", formatString="0%")],
                       partitions=[dict(name="Reduction-p", mode="import", source=dict(type="calculated", expression="GENERATESERIES ( 0, 0.3, 0.05 )"))]))
    tables.append(dict(name="_Measures", columns=[dict(name="Value", dataType="string", isNameInferred=True, sourceColumn="[Value]",
                                                       type="calculatedTableColumn", isHidden=True)],
                       partitions=[dict(name="Measures-p", mode="import", source=dict(type="calculated", expression='{ "" }'))],
                       measures=[dict(name=n, expression=e, formatString=f) for n, e, f in MEASURES]))
    rels = [dict(name=f"r{i}", fromTable=a, fromColumn=b, toTable=c, toColumn=d) for i, (a, b, c, d) in enumerate(RELS)]
    model = {"compatibilityLevel": 1550, "model": {
        "culture": "en-US", "defaultPowerBIDataSourceVersion": "powerBI_V3", "dataAccessOptions": {"legacyRedirects": True, "returnErrorValuesAsNull": True},
        "tables": tables, "relationships": rels,
        "annotations": [{"name": "__PBI_TimeIntelligenceEnabled", "value": "0"}]}}
    sm = OUT / f"{NAME}.SemanticModel"
    sm.mkdir(parents=True)
    (sm / "definition.pbism").write_text(json.dumps({"version": "1.0", "settings": {}}, indent=2))
    (sm / "model.bim").write_text(json.dumps(model, indent=2))
    rp = OUT / f"{NAME}.Report"
    rp.mkdir(parents=True)
    (rp / "definition.pbir").write_text(json.dumps({"version": "1.0", "datasetReference": {
        "byPath": {"path": f"../{NAME}.SemanticModel"}, "byConnection": None}}, indent=2))
    sections = [{"name": f"ReportSection{i}", "displayName": p, "displayOption": 1, "width": 1280, "height": 720,
                 "config": "{}", "filters": "[]", "ordinal": i, "visualContainers": []} for i, p in enumerate(PAGES)]
    report = {"config": json.dumps({"version": "5.43", "activeSectionIndex": 0, "settings": {"useStylableVisualContainerHeader": True}}),
              "layoutOptimization": 0, "resourcePackages": [], "sections": sections, "filters": "[]"}
    (rp / "report.json").write_text(json.dumps(report, indent=2))
    (OUT / f"{NAME}.pbip").write_text(json.dumps({"version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                                                   "settings": {"enableAutoRecovery": True}}, indent=2))
    print("pbip:", len(tables), "tables,", len(rels), "relationships,", len(MEASURES), "measures")


if __name__ == "__main__":
    main()
