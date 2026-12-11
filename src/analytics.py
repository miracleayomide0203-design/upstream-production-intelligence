"""Descriptive + diagnostic analytics: KPIs, loss diagnosis, gap decomposition,
reliability (Kaplan-Meier, censored Weibull), PM association, root-cause
regression and downtime-reduction scenarios.

Run:  python -m src.analytics
Writes outputs/tables/*.csv and outputs/metrics.json.

IMPORTANT: every statistical relationship reported here is an ASSOCIATION in
simulated data. Nothing here proves causality.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy import optimize, stats

from src import config as C
from src import kpis
from src.data_io import load

RNG = np.random.default_rng(C.SEED)


def save(df: pd.DataFrame, name: str):
    df.to_csv(C.TABLES / f"{name}.csv", index=False)
    return df


# ------------------------------------------------------------------ KPI summary
def kpi_summary(t):
    p, tg, loss, wells = t["daily_production"], t["production_targets"], t["production_losses"], t["wells"]
    p = p.merge(wells[["well_id", "field_id", "asset_id", "lift_type"]], on="well_id")
    tg = tg.merge(wells[["well_id", "field_id", "asset_id"]], on="well_id")
    out = {}
    for level in ["field_id", "asset_id", "well_id"]:
        a = p.groupby(level).agg(actual_oil_bbl=("oil_bbl", "sum"), gas_mscf=("gas_mscf", "sum"),
                                 water_bbl=("water_bbl", "sum"), on_days=("hours_on", lambda s: s.sum() / 24))
        a["target_oil_bbl"] = tg.groupby(level)["target_oil_bbl"].sum()
        a["logged_loss_bbl"] = loss.groupby(level)["lost_oil_bbl"].sum()
        a = a.fillna({"logged_loss_bbl": 0})
        a["attainment_pct"] = 100 * a.actual_oil_bbl / a.target_oil_bbl
        a["gap_bbl"] = a.target_oil_bbl - a.actual_oil_bbl
        a["efficiency_pct"] = 100 * a.actual_oil_bbl / (a.actual_oil_bbl + a.logged_loss_bbl)
        a["unexplained_gap_bbl"] = a.gap_bbl - a.logged_loss_bbl
        a["water_cut_pct"] = 100 * a.water_bbl / (a.water_bbl + a.actual_oil_bbl)
        a["productivity_bopd_on_stream"] = a.actual_oil_bbl / a.on_days
        out[level] = save(a.reset_index(), f"kpi_by_{level.replace('_id', '')}")
    # monthly company & field
    m = p.groupby(["month", "field_id"]).agg(actual_oil_bbl=("oil_bbl", "sum"), water_bbl=("water_bbl", "sum"),
                                             gas_mscf=("gas_mscf", "sum")).reset_index()
    m = m.merge(tg.groupby(["month", "field_id"])["target_oil_bbl"].sum().reset_index(), on=["month", "field_id"])
    m = m.merge(loss.groupby(["month", "field_id"])["lost_oil_bbl"].sum().rename("logged_loss_bbl").reset_index(),
                on=["month", "field_id"], how="left").fillna({"logged_loss_bbl": 0})
    m["attainment_pct"] = 100 * m.actual_oil_bbl / m.target_oil_bbl
    m["water_cut_pct"] = 100 * m.water_bbl / (m.water_bbl + m.actual_oil_bbl)
    save(m, "monthly_field_performance")
    c = m.groupby("month")[["actual_oil_bbl", "target_oil_bbl", "logged_loss_bbl", "water_bbl", "gas_mscf"]].sum().reset_index()
    c["days"] = pd.PeriodIndex(c["month"], freq="M").days_in_month
    c["actual_bopd"] = c.actual_oil_bbl / c.days
    c["target_bopd"] = c.target_oil_bbl / c.days
    c["attainment_pct"] = 100 * c.actual_oil_bbl / c.target_oil_bbl
    c["water_cut_pct"] = 100 * c.water_bbl / (c.water_bbl + c.actual_oil_bbl)
    save(c, "monthly_company_performance")
    return out, m, c


# ------------------------------------------------------------------ loss diagnosis
def loss_diagnosis(t):
    loss, ev, eq, wells, fields = (t["production_losses"], t["downtime_events"], t["equipment"],
                                   t["wells"], t["fields"])
    loss = loss.merge(ev[["event_id", "equipment_id"]], on="event_id", how="left")
    loss["year"] = np.where(loss.date < "2025-12-01", "Y1 (Dec24-Nov25)", "Y2 (Dec25-Nov26)")
    tot = loss.lost_oil_bbl.sum()
    by_cat = loss.groupby("loss_category")["lost_oil_bbl"].sum().sort_values(ascending=False).reset_index()
    by_cat["share_pct"] = 100 * by_cat.lost_oil_bbl / tot
    save(by_cat, "loss_by_category")
    # driver = equipment class for equipment events, otherwise the event type
    loss["driver"] = np.where(loss.loss_category.isin(["Unplanned Equipment Failure"]),
                              loss.loss_subcategory + " failure",
                              np.where(loss.loss_category == "Planned Maintenance",
                                       "Planned: " + loss.loss_subcategory, loss.loss_subcategory))
    by_drv = loss.groupby(["driver", "loss_category"])["lost_oil_bbl"].sum().sort_values(ascending=False).reset_index()
    by_drv["share_pct"] = 100 * by_drv.lost_oil_bbl / tot
    by_drv["cumulative_pct"] = by_drv.share_pct.cumsum()
    save(by_drv, "loss_pareto_by_driver")
    yoy = loss.pivot_table(index="driver", columns="year", values="lost_oil_bbl", aggfunc="sum").fillna(0)
    yoy["change_bbl"] = yoy.iloc[:, 1] - yoy.iloc[:, 0]
    yoy["change_pct"] = 100 * yoy["change_bbl"] / yoy.iloc[:, 0].replace(0, np.nan)
    save(yoy.sort_values("change_bbl", ascending=False).reset_index(), "loss_yoy_by_driver")
    by_field = loss.merge(fields[["field_id", "field_name"]], on="field_id").pivot_table(
        index="field_name", columns="loss_category", values="lost_oil_bbl", aggfunc="sum").fillna(0)
    save(by_field.reset_index(), "loss_field_by_category")
    by_well = loss.groupby(["well_id", "field_id"])["lost_oil_bbl"].sum().sort_values(ascending=False).reset_index()
    by_well = by_well.merge(wells[["well_id", "well_name", "lift_type"]], on="well_id")
    save(by_well, "loss_by_well")
    by_eq = (loss.dropna(subset=["equipment_id"]).groupby("equipment_id")["lost_oil_bbl"].sum()
             .sort_values(ascending=False).reset_index()
             .merge(eq[["equipment_id", "equipment_tag", "equipment_class", "asset_id"]], on="equipment_id"))
    save(by_eq, "loss_by_equipment")
    hier = loss.merge(fields[["field_id", "field_name"]], on="field_id").groupby(
        ["field_name", "asset_id", "well_id", "loss_category"])["lost_oil_bbl"].sum().reset_index()
    save(hier, "loss_hierarchy")
    return by_cat, by_drv, yoy, by_eq


def gap_decomposition(t, company_monthly):
    """target - actual = (target - test-based potential)        [plan / reservoir variance]
                        + logged losses by category             [recorded deferment]
                        + (test potential - actual - logged)    [unlogged loss + allocation error]
    Test-based potential: well-test oil rate, linearly interpolated per well across days."""
    p, ft = t["daily_production"], t["fluid_measurements"]
    pot = []
    for w, g in ft.sort_values("test_date").groupby("well_id"):
        days = p.loc[p.well_id == w, "date"].sort_values()
        s = pd.Series(g.oil_rate_bopd.values, index=g.test_date.values)
        s = s[~s.index.duplicated()].reindex(s.index.union(days)).interpolate(method="time").ffill().bfill()
        pot.append(pd.DataFrame({"well_id": w, "date": days.values, "test_potential_bopd": s.reindex(days).values}))
    pot = pd.concat(pot)
    save(pot.assign(month=pot.date.dt.to_period("M").astype(str)).groupby(["well_id", "month"])
         ["test_potential_bopd"].sum().rename("test_potential_bbl").reset_index(), "test_potential_well_month")
    loss_cat = t["production_losses"].groupby("loss_category")["lost_oil_bbl"].sum()
    target = company_monthly.target_oil_bbl.sum()
    actual = company_monthly.actual_oil_bbl.sum()
    test_pot = pot.test_potential_bopd.sum()
    rows = [("Business-plan target", target, "total"),
            ("Plan vs test potential (decline / plan optimism)", target - test_pot, "delta")]
    for k, v in loss_cat.sort_values(ascending=False).items():
        rows.append((k, v, "delta"))
    rows.append(("Unlogged loss & allocation variance", test_pot - actual - loss_cat.sum(), "delta"))
    rows.append(("Actual production", actual, "total"))
    wf = pd.DataFrame(rows, columns=["component", "bbl", "kind"])
    wf["share_of_gap_pct"] = np.where(wf.kind == "delta", 100 * wf.bbl / (target - actual), np.nan)
    save(wf, "gap_decomposition_waterfall")
    # yearly version: shows how the plan variance grows in year 2
    pot["month"] = pot.date.dt.to_period("M").astype(str)
    pm = pot.groupby("month")["test_potential_bopd"].sum().rename("test_potential_bbl")
    cm = company_monthly.set_index("month").join(pm)
    cm["plan_variance_bbl"] = cm.target_oil_bbl - cm.test_potential_bbl
    cm["unlogged_bbl"] = cm.test_potential_bbl - cm.actual_oil_bbl - cm.logged_loss_bbl
    save(cm.reset_index()[["month", "target_oil_bbl", "test_potential_bbl", "actual_oil_bbl", "logged_loss_bbl",
                           "plan_variance_bbl", "unlogged_bbl"]], "gap_decomposition_monthly")
    return wf


# ------------------------------------------------------------------ reliability
def kaplan_meier(durations, observed):
    d = np.asarray(durations, float)
    o = np.asarray(observed, bool)
    order = np.argsort(d)
    d, o = d[order], o[order]
    times = np.unique(d[o])
    s, surv, lo, hi, var_acc = 1.0, [], [], [], 0.0
    for tt in times:
        at_risk = (d >= tt).sum()
        ev = ((d == tt) & o).sum()
        s *= 1 - ev / at_risk
        if at_risk > ev:
            var_acc += ev / (at_risk * (at_risk - ev))
        se = s * np.sqrt(var_acc)
        surv.append(s)
        lo.append(max(0, s - 1.96 * se))
        hi.append(min(1, s + 1.96 * se))
    return pd.DataFrame({"t": np.r_[0, times], "survival": np.r_[1, surv], "lo": np.r_[1, lo], "hi": np.r_[1, hi]})


def weibull_mle(durations, observed):
    t = np.asarray(durations, float)
    o = np.asarray(observed, bool)
    t = np.maximum(t, 0.5)

    def nll(theta):
        b, e = np.exp(theta)
        z = t / e
        return -(np.sum(o * (np.log(b / e) + (b - 1) * np.log(z))) - np.sum(z ** b))

    res = optimize.minimize(nll, x0=[0.0, np.log(np.mean(t) + 1)], method="Nelder-Mead")
    b, e = np.exp(res.x)
    return float(b), float(e)


def renewal_intervals(ev, eq, end):
    """Time from each repair completion to the next failure on the same unit (days).
    Interval after the last repair is right-censored at the end of the window.
    Assumes repair restores the unit to as-good-as-new (renewal)."""
    f = ev[ev.downtime_type == "Unplanned"].sort_values(["equipment_id", "start_ts"])
    rows = []
    for e_id, g in f.groupby("equipment_id"):
        ends, starts = g.end_ts.values, g.start_ts.values
        for k in range(len(g)):
            nxt = starts[k + 1] if k + 1 < len(g) else None
            if nxt is not None:
                rows.append((e_id, (nxt - ends[k]) / np.timedelta64(1, "D"), True))
            else:
                rows.append((e_id, (np.datetime64(end) - ends[k]) / np.timedelta64(1, "D"), False))
    r = pd.DataFrame(rows, columns=["equipment_id", "days", "observed"])
    r = r[r.days > 0].merge(eq[["equipment_id", "equipment_class"]], on="equipment_id")
    return r


def reliability(t):
    ev, eq = t["downtime_events"], t["equipment"]
    rel = kpis.reliability_table(ev, eq, C.START_DATE, C.END_DATE)
    rel = rel.sort_values("unplanned_downtime_hrs", ascending=False)
    save(rel, "reliability_by_class")
    rel_eq = kpis.reliability_table(ev, eq, C.START_DATE, C.END_DATE, by="equipment_id").merge(
        eq[["equipment_id", "equipment_tag", "equipment_class", "asset_id", "criticality"]], on="equipment_id")
    save(rel_eq.sort_values(["n_failures", "unplanned_downtime_hrs"], ascending=False), "reliability_by_equipment")
    # bad actors: >= 3 failures, or failure rate >= 2x class median
    # bad actor: >= 3 failures in the window AND >= 2x its class mean failure count
    cls_mean = rel_eq.groupby("equipment_class")["n_failures"].transform("mean")
    rel_eq["bad_actor"] = (rel_eq.n_failures >= 3) & (rel_eq.n_failures >= 2 * cls_mean)
    bad = rel_eq[rel_eq.bad_actor].sort_values("unplanned_downtime_hrs", ascending=False)
    save(bad, "bad_actor_equipment")
    # survival
    iv = renewal_intervals(ev, eq, pd.Timestamp(C.END_DATE) + pd.Timedelta(days=1))
    save(iv, "renewal_intervals")
    km_rows, wb_rows = [], []
    for cls, g in iv.groupby("equipment_class"):
        km = kaplan_meier(g.days, g.observed)
        km["equipment_class"] = cls
        km_rows.append(km)
        if g.observed.sum() >= 8:
            b, e = weibull_mle(g.days, g.observed)
            boots = []
            for _ in range(300):
                s = g.sample(len(g), replace=True, random_state=int(RNG.integers(1e9)))
                if s.observed.sum() >= 4:
                    boots.append(weibull_mle(s.days, s.observed)[0])
            lo, hi = np.percentile(boots, [5, 95])
            wb_rows.append(dict(equipment_class=cls, n_intervals=len(g), n_failures=int(g.observed.sum()),
                                beta=b, beta_p05=lo, beta_p95=hi, eta_days=e,
                                pattern="Wear-out (beta>1): time-based PM can help" if lo > 1 else
                                ("Infant mortality (beta<1)" if hi < 1 else
                                 "Random / inconclusive: favour condition monitoring")))
        else:
            wb_rows.append(dict(equipment_class=cls, n_intervals=len(g), n_failures=int(g.observed.sum()),
                                beta=np.nan, beta_p05=np.nan, beta_p95=np.nan, eta_days=np.nan,
                                pattern="Too few observed failures (<8) for a stable fit"))
    km_all = pd.concat(km_rows)
    save(km_all, "kaplan_meier_by_class")
    wb = save(pd.DataFrame(wb_rows), "weibull_by_class")
    # failure-rate trend Y1 vs Y2 (conditional binomial exact test for Poisson rate ratio)
    f = ev[ev.downtime_type == "Unplanned"]
    y2 = (f.start_ts >= "2025-12-01").sum()
    y1 = (f.start_ts < "2025-12-01").sum()
    test = stats.binomtest(int(y2), int(y1 + y2), 0.5)
    ci = test.proportion_ci(0.95)
    trend = dict(failures_y1=int(y1), failures_y2=int(y2), rate_ratio=float(y2 / y1),
                 rr_ci_low=float(ci.low / (1 - ci.low)), rr_ci_high=float(ci.high / (1 - ci.high)),
                 p_value=float(test.pvalue))
    mf = f.assign(month=f.start_ts.dt.to_period("M").astype(str)).merge(eq[["equipment_id"]], on="equipment_id")
    save(mf.groupby(["month", "equipment_class"]).size().rename("failures").reset_index(), "failures_by_month_class")
    return rel, rel_eq, bad, km_all, wb, trend


def pm_overdue_association(t):
    """Failure incidence on equipment-days while a PM is overdue (>7 days past due)
    vs. other days, for equipment classes that have a PM programme."""
    wo, ev, eq = t["work_orders"], t["downtime_events"], t["equipment"]
    pm = wo[wo.wo_type == "Preventive"].copy()
    pm_eq = eq[eq.pm_interval_days.notna()]
    end = pd.Timestamp(C.END_DATE)
    days = pd.date_range(C.START_DATE, C.END_DATE)
    overdue = {e: np.zeros(len(days), bool) for e in pm_eq.equipment_id}
    for r in pm.itertuples():
        if r.equipment_id not in overdue:
            continue
        od_start = r.scheduled_date + pd.Timedelta(days=7)
        if pd.notna(r.actual_start_ts):
            od_end = r.actual_start_ts
        elif pd.notna(getattr(r, "cancelled_ts", pd.NaT)):
            od_end = r.cancelled_ts
        else:
            od_end = end
        if od_end > od_start:
            a = max(0, (od_start - days[0]).days)
            b = min(len(days), (od_end.normalize() - days[0]).days + 1)
            overdue[r.equipment_id][a:b] = True
    f = ev[(ev.downtime_type == "Unplanned") & ev.equipment_id.isin(overdue)]
    rows = []
    for cls, g_eq in pm_eq.groupby("equipment_class"):
        od_days = sum(overdue[e].sum() for e in g_eq.equipment_id)
        ok_days = len(g_eq) * len(days) - od_days
        ff = f[f.equipment_id.isin(g_eq.equipment_id)]
        fi = ((ff.start_ts.dt.normalize() - days[0]).dt.days).clip(0, len(days) - 1)
        od_fail = sum(overdue[e][i] for e, i in zip(ff.equipment_id, fi))
        rows.append(dict(equipment_class=cls, overdue_eq_days=int(od_days), overdue_failures=int(od_fail),
                         ontime_eq_days=int(ok_days), ontime_failures=int(len(ff) - od_fail)))
    a = pd.DataFrame(rows)
    a["rate_overdue_per_1000d"] = 1000 * a.overdue_failures / a.overdue_eq_days.replace(0, np.nan)
    a["rate_ontime_per_1000d"] = 1000 * a.ontime_failures / a.ontime_eq_days
    save(a, "pm_overdue_association")
    x1, n1 = a.overdue_failures.sum(), a.overdue_eq_days.sum()
    x0, n0 = a.ontime_failures.sum(), a.ontime_eq_days.sum()
    test = stats.binomtest(int(x1), int(x1 + x0), n1 / (n1 + n0))
    ci = test.proportion_ci(0.95)
    to_rr = lambda p: (p / (1 - p)) * (n0 / n1)
    pm_compliance_by_year = {}
    for y, (s, e) in {"Y1": ("2024-12-01", "2025-11-30"), "Y2": ("2025-12-01", "2026-11-30")}.items():
        sub = wo[(wo.scheduled_date >= s) & (wo.scheduled_date <= e)]
        pm_compliance_by_year[y] = kpis.pm_compliance(sub)
    return dict(rate_ratio=float((x1 / n1) / (x0 / n0)), rr_ci_low=float(to_rr(ci.low)),
                rr_ci_high=float(to_rr(ci.high)), p_value=float(test.pvalue),
                overdue_failures=int(x1), overdue_eq_days=int(n1), ontime_failures=int(x0), ontime_eq_days=int(n0),
                pm_compliance_pct=pm_compliance_by_year)


# ------------------------------------------------------------------ maintenance
def maintenance(t, company_monthly):
    cost, wo, eq, p = t["maintenance_costs"], t["work_orders"], t["equipment"], t["daily_production"]
    c = cost.merge(wo[["wo_id", "wo_type", "equipment_id"]], on="wo_id").merge(
        eq[["equipment_id", "equipment_class", "asset_id"]], on="equipment_id")
    c["month"] = c.cost_date.dt.to_period("M").astype(str)
    save(c.groupby(["month", "wo_type"])["amount_usd"].sum().reset_index(), "cost_by_month_wotype")
    by_cls = c.groupby(["equipment_class", "wo_type"])["amount_usd"].sum().unstack(fill_value=0)
    by_cls["total_usd"] = by_cls.sum(axis=1)
    by_cls = by_cls.sort_values("total_usd", ascending=False).reset_index()
    save(by_cls, "cost_by_class")
    save(c.groupby("cost_type")["amount_usd"].sum().sort_values(ascending=False).reset_index(), "cost_by_type")
    in_window = c[c.cost_date <= C.END_DATE]
    boe = p.boe.sum()
    pm_m = p.groupby("month")["boe"].sum()
    cm = in_window.groupby("month")["amount_usd"].sum().to_frame().join(pm_m)
    cm["cost_per_boe"] = cm.amount_usd / cm.boe
    save(cm.reset_index(), "cost_per_boe_monthly")
    corrective = c[c.wo_type == "Corrective"].amount_usd.sum()
    planned = c[c.wo_type == "Preventive"].amount_usd.sum()
    # backlog
    dates = pd.date_range(C.START_DATE, C.END_DATE, freq="W-SUN")
    crew_capacity = 3 * 40 * 0.25  # 3 crews x 40 h x 25% available for non-urgent work (assumption)
    bl = kpis.backlog_series(wo, dates, crew_capacity)
    save(bl, "backlog_weekly")
    return dict(total_cost_usd=float(c.amount_usd.sum()), cost_in_window_usd=float(in_window.amount_usd.sum()),
                cost_per_boe=float(in_window.amount_usd.sum() / boe),
                corrective_share_pct=float(100 * corrective / c.amount_usd.sum()),
                preventive_share_pct=float(100 * planned / c.amount_usd.sum()),
                esp_cost_share_pct=float(100 * c[c.equipment_class == "ESP"].amount_usd.sum() / c.amount_usd.sum()),
                backlog_start=bl.iloc[0].to_dict(), backlog_end=bl.iloc[-1].to_dict(),
                backlog_crew_capacity_hrs_per_week=crew_capacity,
                cost_y1=float(c[c.cost_date < "2025-12-01"].amount_usd.sum()),
                cost_y2=float(c[(c.cost_date >= "2025-12-01") & (c.cost_date <= C.END_DATE)].amount_usd.sum()))


# ------------------------------------------------------------------ root cause regression
def root_cause(t):
    """Well-month panel. Response: logged + unexplained shortfall rate
    (target - actual) / target x 100. Predictors are operational exposures.
    OLS on standardised predictors -> comparable coefficients; 95% CIs from a
    cluster bootstrap by well (well-months are not independent)."""
    p, tg, wells, eq, ev, ope, ft = (t["daily_production"], t["production_targets"], t["wells"], t["equipment"],
                                     t["downtime_events"], t["operational_events"], t["fluid_measurements"])
    pm = p.groupby(["well_id", "month"]).agg(actual=("oil_bbl", "sum"), water=("water_bbl", "sum")).reset_index()
    df = pm.merge(tg[["well_id", "month", "target_oil_bbl"]], on=["well_id", "month"]).merge(
        wells[["well_id", "asset_id", "lift_type", "field_id"]], on="well_id")
    df["shortfall_pct"] = 100 * (df.target_oil_bbl - df.actual) / df.target_oil_bbl
    df["water_cut_pct"] = 100 * df.water / (df.water + df.actual)
    e = ev.merge(eq[["equipment_id", "equipment_class", "well_id"]].rename(columns={"well_id": "eq_well"}),
                 on="equipment_id", suffixes=("", "_eq"))
    e["month"] = e.start_ts.dt.to_period("M").astype(str)
    un = e[e.downtime_type == "Unplanned"]
    well_eq = un[un.eq_well.notna()].groupby(["eq_well", "month"])["duration_hrs"].sum().rename("well_equip_failure_hrs")
    fac = un[un.eq_well.isna()]
    fac_h = fac.groupby(["asset_id", "month"])["duration_hrs"].sum().rename("facility_equip_failure_hrs")
    pl = e[e.downtime_type == "Planned"].groupby(["asset_id", "month"])["duration_hrs"].sum().rename("planned_maint_hrs_asset")
    ope = ope.assign(month=ope.start_ts.dt.to_period("M").astype(str))
    exp_h = ope[ope.event_type == "Third-Party Export Restriction"].groupby(["asset_id", "month"])["duration_hrs"].sum().rename("export_restriction_hrs")
    wx_h = ope[ope.event_type == "Weather / Flooding"].groupby(["asset_id", "month"])["duration_hrs"].sum().rename("weather_hrs")
    iv_h = ope[ope.event_type == "Well / Reservoir Intervention"].groupby(["well_id", "month"])["duration_hrs"].sum().rename("well_intervention_hrs")
    df = df.merge(well_eq, left_on=["well_id", "month"], right_index=True, how="left")
    for s in (fac_h, pl, exp_h, wx_h):
        df = df.merge(s, left_on=["asset_id", "month"], right_index=True, how="left")
    df = df.merge(iv_h, left_on=["well_id", "month"], right_index=True, how="left")
    sand = ft.assign(month=ft.test_date.dt.to_period("M").astype(str)).groupby(["well_id", "month"])["sand_ppm"].mean()
    df = df.merge(sand.rename("sand_ppm"), left_on=["well_id", "month"], right_index=True, how="left")
    df["sand_ppm"] = df.groupby("well_id")["sand_ppm"].transform(lambda s: s.ffill().bfill())
    df["month_index"] = pd.PeriodIndex(df.month, freq="M").astype("int64") - pd.Period(C.START_DATE[:7], "M").ordinal
    feats = ["well_equip_failure_hrs", "facility_equip_failure_hrs", "planned_maint_hrs_asset",
             "export_restriction_hrs", "weather_hrs", "well_intervention_hrs", "water_cut_pct", "sand_ppm", "month_index"]
    df[feats] = df[feats].fillna(0)
    for lt in ["ESP", "Gas Lift", "Rod Pump"]:
        df[f"lift_{lt.replace(' ', '_')}"] = (df.lift_type == lt).astype(float)
        feats.append(f"lift_{lt.replace(' ', '_')}")
    save(df, "rca_well_month_panel")
    X = df[feats].values
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1
    Z = (X - mu) / sd
    y = df.shortfall_pct.values

    def fit(Zm, yv):
        A = np.c_[np.ones(len(Zm)), Zm]
        beta, *_ = np.linalg.lstsq(A, yv, rcond=None)
        return beta

    b = fit(Z, y)
    resid = y - np.c_[np.ones(len(Z)), Z] @ b
    r2 = 1 - resid.var() / y.var()
    wells_u = df.well_id.unique()
    boots = []
    groups = {w: np.where(df.well_id.values == w)[0] for w in wells_u}
    for _ in range(500):
        s = RNG.choice(wells_u, len(wells_u), replace=True)
        idx = np.concatenate([groups[w] for w in s])
        boots.append(fit(Z[idx], y[idx]))
    boots = np.array(boots)
    lo, hi = np.percentile(boots, [2.5, 97.5], axis=0)
    # drop-column importance (decrease in R^2)
    drop = []
    for k in range(len(feats)):
        Zk = np.delete(Z, k, axis=1)
        bk = fit(Zk, y)
        rk = y - np.c_[np.ones(len(Zk)), Zk] @ bk
        drop.append(r2 - (1 - rk.var() / y.var()))
    res = pd.DataFrame(dict(feature=feats, std_coef=b[1:], ci_low=lo[1:], ci_high=hi[1:], r2_drop=drop,
                            per_unit_effect=b[1:] / sd))
    res["significant_95"] = (res.ci_low > 0) | (res.ci_high < 0)
    res = res.sort_values("r2_drop", ascending=False)
    save(res, "rca_regression")
    return res, float(r2), len(df)


# ------------------------------------------------------------------ scenarios
def scenarios(t, company_monthly):
    loss = t["production_losses"]
    last12 = loss[loss.date >= "2025-12-01"]
    actual12 = company_monthly[company_monthly.month >= "2025-12"].actual_oil_bbl.sum()
    target12 = company_monthly[company_monthly.month >= "2025-12"].target_oil_bbl.sum()
    sel = {
        "ESP failures": last12[(last12.loss_category == "Unplanned Equipment Failure") & (last12.loss_subcategory == "ESP")],
        "Gas compressor failures": last12[(last12.loss_category == "Unplanned Equipment Failure") & (last12.loss_subcategory == "Gas Compressor")],
        "All unplanned equipment failures": last12[last12.loss_category == "Unplanned Equipment Failure"],
        "Third-party export restrictions": last12[last12.loss_category == "Third-Party Export Restriction"],
        "Planned maintenance deferment": last12[last12.loss_category == "Planned Maintenance"],
        "Well / reservoir interventions": last12[last12.loss_category == "Well / Reservoir Intervention"],
    }
    rows = []
    for name, d in sel.items():
        base = d.lost_oil_bbl.sum()
        for r in (5, 10, 15, 20):
            rec = base * r / 100
            rows.append(dict(scenario=name, reduction_pct=r, baseline_loss_bbl_12m=base, recovered_bbl_12m=rec,
                             recovered_bopd=rec / 365, attainment_uplift_pts=100 * rec / target12,
                             illustrative_gross_value_usd=rec * C.ASSUMED_OIL_PRICE_USD))
    sc = pd.DataFrame(rows)
    save(sc, "scenario_downtime_reduction")
    return sc, dict(actual_12m=float(actual12), target_12m=float(target12),
                    attainment_12m=float(100 * actual12 / target12))


def ground_truth_check(wb, pm_assoc):
    gt = json.loads((C.MODELS / "ground_truth.json").read_text())
    rows = []
    for r in wb.dropna(subset=["beta"]).itertuples():
        tr = gt["class_truth"][r.equipment_class]
        rows.append(dict(item=f"Weibull beta - {r.equipment_class}", true=tr["beta"], estimated=round(r.beta, 2),
                         ci=f"[{r.beta_p05:.2f}, {r.beta_p95:.2f}]",
                         note="Renewal fit; PM age resets mean estimate is not a pure lifetime beta"))
    rows.append(dict(item="Overdue-PM hazard multiplier (wear-out classes)", true=gt["overdue_hazard_mult"],
                     estimated=round(pm_assoc["rate_ratio"], 2),
                     ci=f"[{pm_assoc['rr_ci_low']:.2f}, {pm_assoc['rr_ci_high']:.2f}]",
                     note="Pooled across all PM classes incl. random-failure classes (dilutes effect)"))
    return save(pd.DataFrame(rows), "ground_truth_recovery")


def _json_default(o):
    if isinstance(o, (pd.Timestamp,)):
        return o.strftime("%Y-%m-%d")
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return float(o)


def main():
    t = load()
    kpi, field_month, cm = kpi_summary(t)
    by_cat, by_drv, yoy, by_eq = loss_diagnosis(t)
    wf = gap_decomposition(t, cm)
    rel, rel_eq, bad, km, wb, trend = reliability(t)
    pm_assoc = pm_overdue_association(t)
    mnt = maintenance(t, cm)
    rca, r2, n_rca = root_cause(t)
    sc, sc_base = scenarios(t, cm)
    gtc = ground_truth_check(wb, pm_assoc)
    p, ev = t["daily_production"], t["downtime_events"]
    unpl = ev[ev.downtime_type == "Unplanned"]
    y1 = cm[cm.month < "2025-12"]
    y2 = cm[cm.month >= "2025-12"]
    metrics = dict(
        disclaimer=C.DISCLAIMER,
        period=dict(start=C.START_DATE, end=C.END_DATE, days=int(p.date.nunique()), n_wells=int(p.well_id.nunique()),
                    n_equipment=int(len(t["equipment"])), n_daily_records=int(len(p))),
        production=dict(actual_oil_bbl=float(cm.actual_oil_bbl.sum()), target_oil_bbl=float(cm.target_oil_bbl.sum()),
                        attainment_pct=float(100 * cm.actual_oil_bbl.sum() / cm.target_oil_bbl.sum()),
                        attainment_y1_pct=float(100 * y1.actual_oil_bbl.sum() / y1.target_oil_bbl.sum()),
                        attainment_y2_pct=float(100 * y2.actual_oil_bbl.sum() / y2.target_oil_bbl.sum()),
                        avg_bopd=float(cm.actual_oil_bbl.sum() / p.date.nunique()),
                        avg_bopd_y1=float(y1.actual_oil_bbl.sum() / 365), avg_bopd_y2=float(y2.actual_oil_bbl.sum() / 365),
                        gap_bbl=float(cm.target_oil_bbl.sum() - cm.actual_oil_bbl.sum()),
                        logged_loss_bbl=float(cm.logged_loss_bbl.sum()),
                        efficiency_pct=float(100 * cm.actual_oil_bbl.sum() / (cm.actual_oil_bbl.sum() + cm.logged_loss_bbl.sum())),
                        water_cut_start_pct=float(cm.water_cut_pct.iloc[0]), water_cut_end_pct=float(cm.water_cut_pct.iloc[-1]),
                        total_gas_mscf=float(p.gas_mscf.sum()), total_boe=float(p.boe.sum())),
        losses=dict(by_category={r.loss_category: float(r.lost_oil_bbl) for r in by_cat.itertuples()},
                    top_drivers=by_drv.head(8)[["driver", "lost_oil_bbl", "share_pct"]].to_dict("records"),
                    waterfall=wf[["component", "bbl", "share_of_gap_pct"]].to_dict("records")),
        reliability=dict(n_failures=int(len(unpl)), unplanned_downtime_hrs=float(unpl.duration_hrs.sum()),
                         repeat_failure_rate_pct=float(kpis.repeat_failure_rate(ev, 90)),
                         fleet_availability_pct=float(100 * rel.operating_hrs.sum() / rel.calendar_hrs.sum()),
                         failure_trend=trend, n_bad_actors=int(len(bad)),
                         bad_actor_failure_share_pct=float(100 * bad.n_failures.sum() / len(unpl)),
                         bad_actor_share_of_fleet_pct=float(100 * len(bad) / len(t["equipment"]))),
        pm=pm_assoc, maintenance=mnt,
        rca=dict(r2=r2, n_obs=n_rca, top=rca.head(6)[["feature", "std_coef", "ci_low", "ci_high", "r2_drop"]].to_dict("records")),
        scenario_base=sc_base,
    )
    (C.OUTPUTS / "metrics.json").write_text(json.dumps(metrics, indent=2, default=_json_default))
    print(json.dumps({k: metrics[k] for k in ("production", "reliability", "pm", "rca")}, indent=1, default=_json_default)[:5000])
    print(gtc.to_string())
    print(wb.to_string())
    print(rel[["equipment_class", "n_failures", "availability_pct", "mtbf_days", "mttr_hrs", "repeat_failure_rate_pct"]].to_string())
    print(wf.to_string())


if __name__ == "__main__":
    main()
