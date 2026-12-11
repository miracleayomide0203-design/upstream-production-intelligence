"""KPI library. Every function documents its business definition and formula.

These functions are pure (DataFrame in, number/DataFrame out) so they can be
unit-tested and reused by the pipeline, the dashboard and the presentation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

KPI_DEFINITIONS = [
    # name, formula, business definition, unit
    ("Actual production", "SUM(oil_bbl)", "Allocated oil volume produced in the period.", "bbl"),
    ("Production target", "SUM(target_oil_bbl)", "Business-plan volume (BP2025 v1) for the period.", "bbl"),
    ("Production attainment", "actual / target x 100", "Share of the plan delivered. <100% = shortfall.", "%"),
    ("Gap to target", "target - actual", "Volume shortfall versus plan.", "bbl"),
    ("Production loss (deferment)", "SUM(lost_oil_bbl)", "Logged volume not produced because of a recorded event.", "bbl"),
    ("Technical potential", "actual + logged losses", "Volume the wells would have produced with no logged events.", "bbl"),
    ("Production efficiency", "actual / (actual + logged losses) x 100", "Share of technical potential converted into production.", "%"),
    ("Unexplained gap", "(target - actual) - logged losses", "Shortfall not accounted for by any loss record (unlogged trips, plan optimism, allocation error).", "bbl"),
    ("Unplanned downtime", "SUM(duration_hrs) WHERE downtime_type = 'Unplanned'", "Equipment hours lost to failures.", "h"),
    ("Equipment availability", "(period_hours - downtime_hours) / period_hours x 100", "Share of calendar time equipment was able to run (planned + unplanned downtime excluded).", "%"),
    ("MTBF", "operating_hours / n_failures", "Mean operating time between failures (higher is better).", "h / days"),
    ("MTTR", "SUM(repair_hours) / n_failures", "Mean time to restore after a failure (lower is better).", "h"),
    ("Failure frequency", "n_failures / equipment_years", "Failures per equipment-year (annualised failure rate).", "1/yr"),
    ("Repeat-failure rate", "failures within N days of previous failure on same equipment / all failures", "Share of failures that recur quickly (signals poor repair quality / root cause not removed). N = 90 days.", "%"),
    ("Maintenance cost per boe", "SUM(amount_usd) / SUM(boe)", "Maintenance spend per barrel of oil equivalent (gas at 6 Mscf/boe).", "USD/boe"),
    ("Well productivity", "SUM(oil_bbl) / SUM(hours_on/24)", "Average oil rate while on stream.", "bopd"),
    ("Water cut", "water / (oil + water) x 100", "Water share of produced liquid.", "%"),
    ("Maintenance backlog", "COUNT(WO) created <= t AND (finish > t OR finish IS NULL)", "Open work orders at time t (count and labour-hours).", "WOs / h"),
    ("Backlog (crew-weeks)", "backlog_labour_hours / weekly_crew_capacity_hours", "Weeks of work queued for the available crews.", "weeks"),
    ("PM compliance", "PM completed within 7 days of due / PM due x 100", "Share of preventive maintenance done on time.", "%"),
]


def attainment(actual: float, target: float) -> float:
    """Production attainment (%) = actual / target x 100."""
    return float("nan") if not target else 100.0 * actual / target


def production_efficiency(actual: float, logged_loss: float) -> float:
    """Production efficiency (%) = actual / (actual + logged losses) x 100."""
    pot = actual + logged_loss
    return float("nan") if pot <= 0 else 100.0 * actual / pot


def availability(period_hours: float, downtime_hours: float) -> float:
    """Availability (%) = (period hours - downtime hours) / period hours x 100, floored at 0."""
    if period_hours <= 0:
        return float("nan")
    return 100.0 * max(0.0, period_hours - downtime_hours) / period_hours


def mtbf_hours(operating_hours: float, n_failures: int) -> float:
    """MTBF (h) = operating hours / number of failures. NaN if no failures (censored)."""
    return float("nan") if n_failures == 0 else operating_hours / n_failures


def mttr_hours(repair_hours: float, n_failures: int) -> float:
    """MTTR (h) = total repair hours / number of failures."""
    return float("nan") if n_failures == 0 else repair_hours / n_failures


def water_cut(oil: float, water: float) -> float:
    """Water cut (%) = water / (oil + water) x 100."""
    tot = oil + water
    return float("nan") if tot <= 0 else 100.0 * water / tot


def cost_per_boe(cost_usd: float, oil_bbl: float, gas_mscf: float, boe_per_mscf: float = 1 / 6) -> float:
    """Maintenance cost per boe = cost / (oil + gas x boe_per_mscf)."""
    boe = oil_bbl + gas_mscf * boe_per_mscf
    return float("nan") if boe <= 0 else cost_usd / boe


def repeat_failures(events: pd.DataFrame, window_days: int = 90) -> pd.Series:
    """Boolean Series: is this unplanned failure within `window_days` of the
    previous failure's END on the same equipment?  Input needs equipment_id,
    start_ts, end_ts and downtime_type."""
    f = events[events["downtime_type"] == "Unplanned"].sort_values(["equipment_id", "start_ts"])
    prev_end = f.groupby("equipment_id")["end_ts"].shift()
    gap = (f["start_ts"] - prev_end).dt.total_seconds() / 86400
    return (gap <= window_days).reindex(events.index, fill_value=False)


def repeat_failure_rate(events: pd.DataFrame, window_days: int = 90) -> float:
    rep = repeat_failures(events, window_days)
    n = (events["downtime_type"] == "Unplanned").sum()
    return float("nan") if n == 0 else 100.0 * rep.sum() / n


def reliability_table(events: pd.DataFrame, equipment: pd.DataFrame, period_start, period_end,
                      by: str = "equipment_class") -> pd.DataFrame:
    """Availability, MTBF, MTTR, failure rate, repeat-failure rate by a grouping column.
    Downtime is clipped to the analysis period."""
    ps, pe = pd.Timestamp(period_start), pd.Timestamp(period_end) + pd.Timedelta(days=1)
    period_h = (pe - ps).total_seconds() / 3600
    ev = events.copy()
    ev["s"] = ev["start_ts"].clip(lower=ps, upper=pe)
    ev["e"] = ev["end_ts"].clip(lower=ps, upper=pe)
    ev["hrs"] = (ev["e"] - ev["s"]).dt.total_seconds() / 3600
    ev = ev[ev["hrs"] > 0]
    ev["is_repeat"] = repeat_failures(ev, 90)
    eq = equipment.copy()
    unpl = ev[ev.downtime_type == "Unplanned"]
    g_eq = eq.groupby(by).size().rename("n_equipment")
    g_fail = unpl.groupby(by).size().rename("n_failures")
    g_unpl_h = unpl.groupby(by)["hrs"].sum().rename("unplanned_downtime_hrs")
    g_pl_h = ev[ev.downtime_type == "Planned"].groupby(by)["hrs"].sum().rename("planned_downtime_hrs")
    g_rep = unpl.groupby(by)["is_repeat"].sum().rename("repeat_failures")
    t = pd.concat([g_eq, g_fail, g_unpl_h, g_pl_h, g_rep], axis=1).fillna(0)
    t["calendar_hrs"] = t["n_equipment"] * period_h
    t["operating_hrs"] = t["calendar_hrs"] - t["unplanned_downtime_hrs"] - t["planned_downtime_hrs"]
    t["availability_pct"] = 100 * t["operating_hrs"] / t["calendar_hrs"]
    t["mtbf_days"] = np.where(t.n_failures > 0, t.operating_hrs / t.n_failures.replace(0, np.nan) / 24, np.nan)
    t["mttr_hrs"] = np.where(t.n_failures > 0, t.unplanned_downtime_hrs / t.n_failures.replace(0, np.nan), np.nan)
    t["failures_per_eq_year"] = t["n_failures"] / (t["calendar_hrs"] / 8760)
    t["repeat_failure_rate_pct"] = np.where(t.n_failures > 0, 100 * t.repeat_failures / t.n_failures.replace(0, np.nan), np.nan)
    return t.reset_index().rename(columns={"index": by})


def backlog_series(wo: pd.DataFrame, dates: pd.DatetimeIndex, weekly_capacity_hrs: float) -> pd.DataFrame:
    """Open work orders and labour-hours at each date (snapshot at 23:59)."""
    out = []
    created = wo["created_ts"]
    fin = wo["actual_finish_ts"]
    for d in dates:
        t = d + pd.Timedelta(hours=23, minutes=59)
        open_m = (created <= t) & (fin.isna() | (fin > t)) & (wo["status"] != "Cancelled")
        hrs = wo.loc[open_m, "labour_hours"].sum()
        age = (t - created[open_m]).dt.days
        out.append(dict(date=d, open_wos=int(open_m.sum()), open_labour_hrs=float(hrs),
                        backlog_crew_weeks=float(hrs / weekly_capacity_hrs),
                        open_over_30d=int((age > 30).sum())))
    return pd.DataFrame(out)


def pm_compliance(wo: pd.DataFrame, tolerance_days: int = 7) -> float:
    pm = wo[wo["wo_type"] == "Preventive"]
    if pm.empty:
        return float("nan")
    pm = pm[pm["status"] != "Open"]  # still-open PMs are counted in backlog, not compliance
    late = ((pm["actual_start_ts"].dt.normalize() - pm["scheduled_date"]).dt.days > tolerance_days) | pm["actual_start_ts"].isna()
    return 100.0 * (1 - late.mean())
