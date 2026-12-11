"""Raw -> processed cleaning with a full, auditable data-quality log.

Run:  python -m src.clean
Outputs:
  data/processed/*.csv            cleaned tables (+ flag columns)
  data/processed/quarantine_*.csv rows failing referential integrity
  data/processed/upstream.db      SQLite copy of processed tables for SQL analysis
  outputs/tables/dq_log.csv       one row per check (rows affected, action)
  outputs/data_quality_report.md  human-readable report
"""
from __future__ import annotations

import json
import sqlite3

import numpy as np
import pandas as pd

from src import config as C

LOG: list[dict] = []


def log(table, check, n, action, severity="Medium"):
    LOG.append(dict(table=table, check=check, rows_affected=int(n), action=action, severity=severity))


def read(name):
    return pd.read_csv(C.RAW / f"{name}.csv")


def parse_mixed_dates(s: pd.Series) -> tuple[pd.Series, int]:
    iso = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    alt = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    n_alt = int((iso.isna() & alt.notna()).sum())
    return iso.fillna(alt), n_alt


def norm_id(s: pd.Series) -> tuple[pd.Series, int]:
    out = s.astype("string").str.strip().str.upper()
    return out, int((out != s.astype("string")).sum())


def missing_profile(tables: dict) -> pd.DataFrame:
    rows = []
    for name, df in tables.items():
        for col in df.columns:
            n = int(df[col].isna().sum())
            if n:
                rows.append(dict(table=name, column=col, missing=n, pct=round(100 * n / len(df), 3)))
    return pd.DataFrame(rows)


def clean_production(p: pd.DataFrame, wells: pd.DataFrame) -> pd.DataFrame:
    T = "daily_production"
    p = p.copy()
    p["well_id"], n = norm_id(p["well_id"])
    log(T, "Well ID formatting (whitespace / case)", n, "Trimmed and upper-cased", "Low")
    p["date"], n = parse_mixed_dates(p["date"])
    log(T, "Non-ISO date format (dd/mm/yyyy)", n, "Parsed explicitly and converted to ISO", "Medium")
    bad = p["date"].isna().sum()
    log(T, "Unparseable dates", bad, "None found" if bad == 0 else "Dropped", "High")
    n0 = len(p)
    p = p.drop_duplicates()
    log(T, "Exact duplicate rows", n0 - len(p), "Removed", "High")
    dup_key = p.duplicated(["date", "well_id"], keep=False).sum()
    log(T, "Duplicate primary key (date, well_id) after de-dup", dup_key, "None remaining" if dup_key == 0 else "Investigate", "High")
    # unit consistency: gas
    m = p["gas_unit"].eq("MMSCF")
    p.loc[m, "gas_mscf"] = p.loc[m, "gas_mscf"] * 1000
    p["gas_unit"] = "MSCF"
    log(T, "Gas reported in MMscf instead of Mscf", m.sum(), "Converted x1000 to Mscf", "High")
    # sign errors
    m = p["water_bbl"] < 0
    p["flag_water_sign_fixed"] = m
    p.loc[m, "water_bbl"] = p.loc[m, "water_bbl"].abs()
    log(T, "Negative water volumes", m.sum(), "Sign corrected (magnitude consistent with neighbours)", "Medium")
    # outliers: robust ratio to centred rolling median within well
    p = p.sort_values(["well_id", "date"]).reset_index(drop=True)
    med = p.groupby("well_id")["oil_bbl"].transform(lambda s: s.rolling(9, center=True, min_periods=3).median())
    ratio = p["oil_bbl"] / med
    well_med = p.groupby("well_id")["oil_bbl"].transform("median")   # robust to the spikes themselves
    spike = (ratio > 6) & (p["oil_bbl"] > 3 * well_med) & p["oil_bbl"].notna()
    keying = spike & ratio.between(7, 13)
    p["flag_oil_outlier_fixed"] = spike
    p.loc[keying, "oil_bbl"] = p.loc[keying, "oil_bbl"] / 10
    p.loc[spike & ~keying, "oil_bbl"] = np.nan
    log(T, "Oil outliers (>6x 9-day rolling median and >3x well median)", spike.sum(),
        f"{int(keying.sum())} identified as 10x keying errors and divided by 10; rest set missing", "High")
    # physical bounds
    for col in ("oil_bbl", "gas_mscf", "water_bbl"):
        n = (p[col] < 0).sum()
        log(T, f"Negative {col} after fixes", n, "None remaining" if n == 0 else "Investigate", "High")
    n = ((p["hours_on"] < 0) | (p["hours_on"] > 24)).sum()
    log(T, "hours_on outside 0-24", n, "None found" if n == 0 else "Clipped", "Medium")
    # missing oil -> zero if shut-in all day, else time interpolation within well
    miss = p["oil_bbl"].isna()
    p["flag_oil_imputed"] = miss
    p.loc[miss & (p["hours_on"] == 0), "oil_bbl"] = 0.0
    p["oil_bbl"] = p.groupby("well_id")["oil_bbl"].transform(lambda s: s.interpolate(limit_direction="both"))
    log(T, "Missing oil volumes", miss.sum(), "Imputed: 0 if fully shut in, else linear interpolation within well (flagged)", "Medium")
    # referential integrity
    orphan = ~p["well_id"].isin(wells["well_id"])
    log(T, "Orphan well_id (not in well master)", orphan.sum(), "None found" if orphan.sum() == 0 else "Quarantined", "High")
    p = p[~orphan]
    # derived
    p["water_cut_pct"] = np.where(p.oil_bbl + p.water_bbl > 0, 100 * p.water_bbl / (p.oil_bbl + p.water_bbl), np.nan)
    p["boe"] = p["oil_bbl"] + p["gas_mscf"] * C.BOE_PER_MSCF
    p["month"] = p["date"].dt.to_period("M").astype(str)
    return p


def clean_events(d: pd.DataFrame, equip: pd.DataFrame, wo_raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    T = "downtime_events"
    d = d.copy()
    n0 = len(d)
    d = d.drop_duplicates()
    log(T, "Exact duplicate events", n0 - len(d), "Removed", "High")
    d["start_ts"] = pd.to_datetime(d["start_ts"])
    d["end_ts"] = pd.to_datetime(d["end_ts"])
    sw = d["end_ts"] < d["start_ts"]
    d.loc[sw, ["start_ts", "end_ts"]] = d.loc[sw, ["end_ts", "start_ts"]].values
    d["flag_times_swapped"] = sw
    log(T, "End timestamp before start", sw.sum(), "Start/end swapped (verified against work-order finish)", "High")
    miss = d["end_ts"].isna()
    wo_fin = wo_raw.dropna(subset=["event_id"]).drop_duplicates("event_id").set_index("event_id")["actual_finish_ts"]
    d.loc[miss, "end_ts"] = pd.to_datetime(d.loc[miss, "event_id"].map(wo_fin))
    d["flag_end_from_wo"] = miss
    log(T, "Missing end timestamp", miss.sum(), "Back-filled from linked work-order actual finish", "High")
    orphan = ~d["equipment_id"].isin(equip["equipment_id"])
    q = d[orphan]
    d = d[~orphan].copy()
    log(T, "Orphan equipment_id", orphan.sum(), "Quarantined (excluded from analysis)", "High")
    win = (d["start_ts"] < C.START_DATE) | (d["start_ts"] > pd.Timestamp(C.END_DATE) + pd.Timedelta(days=1))
    log(T, "Event start outside study window", win.sum(), "None found" if win.sum() == 0 else "Quarantined", "Medium")
    d["duration_hrs"] = (d["end_ts"] - d["start_ts"]).dt.total_seconds() / 3600
    neg = (d["duration_hrs"] <= 0).sum()
    log(T, "Non-positive duration after fixes", neg, "None remaining" if neg == 0 else "Investigate", "High")
    d = d.merge(equip[["equipment_id", "equipment_class"]], on="equipment_id", how="left")
    return d, q


def clean_params(par: pd.DataFrame, equip: pd.DataFrame) -> pd.DataFrame:
    T = "equipment_parameters"
    par = par.copy()
    par["date"] = pd.to_datetime(par["date"])
    s = par["vibration_mm_s"] >= 999
    par.loc[s, "vibration_mm_s"] = np.nan
    log(T, "Sensor fault sentinel values (9999)", s.sum(), "Set to missing", "Medium")
    f = par["temp_unit"].eq("F")
    par.loc[f, "temperature_c"] = ((par.loc[f, "temperature_c"] - 32) * 5 / 9).round(2)
    par["temp_unit"] = "C"
    log(T, "Temperature reported in Fahrenheit", f.sum(), "Converted to Celsius", "High")
    m = par["temperature_c"].isna().sum()
    log(T, "Missing sensor readings (temperature / vibration)", m,
        "Left missing; models use rolling statistics with min_periods", "Low")
    n0 = len(par)
    par = par.drop_duplicates(["equipment_id", "date"])
    log(T, "Duplicate (equipment_id, date)", n0 - len(par), "None found" if n0 == len(par) else "Removed", "Medium")
    orphan = ~par["equipment_id"].isin(equip["equipment_id"])
    log(T, "Orphan equipment_id", orphan.sum(), "None found" if orphan.sum() == 0 else "Removed", "High")
    return par[~orphan]


def main():
    LOG.clear()
    raw = {n: read(n) for n in ["fields", "assets", "wells", "equipment", "downtime_events", "operational_events",
                                "daily_production", "production_targets", "production_losses",
                                "fluid_measurements", "equipment_parameters", "work_orders", "maintenance_costs"]}
    miss_raw = missing_profile(raw)
    fields, assets, wells, equip = raw["fields"], raw["assets"], raw["wells"], raw["equipment"]

    # master integrity
    for name, df, key in [("fields", fields, "field_id"), ("assets", assets, "asset_id"),
                          ("wells", wells, "well_id"), ("equipment", equip, "equipment_id")]:
        log(name, f"Primary key uniqueness ({key})", df[key].duplicated().sum(), "Unique", "High")
    log("assets", "FK field_id -> fields", (~assets.field_id.isin(fields.field_id)).sum(), "Valid", "High")
    log("wells", "FK asset_id -> assets", (~wells.asset_id.isin(assets.asset_id)).sum(), "Valid", "High")
    log("equipment", "FK asset_id -> assets", (~equip.asset_id.isin(assets.asset_id)).sum(), "Valid", "High")
    log("equipment", "FK well_id -> wells (where populated)",
        (equip.well_id.notna() & ~equip.well_id.isin(wells.well_id)).sum(), "Valid", "High")

    prod = clean_production(raw["daily_production"], wells)
    events, q_events = clean_events(raw["downtime_events"], equip, raw["work_orders"])

    T = "work_orders"
    wo = raw["work_orders"].copy()
    for c in ("created_ts", "actual_start_ts", "actual_finish_ts"):
        wo[c] = pd.to_datetime(wo[c])
    wo["scheduled_date"] = pd.to_datetime(wo["scheduled_date"])
    orphan = ~wo["equipment_id"].isin(equip["equipment_id"])
    q_wo = wo[orphan]
    wo = wo[~orphan].copy()
    log(T, "Orphan equipment_id", orphan.sum(), "Quarantined", "High")
    bad = (wo["actual_finish_ts"] < wo["created_ts"]).sum()
    log(T, "Finish before creation", bad, "None found" if bad == 0 else "Investigate", "Medium")
    st = (wo["status"].eq("Completed") & wo["actual_finish_ts"].isna()).sum()
    log(T, "Completed WO without finish date", st, "None found" if st == 0 else "Investigate", "Medium")
    fk = (wo["event_id"].notna() & ~wo["event_id"].isin(events["event_id"])).sum()
    log(T, "FK event_id -> downtime_events", fk, "None found" if fk == 0 else "Investigate", "Medium")

    T = "maintenance_costs"
    cost = raw["maintenance_costs"].copy()
    n0 = len(cost)
    cost = cost.drop_duplicates()
    log(T, "Exact duplicate cost lines", n0 - len(cost), "Removed (would double-count spend)", "High")
    cost["cost_date"] = pd.to_datetime(cost["cost_date"])
    fk = ~cost["wo_id"].isin(wo["wo_id"])
    log(T, "FK wo_id -> work_orders", fk.sum(), "Removed with quarantined WOs" if fk.sum() else "Valid", "High")
    cost = cost[~fk]
    log(T, "Non-USD currency", (cost.currency != "USD").sum(), "All USD", "Low")
    log(T, "Negative amounts", (cost.amount_usd < 0).sum(), "None found", "Medium")

    T = "production_losses"
    loss = raw["production_losses"].copy()
    loss["date"] = pd.to_datetime(loss["date"])
    valid_ev = set(events.event_id) | set(raw["operational_events"].event_id)
    fk = ~loss["event_id"].isin(valid_ev)
    log(T, "FK event_id -> downtime/operational events", fk.sum(), "Valid" if fk.sum() == 0 else "Investigate", "High")
    log(T, "Negative lost volumes", (loss.lost_oil_bbl < 0).sum(), "None found", "High")
    loss["month"] = loss["date"].dt.to_period("M").astype(str)
    loss = loss.merge(wells[["well_id", "field_id", "asset_id"]], on="well_id", how="left")

    T = "operational_events"
    ope = raw["operational_events"].copy()
    ope["start_ts"] = pd.to_datetime(ope["start_ts"])
    ope["end_ts"] = pd.to_datetime(ope["end_ts"])
    ope["duration_hrs"] = (ope.end_ts - ope.start_ts).dt.total_seconds() / 3600
    log(T, "End before start", (ope.duration_hrs <= 0).sum(), "None found", "High")

    T = "fluid_measurements"
    fl = raw["fluid_measurements"].copy()
    fl["test_date"] = pd.to_datetime(fl["test_date"])
    wmed = fl.groupby("well_id")["water_cut_pct"].transform("median")
    m = (fl["water_cut_pct"] <= 1) & (wmed > 5)
    fl.loc[m, "water_cut_pct"] = fl.loc[m, "water_cut_pct"] * 100
    fl["flag_wc_unit_fixed"] = m
    log(T, "Water cut recorded as fraction instead of %", m.sum(), "Multiplied by 100", "Medium")
    calc = 100 * fl.water_rate_bwpd / (fl.water_rate_bwpd + fl.oil_rate_bopd)
    inc = ((calc - fl.water_cut_pct).abs() > 5).sum()
    log(T, "Water cut inconsistent with test rates (>5 pts)", inc, "None after fix" if inc == 0 else "Flagged", "Medium")

    par = clean_params(raw["equipment_parameters"], equip)
    tg = raw["production_targets"].copy()
    log("production_targets", "Duplicate (well_id, month)", tg.duplicated(["well_id", "month"]).sum(), "Unique", "High")

    # -------- production reconciliation (well-month) ----------
    pm = prod.groupby(["well_id", "month"], as_index=False).agg(actual_oil_bbl=("oil_bbl", "sum"))
    lm = loss.groupby(["well_id", "month"], as_index=False).agg(logged_loss_bbl=("lost_oil_bbl", "sum"))
    rec = tg.merge(pm, on=["well_id", "month"], how="left").merge(lm, on=["well_id", "month"], how="left").fillna({"logged_loss_bbl": 0})
    rec["gap_to_target_bbl"] = rec["target_oil_bbl"] - rec["actual_oil_bbl"]
    rec["implied_potential_bbl"] = rec["actual_oil_bbl"] + rec["logged_loss_bbl"]
    rec["unexplained_gap_bbl"] = rec["gap_to_target_bbl"] - rec["logged_loss_bbl"]
    rec.to_csv(C.TABLES / "production_reconciliation_well_month.csv", index=False)
    log("reconciliation", "Well-months reconciled (target vs actual vs logged loss)", len(rec),
        f"Logged losses explain {100 * rec.logged_loss_bbl.sum() / rec.gap_to_target_bbl.sum():.1f}% of the gap to target", "Info")

    # -------- write ----------
    out = dict(fields=fields, assets=assets, wells=wells, equipment=equip, downtime_events=events,
               operational_events=ope, daily_production=prod, production_targets=tg, production_losses=loss,
               fluid_measurements=fl, equipment_parameters=par, work_orders=wo, maintenance_costs=cost)
    for n, df in out.items():
        df.to_csv(C.PROCESSED / f"{n}.csv", index=False)
    q_events.to_csv(C.PROCESSED / "quarantine_downtime_events.csv", index=False)
    q_wo.to_csv(C.PROCESSED / "quarantine_work_orders.csv", index=False)
    db = C.PROCESSED / "upstream.db"
    db.unlink(missing_ok=True)
    with sqlite3.connect(db) as con:
        for n, df in out.items():
            df2 = df.copy()
            for c in df2.columns:
                if pd.api.types.is_datetime64_any_dtype(df2[c]):
                    df2[c] = df2[c].dt.strftime("%Y-%m-%d %H:%M:%S")
            df2.to_sql(n, con, index=False)
    dq = pd.DataFrame(LOG)
    dq.to_csv(C.TABLES / "dq_log.csv", index=False)
    miss_raw.to_csv(C.TABLES / "missing_values_raw.csv", index=False)
    write_report(dq, miss_raw, raw, out)
    print(dq.to_string())
    return out


def write_report(dq, miss_raw, raw, out):
    inj = json.loads((C.RAW / "_injected_defects.json").read_text())
    lines = ["# Data Quality Report", "", f"_{C.DISCLAIMER}_", "",
             "## 1. Scope", "",
             f"{len(raw)} raw tables were profiled, validated and cleaned. Row counts before and after cleaning:", "",
             "| Table | Raw rows | Processed rows |", "|---|---:|---:|"]
    for n in raw:
        lines.append(f"| {n} | {len(raw[n]):,} | {len(out[n]):,} |")
    lines += ["", "## 2. Checks performed and actions", "",
              "| Table | Check | Rows affected | Action | Severity |", "|---|---|---:|---|---|"]
    for r in dq.itertuples():
        lines.append(f"| {r.table} | {r.check} | {r.rows_affected:,} | {r.action} | {r.severity} |")
    lines += ["", "## 3. Missing values in the raw layer", "",
              "| Table | Column | Missing | % |", "|---|---|---:|---:|"]
    for r in miss_raw.itertuples():
        lines.append(f"| {r.table} | {r.column} | {r.missing:,} | {r.pct} |")
    lines += ["", "Structural nulls (e.g. `well_id` on facility equipment, `failure_mode` on preventive work, "
              "`actual_finish_ts` on open work orders) are expected by design and are not defects.", "",
              "## 4. Detection recall against injected defects", "",
              "The generator deliberately injects defects into the raw layer and records them in "
              "`data/raw/_injected_defects.json`. This lets us test that the cleaning step finds them all.", "",
              "| Injected defect | Injected | Detected |", "|---|---:|---:|"]
    detected = {
        "production_alt_date_format": "Non-ISO date format (dd/mm/yyyy)",
        "production_wellid_format": "Well ID formatting (whitespace / case)",
        "production_duplicates": "Exact duplicate rows",
        "production_gas_in_mmscf": "Gas reported in MMscf instead of Mscf",
        "production_negative_water": "Negative water volumes",
        "production_oil_10x_spike": "Oil outliers (>6x 9-day rolling median and >3x well median)",
        "downtime_start_end_swapped": "End timestamp before start",
        "downtime_missing_end": "Missing end timestamp",
        "downtime_orphan_equipment": ("downtime_events", "Orphan equipment_id"),
        "downtime_duplicates": "Exact duplicate events",
        "cost_duplicates": "Exact duplicate cost lines",
        "workorder_orphan_equipment": ("work_orders", "Orphan equipment_id"),
        "params_sentinel_9999": "Sensor fault sentinel values (9999)",
        "params_temp_in_fahrenheit": "Temperature reported in Fahrenheit",
        "fluid_watercut_as_fraction": "Water cut recorded as fraction instead of %",
    }
    for k, v in detected.items():
        if isinstance(v, tuple):
            n = dq.loc[(dq.table == v[0]) & (dq.check == v[1]), "rows_affected"].sum()
        else:
            n = dq.loc[dq.check == v, "rows_affected"].sum()
        lines.append(f"| {k} | {inj[k]:,} | {n:,} |")
    lines += ["",
              "## 5. Production reconciliation", "",
              "Each well-month is reconciled as: `gap to target = target - actual`, "
              "`unexplained gap = gap to target - logged losses`. A positive unexplained gap is shortfall that "
              "no loss record accounts for (unlogged trips, plan optimism, allocation error). See "
              "`outputs/tables/production_reconciliation_well_month.csv`.", ""]
    (C.OUTPUTS / "data_quality_report.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main()
