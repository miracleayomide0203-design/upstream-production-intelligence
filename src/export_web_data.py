"""Export compact JSON for the web (HTML) dashboard. Run: python -m src.export_web_data"""
import json
import numpy as np
import pandas as pd
from src import config as C
from src.data_io import load


def T(n):
    return pd.read_csv(C.TABLES / f"{n}.csv")


def r(x, d=1):
    return None if pd.isna(x) else round(float(x), d)


def main():
    t = load()
    w = t["wells"]
    p = t["daily_production"].merge(w[["well_id", "field_id", "asset_id", "lift_type", "well_name"]], on="well_id")
    tg = t["production_targets"].merge(w[["well_id", "field_id"]], on="well_id")
    loss = t["production_losses"]
    months = sorted(p.month.unique())
    fields = t["fields"].field_id.tolist()
    cats = ["Unplanned Equipment Failure", "Third-Party Export Restriction", "Planned Maintenance",
            "Well / Reservoir Intervention", "Weather / Flooding"]
    fm = {}
    for f in fields:
        pf, tf, lf = p[p.field_id == f], tg[tg.field_id == f], loss[loss.field_id == f]
        a = pf.groupby("month").agg(o=("oil_bbl", "sum"), g=("gas_mscf", "sum"), wa=("water_bbl", "sum"), b=("boe", "sum"))
        fm[f] = dict(oil=[r(a.o.get(m, 0), 0) for m in months], water=[r(a.wa.get(m, 0), 0) for m in months],
                     boe=[r(a.b.get(m, 0), 0) for m in months],
                     target=[r(tf[tf.month == m].target_oil_bbl.sum(), 0) for m in months],
                     loss={c: [r(lf[(lf.month == m) & (lf.loss_category == c)].lost_oil_bbl.sum(), 0) for m in months] for c in cats})
    days = [pd.Period(m).days_in_month for m in months]
    # drivers by field-month
    loss = loss.copy()
    loss["driver"] = np.where(loss.loss_category == "Unplanned Equipment Failure", loss.loss_subcategory + " failure",
                              np.where(loss.loss_category == "Planned Maintenance",
                                       ("Planned: " + loss.loss_subcategory).str.replace("Planned: Planned Turnaround", "Planned turnaround"),
                                       loss.loss_subcategory))
    drv = loss.groupby(["field_id", "month", "driver", "loss_category"]).lost_oil_bbl.sum().reset_index()
    drivers = [[a, b, c, d, r(e, 0)] for a, b, c, d, e in drv.itertuples(index=False)]
    # wells by month
    wm = p.groupby(["well_id", "month"]).agg(o=("oil_bbl", "sum"), wa=("water_bbl", "sum"), h=("hours_on", "sum")).reset_index()
    wm = wm.merge(t["production_targets"][["well_id", "month", "target_oil_bbl"]], on=["well_id", "month"])
    wl = loss.groupby(["well_id", "month"]).lost_oil_bbl.sum()
    wells = []
    for row in w.itertuples():
        g = wm[wm.well_id == row.well_id].set_index("month")
        wells.append(dict(id=row.well_id, name=row.well_name, field=row.field_id, asset=row.asset_id, lift=row.lift_type,
                          oil=[r(g.o.get(m, 0), 0) for m in months], tgt=[r(g.target_oil_bbl.get(m, 0), 0) for m in months],
                          water=[r(g.wa.get(m, 0), 0) for m in months], hrs=[r(g.h.get(m, 0), 0) for m in months],
                          loss=[r(wl.get((row.well_id, m), 0), 0) for m in months]))
    # reliability
    eq = t["equipment"]
    ev = t["downtime_events"].merge(eq[["equipment_id", "asset_id"]].rename(columns={"asset_id": "a2"}), on="equipment_id")
    ev = ev.merge(t["assets"][["asset_id", "field_id"]].rename(columns={"asset_id": "a2"}), on="a2")
    un = ev[ev.downtime_type == "Unplanned"].assign(month=lambda d: d.start_ts.dt.to_period("M").astype(str))
    fails = [[a, b, c, d, r(e, 1)] for a, b, c, d, e in
             un.groupby(["field_id", "month", "equipment_class"]).agg(n=("event_id", "size"), h=("duration_hrs", "sum")).reset_index()
             .assign(x=lambda d: d.n).loc[:, ["field_id", "month", "equipment_class", "n", "h"]].itertuples(index=False)]
    rel = T("reliability_by_class")
    km = T("kaplan_meier_by_class")
    wb = T("weibull_by_class")
    bad = T("bad_actor_equipment")
    # cost
    cost = t["maintenance_costs"].merge(t["work_orders"][["wo_id", "wo_type", "equipment_id"]], on="wo_id").merge(
        eq[["equipment_id", "equipment_class", "asset_id"]], on="equipment_id").merge(t["assets"][["asset_id", "field_id"]], on="asset_id")
    cost["month"] = cost.cost_date.dt.to_period("M").astype(str)
    cost = cost[cost.month <= months[-1]]
    costs = [[a, b, c, d, r(e, 0)] for a, b, c, d, e in cost.groupby(["field_id", "month", "wo_type", "equipment_class"]).amount_usd.sum().reset_index().itertuples(index=False)]
    bl = T("backlog_weekly")
    out = dict(
        months=months, days=days, fields={f: n for f, n in zip(t["fields"].field_id, t["fields"].field_name)}, cats=cats,
        fm=fm, drivers=drivers, wells=wells, fails=fails,
        rel=[dict(c=x.equipment_class, n=int(x.n_equipment), f=int(x.n_failures), av=r(x.availability_pct, 2), mtbf=r(x.mtbf_days, 0),
                  mttr=r(x.mttr_hrs, 1), rep=r(x.repeat_failure_rate_pct, 0), dt=r(x.unplanned_downtime_hrs, 0)) for x in rel.itertuples()],
        km={c: [[r(a, 0), r(b, 3)] for a, b in zip(g.t, g.survival)] for c, g in km.groupby("equipment_class")},
        wb=[dict(c=x.equipment_class, b=r(x.beta, 2), lo=r(x.beta_p05, 2), hi=r(x.beta_p95, 2), p=x.pattern.split(":")[0]) for x in wb.itertuples()],
        bad=[dict(tag=x.equipment_tag, c=x.equipment_class, a=x.asset_id, f=int(x.n_failures), dt=r(x.unplanned_downtime_hrs, 0)) for x in bad.itertuples()],
        pdm=json.loads((C.OUTPUTS / "pdm_metrics.json").read_text()),
        pdm_cmp=T("pdm_model_comparison").round(4).to_dict("records"),
        pdm_reg=T("pdm_risk_register").head(15).round(3).fillna("").to_dict("records"),
        pdm_lift=T("pdm_decile_lift").round(3).to_dict("records"),
        pdm_imp=T("pdm_feature_importance").head(8).round(4).to_dict("records"),
        pdm_pr={m: [[r(a, 3), r(b, 3)] for a, b in zip(g.x[::max(1, len(g)//120)], g.y[::max(1, len(g)//120)])]
                for m, g in T("pdm_curves").query("curve=='PR'").groupby("model")},
        costs=costs, backlog=[[x.date, int(x.open_wos), int(x.open_over_30d)] for x in bl.itertuples()],
        fc_hist={s: [[d, r(v, 0)] for d, v in zip(g.date[-120:], g.actual[-120:])] for s, g in T("forecast_history").groupby("series")},
        fc_fwd={s: [[d, r(a, 0), r(b, 0), r(c, 0)] for d, a, b, c in zip(g.date, g.forecast, g.p10, g.p90)] for s, g in T("forecast_forward_28d").groupby("series")},
        fc_met=T("forecast_backtest_metrics").round(2).to_dict("records"),
        fc_h=T("forecast_mae_by_horizon").round(1).to_dict("records"),
        metrics=json.loads((C.OUTPUTS / "metrics.json").read_text()),
        waterfall=T("gap_decomposition_waterfall").round(0).to_dict("records"),
        price=C.ASSUMED_OIL_PRICE_USD,
    )
    s = json.dumps(out, separators=(",", ":"), default=str).replace("NaN", "null")
    (C.ROOT / "web" / "data.json").write_text(s)
    print(len(s) / 1e3, "KB")


if __name__ == "__main__":
    main()
