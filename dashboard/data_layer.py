"""Data access + filtering + KPI logic for the dashboard.

Kept free of Streamlit/Plotly so it can be unit-tested and reused (e.g. as
the blueprint for Power BI measures).
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import config as C  # noqa: E402
from src import kpis  # noqa: E402
from src.data_io import load  # noqa: E402

OUTPUT_TABLES = ["kpi_by_well", "loss_pareto_by_driver", "loss_yoy_by_driver", "gap_decomposition_waterfall",
                 "gap_decomposition_monthly", "reliability_by_class", "reliability_by_equipment",
                 "bad_actor_equipment", "kaplan_meier_by_class", "weibull_by_class", "pdm_model_comparison",
                 "pdm_curves", "pdm_feature_importance", "pdm_decile_lift", "pdm_risk_register",
                 "forecast_history", "forecast_forward_28d", "forecast_backtest_metrics", "forecast_mae_by_horizon",
                 "scenario_downtime_reduction", "backlog_weekly", "cost_per_boe_monthly", "pm_overdue_association",
                 "rca_regression"]


def load_everything() -> dict:
    d = load()
    for t in OUTPUT_TABLES:
        d[t] = pd.read_csv(C.TABLES / f"{t}.csv")
    for j in ("metrics", "pdm_metrics", "forecast_metrics"):
        d[j] = json.loads((C.OUTPUTS / f"{j}.json").read_text())
    # convenience joins
    w = d["wells"][["well_id", "well_name", "field_id", "asset_id", "lift_type"]]
    d["prod"] = d["daily_production"].merge(w, on="well_id", how="left")
    d["events"] = d["downtime_events"]
    cost = d["maintenance_costs"].merge(d["work_orders"][["wo_id", "wo_type", "equipment_id"]], on="wo_id", how="left")
    d["cost"] = cost.merge(d["equipment"][["equipment_id", "equipment_class", "asset_id", "well_id"]],
                           on="equipment_id", how="left")
    d["wo"] = d["work_orders"].merge(d["equipment"][["equipment_id", "equipment_class", "asset_id"]],
                                     on="equipment_id", how="left")
    d["field_names"] = d["fields"].set_index("field_id")["field_name"].to_dict()
    return d


@dataclass
class Filters:
    start: pd.Timestamp
    end: pd.Timestamp
    fields: list
    assets: list
    wells: list


def cascade_options(d, fields: list, assets: list):
    """Dependent filter options: assets limited to chosen fields, wells to chosen assets."""
    a = d["assets"]
    a = a[a.field_id.isin(fields)] if fields else a
    w = d["wells"]
    w = w[w.asset_id.isin(assets)] if assets else w[w.asset_id.isin(a.asset_id)]
    return a.asset_id.tolist(), w.well_id.tolist()


def scope_wells(d, f: Filters) -> list:
    w = d["wells"]
    if f.fields:
        w = w[w.field_id.isin(f.fields)]
    if f.assets:
        w = w[w.asset_id.isin(f.assets)]
    if f.wells:
        w = w[w.well_id.isin(f.wells)]
    return w.well_id.tolist()


def scope_assets(d, f: Filters) -> list:
    wells = scope_wells(d, f)
    return sorted(d["wells"][d["wells"].well_id.isin(wells)].asset_id.unique().tolist())


def apply(d, f: Filters) -> dict:
    """Return filtered core frames for the selected period and scope."""
    wells, assets = scope_wells(d, f), scope_assets(d, f)
    s, e = pd.Timestamp(f.start), pd.Timestamp(f.end)
    p = d["prod"]
    p = p[p.well_id.isin(wells) & p.date.between(s, e)]
    loss = d["production_losses"]
    loss = loss[loss.well_id.isin(wells) & loss.date.between(s, e)]
    months = pd.period_range(s, e, freq="M").astype(str)
    tg = d["production_targets"]
    tg = tg[tg.well_id.isin(wells) & tg.month.isin(months)].copy()
    # pro-rate partial months so attainment is like-for-like with a partial date range
    if len(months):
        dim = pd.PeriodIndex(tg.month, freq="M").days_in_month.values
        first, last = pd.Period(s, "M"), pd.Period(e, "M")
        cover = np.ones(len(tg))
        for i, m in enumerate(tg.month.values):
            per = pd.Period(m, "M")
            a = max(per.start_time, s)
            b = min(per.end_time.normalize(), e)
            cover[i] = ((b - a).days + 1) / dim[i] if per in (first, last) else 1.0
        tg["target_oil_bbl"] = tg["target_oil_bbl"] * cover
    eq = d["equipment"]
    eq_scope = eq[eq.asset_id.isin(assets) & (eq.well_id.isna() | eq.well_id.isin(wells))]
    ev = d["events"]
    ev = ev[ev.equipment_id.isin(eq_scope.equipment_id) & (ev.start_ts <= e + pd.Timedelta(days=1)) & (ev.end_ts >= s)]
    cost = d["cost"]
    cost = cost[cost.equipment_id.isin(eq_scope.equipment_id) & cost.cost_date.between(s, e)]
    wo = d["wo"]
    wo = wo[wo.equipment_id.isin(eq_scope.equipment_id)]
    return dict(prod=p, loss=loss, targets=tg, equipment=eq_scope, events=ev, cost=cost, wo=wo,
                wells=wells, assets=assets)


def headline_kpis(fd: dict, start, end) -> dict:
    p, loss, tg, ev, cost, eq = fd["prod"], fd["loss"], fd["targets"], fd["events"], fd["cost"], fd["equipment"]
    days = max(1, (pd.Timestamp(end) - pd.Timestamp(start)).days + 1)
    actual = float(p.oil_bbl.sum())
    target = float(tg.target_oil_bbl.sum())
    logged = float(loss.lost_oil_bbl.sum())
    unpl = ev[ev.downtime_type == "Unplanned"]
    if len(eq):
        rel = kpis.reliability_table(ev, eq, start, end)
        avail = float(100 * rel.operating_hrs.sum() / rel.calendar_hrs.sum())
        crit = kpis.reliability_table(ev, eq[eq.criticality == "A"], start, end) if (eq.criticality == "A").any() else rel
        crit_avail = float(100 * crit.operating_hrs.sum() / crit.calendar_hrs.sum()) if len(crit) else float("nan")
    else:
        avail = crit_avail = float("nan")
    boe = float(p.boe.sum())
    return dict(
        actual_bbl=actual, target_bbl=target, avg_bopd=actual / days, target_bopd=target / days,
        attainment_pct=kpis.attainment(actual, target), gap_bbl=target - actual, logged_loss_bbl=logged,
        efficiency_pct=kpis.production_efficiency(actual, logged), unexplained_bbl=target - actual - logged,
        n_failures=int(len(unpl)), unplanned_hrs=float(unpl.duration_hrs.sum()), availability_pct=avail,
        critical_availability_pct=crit_avail, cost_usd=float(cost.amount_usd.sum()),
        cost_per_boe=kpis.cost_per_boe(float(cost.amount_usd.sum()), float(p.oil_bbl.sum()), float(p.gas_mscf.sum())),
        water_cut_pct=kpis.water_cut(actual, float(p.water_bbl.sum())), boe=boe,
        repeat_rate_pct=kpis.repeat_failure_rate(ev, 90) if len(unpl) else float("nan"),
    )


def previous_period(f: Filters, d) -> Filters | None:
    """Equal-length period immediately before the selection (for delta chips)."""
    length = (pd.Timestamp(f.end) - pd.Timestamp(f.start)).days + 1
    ps = pd.Timestamp(f.start) - pd.Timedelta(days=length)
    if ps < d["prod"].date.min():
        return None
    return Filters(ps, pd.Timestamp(f.start) - pd.Timedelta(days=1), f.fields, f.assets, f.wells)


def monthly_perf(fd: dict) -> pd.DataFrame:
    p, tg, loss = fd["prod"], fd["targets"], fd["loss"]
    m = p.groupby("month").agg(actual=("oil_bbl", "sum"), water=("water_bbl", "sum"), days=("date", "nunique")).reset_index()
    m = m.merge(tg.groupby("month")["target_oil_bbl"].sum().rename("target").reset_index(), on="month", how="left")
    m = m.merge(loss.groupby("month")["lost_oil_bbl"].sum().rename("loss").reset_index(), on="month", how="left").fillna(0)
    m["actual_bopd"] = m.actual / m.days
    m["target_bopd"] = m.target / m.days
    m["attainment_pct"] = 100 * m.actual / m.target.replace(0, np.nan)
    m["water_cut_pct"] = 100 * m.water / (m.water + m.actual)
    return m


def well_table(fd: dict, d) -> pd.DataFrame:
    p, tg, loss = fd["prod"], fd["targets"], fd["loss"]
    a = p.groupby(["well_id", "well_name", "field_id", "asset_id", "lift_type"]).agg(
        oil_bbl=("oil_bbl", "sum"), water_bbl=("water_bbl", "sum"), on_days=("hours_on", lambda s: s.sum() / 24),
        cal_days=("date", "nunique")).reset_index()
    a = a.merge(tg.groupby("well_id")["target_oil_bbl"].sum().reset_index(), on="well_id", how="left")
    a = a.merge(loss.groupby("well_id")["lost_oil_bbl"].sum().reset_index(), on="well_id", how="left").fillna({"lost_oil_bbl": 0})
    a["attainment_pct"] = 100 * a.oil_bbl / a.target_oil_bbl
    a["uptime_pct"] = 100 * a.on_days / a.cal_days
    a["bopd_on_stream"] = a.oil_bbl / a.on_days.replace(0, np.nan)
    a["water_cut_pct"] = 100 * a.water_bbl / (a.water_bbl + a.oil_bbl)
    a["field"] = a.field_id.map(d["field_names"])
    return a.sort_values("attainment_pct")


def loss_by(fd: dict, d, col: str) -> pd.DataFrame:
    loss = fd["loss"].copy()
    loss["driver"] = np.where(loss.loss_category == "Unplanned Equipment Failure", loss.loss_subcategory + " failure",
                              np.where(loss.loss_category == "Planned Maintenance", "Planned: " + loss.loss_subcategory,
                                       loss.loss_subcategory))
    loss["field"] = loss.field_id.map(d["field_names"])
    g = loss.groupby(col)["lost_oil_bbl"].sum().sort_values(ascending=False).reset_index()
    g["share_pct"] = 100 * g.lost_oil_bbl / g.lost_oil_bbl.sum() if len(g) else []
    g["cumulative_pct"] = g.share_pct.cumsum() if len(g) else []
    return g


def loss_hierarchy(fd: dict, d) -> pd.DataFrame:
    loss = fd["loss"].copy()
    loss["field"] = loss.field_id.map(d["field_names"])
    return loss.groupby(["field", "asset_id", "well_id", "loss_category"])["lost_oil_bbl"].sum().reset_index()


def scenario_calc(base_losses: dict, reductions: dict, target_bbl: float, price: float) -> pd.DataFrame:
    """recovered = baseline loss x reduction%. Linear, no interaction effects."""
    rows = []
    for k, base in base_losses.items():
        r = reductions.get(k, 0) / 100
        rec = base * r
        rows.append(dict(category=k, baseline_loss_bbl=base, reduction_pct=100 * r, recovered_bbl=rec,
                         recovered_bopd=rec / 365, attainment_uplift_pts=100 * rec / target_bbl if target_bbl else np.nan,
                         illustrative_value_usd=rec * price))
    return pd.DataFrame(rows)


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")
