"""Build data_dictionary.xlsx (tables, columns, keys, KPI definitions, relationships).

Run:  python -m src.build_data_dictionary
"""
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src import config as C
from src.kpis import KPI_DEFINITIONS

TABLE_INFO = {
    "fields": ("Master", "One row per oilfield.", "field_id", ""),
    "assets": ("Master", "Production facilities (CPF, flow stations, platform).", "asset_id", "field_id -> fields"),
    "wells": ("Master", "Producing wells with lift type and completion data.", "well_id", "field_id -> fields; asset_id -> assets"),
    "equipment": ("Master", "Equipment register (well-level and facility-level).", "equipment_id", "asset_id -> assets; well_id -> wells (nullable)"),
    "daily_production": ("Fact (daily)", "Allocated daily volumes per well.", "(well_id, date)", "well_id -> wells"),
    "production_targets": ("Fact (monthly)", "Business-plan target per well-month (BP2025 v1).", "target_id; unique (well_id, month)", "well_id -> wells"),
    "production_losses": ("Fact (daily)", "Deferment accounting: oil/gas lost per well-day per event.", "loss_id", "well_id -> wells; event_id -> downtime_events | operational_events"),
    "downtime_events": ("Fact (event)", "Equipment downtime (unplanned failures and planned PM).", "event_id", "equipment_id -> equipment"),
    "operational_events": ("Fact (event)", "Non-equipment events: export restrictions, weather, interventions, turnarounds.", "event_id", "asset_id -> assets; well_id -> wells (nullable)"),
    "work_orders": ("Fact (event)", "Maintenance work orders (corrective, preventive, deferrable).", "wo_id", "equipment_id -> equipment; event_id -> downtime_events (nullable)"),
    "maintenance_costs": ("Fact (line)", "Cost lines per work order.", "cost_id", "wo_id -> work_orders"),
    "fluid_measurements": ("Fact (test)", "Periodic well tests: rates, water cut, GOR proxy, sand.", "test_id", "well_id -> wells"),
    "equipment_parameters": ("Fact (daily)", "Daily condition-monitoring readings per equipment.", "(equipment_id, date)", "equipment_id -> equipment"),
}

COL_DESC = {
    "field_id": ("Field identifier", ""), "field_name": ("Field name (fictional)", ""), "environment": ("Operating environment", ""),
    "basin": ("Basin (fictional)", ""), "discovery_year": ("Year of discovery", "year"), "working_interest": ("Operator working interest", "fraction"),
    "asset_id": ("Facility identifier", ""), "asset_name": ("Facility name", ""), "asset_type": ("CPF / Flow Station / Platform", ""),
    "commission_year": ("Year commissioned", "year"), "design_capacity_bopd": ("Nameplate oil capacity", "bopd"),
    "well_id": ("Well identifier", ""), "well_name": ("Well name", ""), "lift_type": ("Artificial lift method", ""),
    "well_type": ("Well type", ""), "reservoir": ("Producing reservoir", ""), "completion_date": ("Completion date", "date"),
    "total_depth_ft": ("Total depth", "ft"), "api_gravity": ("Oil API gravity", "°API"),
    "equipment_id": ("Equipment identifier", ""), "equipment_tag": ("Plant tag", ""), "equipment_class": ("Equipment class", ""),
    "manufacturer": ("Anonymised vendor", ""), "install_date": ("Install date", "date"), "criticality": ("A = production critical, B = partial, C = no direct deferment", ""),
    "pm_interval_days": ("Preventive maintenance interval", "days"),
    "date": ("Calendar day", "date"), "hours_on": ("Hours fully on stream", "h"), "oil_bbl": ("Allocated oil", "bbl"),
    "gas_mscf": ("Allocated gas", "Mscf"), "water_bbl": ("Allocated water", "bbl"), "gas_unit": ("Gas unit as reported", ""),
    "tubing_head_pressure_psi": ("Tubing head pressure", "psi"), "choke_size_64th": ("Choke size", "1/64 in"),
    "flag_water_sign_fixed": ("Cleaning flag: water sign corrected", "bool"), "flag_oil_outlier_fixed": ("Cleaning flag: oil outlier fixed", "bool"),
    "flag_oil_imputed": ("Cleaning flag: oil imputed", "bool"), "water_cut_pct": ("Water cut", "%"), "boe": ("Oil + gas/6", "boe"),
    "month": ("Calendar month (YYYY-MM)", ""), "target_id": ("Target row id", ""), "target_oil_bbl": ("Planned oil", "bbl/month"),
    "target_gas_mscf": ("Planned gas", "Mscf/month"), "plan_version": ("Business plan version", ""),
    "loss_id": ("Loss row id", ""), "event_id": ("Event identifier (DT = downtime, OE = operational)", ""),
    "loss_category": ("Loss category", ""), "loss_subcategory": ("Equipment class or event type", ""),
    "lost_oil_bbl": ("Oil deferred", "bbl"), "lost_gas_mscf": ("Gas deferred", "Mscf"),
    "start_ts": ("Event start", "timestamp"), "end_ts": ("Event end", "timestamp"), "downtime_type": ("Planned / Unplanned", ""),
    "event_category": ("Equipment Failure / Preventive Maintenance", ""), "failure_mode": ("Failure mode", ""),
    "flag_times_swapped": ("Cleaning flag: start/end swapped", "bool"), "flag_end_from_wo": ("Cleaning flag: end from WO", "bool"),
    "duration_hrs": ("Duration", "h"), "event_type": ("Operational event type", ""), "deferment_pct": ("Share of potential lost while active", "%"),
    "severity": ("Low / Medium / High", ""), "description": ("Free text", ""),
    "wo_id": ("Work order id", ""), "wo_type": ("Corrective / Preventive / Corrective (Deferrable)", ""), "priority": ("P1 (highest) - P4", ""),
    "created_ts": ("WO created", "timestamp"), "scheduled_date": ("Due / scheduled date", "date"),
    "actual_start_ts": ("Work started", "timestamp"), "actual_finish_ts": ("Work finished", "timestamp"),
    "status": ("Completed / Open / In Progress / Cancelled", ""), "labour_hours": ("Labour hours", "h"), "crew": ("Crew", ""),
    "cancelled_ts": ("PM cancelled (superseded by corrective repair)", "timestamp"),
    "cost_id": ("Cost line id", ""), "cost_date": ("Cost booking date", "date"), "cost_type": ("Labour / Spare Parts / Contractor / Logistics", ""),
    "amount_usd": ("Amount", "USD"), "currency": ("Currency", ""),
    "test_id": ("Well test id", ""), "test_date": ("Test date", "date"), "test_duration_hrs": ("Test duration", "h"),
    "oil_rate_bopd": ("Test oil rate", "bopd"), "water_rate_bwpd": ("Test water rate", "bwpd"), "gas_rate_mscfd": ("Test gas rate", "Mscf/d"),
    "bsw_pct": ("Basic sediment & water", "%"), "sand_ppm": ("Sand concentration", "ppm"), "flag_wc_unit_fixed": ("Cleaning flag: water-cut unit", "bool"),
    "runtime_hrs": ("Run hours", "h"), "vibration_mm_s": ("Vibration velocity RMS", "mm/s"), "temperature_c": ("Bearing / winding / exhaust temperature", "°C"),
    "pressure_bar": ("Discharge / operating pressure", "bar"), "load_pct": ("Motor / driver load", "%"), "temp_unit": ("Temperature unit", ""),
}

ASSUMPTIONS = [
    ("Simulation", "24 months, 2024-12-01 to 2026-11-30; 4 fields, 6 assets, 24 wells, 98 equipment items; seed 42."),
    ("Reservoir", "Well potential follows Arps hyperbolic decline (qi 500-2,600 bopd, Di 10-28%/yr, b 0.3-0.8) with AR(1) noise."),
    ("Water cut", "Rises exponentially toward a well-specific ceiling; field starting levels differ (Aurora highest, Cobalt lowest)."),
    ("Targets", "Plan built at 1.02x initial rate, 0.75x true decline and 94% uptime -> optimistic decline in year 2 (scenario assumption)."),
    ("Failures", "Daily Weibull hazard by class (shape 0.9-1.6); 10% of units are 'bad actors' with half the characteristic life."),
    ("PM", "PM resets age by 60% (imperfect maintenance). Late-PM probability 12% in year 1 and 24% in year 2 (crew constraint). Overdue PM raises hazard 1.5x for wear-out classes."),
    ("Precursors", "15-75% of failures (by class) show sensor drift 5-21 days before failure; the rest have no warning."),
    ("Losses", "Loss = potential x impact fraction x hours affected; overlapping events combine multiplicatively and are allocated pro rata."),
    ("Unlogged", "Short trips (1-8 h, ~every 18 days per well) reduce production but are not written to the loss table."),
    ("Costs", "Labour USD 95/h; parts lognormal by class; ESP replacement adds rig at USD 9k/day."),
    ("Economics", "Illustrative flat oil price USD 65/bbl used only where labelled; no tax, royalty, opex or working-interest adjustments."),
    ("Defects", "Raw layer contains injected defects (see data/raw/_injected_defects.json) to exercise the cleaning pipeline."),
]


def main():
    rows = []
    for t in TABLE_INFO:
        df = pd.read_csv(C.PROCESSED / f"{t}.csv", nrows=2000, low_memory=False)
        full_n = sum(1 for _ in open(C.PROCESSED / f"{t}.csv")) - 1
        for col in df.columns:
            desc, unit = COL_DESC.get(col, ("", ""))
            ex = df[col].dropna().iloc[0] if df[col].notna().any() else ""
            key = "PK" if col in TABLE_INFO[t][2] and col.endswith("_id") and TABLE_INFO[t][2].startswith(col) else (
                "FK" if col.endswith("_id") else "")
            if t in ("daily_production", "equipment_parameters") and col in ("well_id", "equipment_id", "date"):
                key = "PK (composite)" + (" / FK" if col.endswith("_id") else "")
            rows.append(dict(table=t, column=col, data_type=str(df[col].dtype).replace("object", "text").replace("str", "text"),
                             key=key, description=desc, unit=unit, example=str(ex)[:40], table_rows=full_n))
    cols = pd.DataFrame(rows)
    tables = pd.DataFrame([dict(table=k, type=v[0], description=v[1], primary_key=v[2], foreign_keys=v[3],
                                rows=int(cols[cols.table == k].table_rows.iloc[0]))
                           for k, v in TABLE_INFO.items()])
    kpi = pd.DataFrame(KPI_DEFINITIONS, columns=["kpi", "formula", "business_definition", "unit"])
    assum = pd.DataFrame(ASSUMPTIONS, columns=["area", "assumption"])
    out = C.ROOT / "data_dictionary.xlsx"
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        pd.DataFrame({"Data dictionary - Upstream Production & Asset Reliability Intelligence Platform": [
            C.DISCLAIMER, "Sheets: Tables, Columns, KPI_Definitions, Assumptions"]}).to_excel(xw, sheet_name="README", index=False)
        tables.to_excel(xw, sheet_name="Tables", index=False)
        cols.drop(columns="table_rows").to_excel(xw, sheet_name="Columns", index=False)
        kpi.to_excel(xw, sheet_name="KPI_Definitions", index=False)
        assum.to_excel(xw, sheet_name="Assumptions", index=False)
    wb = load_workbook(out)
    head = PatternFill("solid", fgColor=C.NAVY.lstrip("#"))
    for ws in wb.worksheets:
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = head
            c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"
        for i, col in enumerate(ws.columns, 1):
            width = min(70, max(10, max(len(str(c.value or "")) for c in col) + 2))
            ws.column_dimensions[get_column_letter(i)].width = width
            for c in col[1:]:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        if ws.max_row > 1:
            ws.auto_filter.ref = ws.dimensions
    wb.save(out)
    print("written", out, len(cols), "columns documented")


if __name__ == "__main__":
    main()
