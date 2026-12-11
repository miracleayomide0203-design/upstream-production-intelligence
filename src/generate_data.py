"""Reproducible synthetic data generator for the Upstream Production & Asset
Reliability Intelligence Platform.

ALL DATA IS SYNTHETIC. Run:  python -m src.generate_data

Design principles
-----------------
* One fixed seed (config.SEED) -> byte-identical outputs on every run.
* Physically motivated mechanisms, not hand-drawn correlations:
    - well potential follows Arps hyperbolic decline; water cut rises over time;
    - equipment fails from a daily Weibull hazard (age since last renewal);
    - preventive maintenance (PM) partially resets age; overdue PM raises hazard;
    - production loss = potential x impact fraction x hours affected;
    - a share of failures shows sensor drift before failure (not all do).
* Some small trips are deliberately NOT logged -> realistic "unexplained" losses.
* Raw files contain injected data-quality defects (documented in
  data/raw/_injected_defects.json) that the cleaning step must detect and fix.
* The generator's true parameters are written to models/ground_truth.json so QA
  can check whether the analytics recover them. They are never used as model
  inputs.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from src import config as C

RNG = np.random.default_rng(C.SEED)
DATES = pd.date_range(C.START_DATE, C.END_DATE, freq="D")
N_DAYS = len(DATES)
T0 = DATES[0]


def ts(day_float: float) -> pd.Timestamp:
    """Convert a fractional day offset into a timestamp rounded to the minute."""
    return (T0 + pd.to_timedelta(day_float, unit="D")).round("min")


# --------------------------------------------------------------------------- masters
FIELDS = [
    # id, name, environment, basin, discovery year, operator share
    ("F01", "Aurora", "Onshore", "Kestrel Basin North", 1987, 0.60),
    ("F02", "Boreal", "Swamp", "Kestrel Basin Central", 1994, 0.55),
    ("F03", "Cobalt", "Shallow Offshore", "Kestrel Shelf", 2009, 0.45),
    ("F04", "Dunmore", "Onshore", "Kestrel Basin South", 2001, 1.00),
]
ASSETS = [
    # id, field, name, type, commission year, n_wells, lift mix
    ("A01", "F01", "Aurora Central Processing Facility", "CPF", 1992, 5, ["ESP"] * 4 + ["Natural Flow"]),
    ("A02", "F01", "Aurora North Flow Station", "Flow Station", 1998, 4, ["ESP", "ESP", "Rod Pump", "Rod Pump"]),
    ("A03", "F02", "Boreal Flow Station 1", "Flow Station", 1997, 4, ["Gas Lift"] * 3 + ["Natural Flow"]),
    ("A04", "F02", "Boreal Flow Station 2", "Flow Station", 2003, 4, ["Gas Lift"] * 4),
    ("A05", "F03", "Cobalt Production Platform", "Offshore Platform", 2012, 4, ["Natural Flow", "Natural Flow", "Gas Lift", "Gas Lift"]),
    ("A06", "F04", "Dunmore Flow Station", "Flow Station", 2005, 3, ["ESP", "Rod Pump", "Rod Pump"]),
]

# Equipment reliability truth: Weibull shape (beta), scale (eta, days),
# repair-time lognormal (median hours, sigma), share of failures with precursor,
# PM interval (days, None = no PM), PM duration hours.
CLASS_TRUTH = {
    "ESP":                  dict(beta=1.6, eta=420, rep_med=110, rep_sig=0.45, precursor=0.75, pm=None, pm_hrs=0),
    "Gas Lift System":      dict(beta=1.1, eta=520, rep_med=16, rep_sig=0.50, precursor=0.40, pm=180, pm_hrs=6),
    "Rod Pump Unit":        dict(beta=1.4, eta=300, rep_med=28, rep_sig=0.50, precursor=0.60, pm=90, pm_hrs=8),
    "Wellhead & Choke":     dict(beta=1.0, eta=950, rep_med=9, rep_sig=0.50, precursor=0.25, pm=180, pm_hrs=4),
    "Gas Compressor":       dict(beta=1.3, eta=160, rep_med=34, rep_sig=0.55, precursor=0.70, pm=60, pm_hrs=10),
    "Production Separator": dict(beta=1.0, eta=720, rep_med=12, rep_sig=0.50, precursor=0.30, pm=365, pm_hrs=24),
    "Crude Export Pump":    dict(beta=1.5, eta=270, rep_med=20, rep_sig=0.50, precursor=0.65, pm=90, pm_hrs=8),
    "Power Generator":      dict(beta=1.2, eta=230, rep_med=15, rep_sig=0.55, precursor=0.60, pm=90, pm_hrs=10),
    "Water Injection Pump": dict(beta=1.4, eta=290, rep_med=22, rep_sig=0.50, precursor=0.60, pm=90, pm_hrs=8),
    "Control System":       dict(beta=0.9, eta=420, rep_med=4, rep_sig=0.60, precursor=0.15, pm=180, pm_hrs=0),
}
FAILURE_MODES = {
    "ESP": ["Motor burnout", "Cable / penetrator failure", "Pump wear (sand)", "Seal section failure", "Gas lock"],
    "Gas Lift System": ["Valve stuck open", "Valve leaking", "Injection line restriction"],
    "Rod Pump Unit": ["Rod string parted", "Gearbox failure", "Stuffing box leak", "Pump stuck (sand)"],
    "Wellhead & Choke": ["Choke erosion", "Valve seal leak", "Actuator failure"],
    "Gas Compressor": ["Valve failure", "Bearing failure", "Dry gas seal leak", "High vibration trip", "Lube oil system"],
    "Production Separator": ["Level control failure", "Relief valve lift", "Internal fouling"],
    "Crude Export Pump": ["Mechanical seal leak", "Bearing failure", "Impeller wear", "Coupling failure"],
    "Power Generator": ["Fuel system fault", "Governor fault", "Over-temperature trip", "Starter failure"],
    "Water Injection Pump": ["Mechanical seal leak", "Bearing failure", "Cavitation damage"],
    "Control System": ["PLC fault", "Spurious trip", "Network / comms failure", "Sensor failure"],
}
MANUFACTURERS = ["Vendor A", "Vendor B", "Vendor C", "Vendor D"]

# Production impact of an equipment outage (fraction of affected wells' potential lost).
# scope: 'well' = own well; 'asset_all' = all wells at asset; 'asset_lift:X' = wells with lift X.
IMPACT = {
    "ESP": ("well", 1.00),
    "Gas Lift System": ("well", 0.60),
    "Rod Pump Unit": ("well", 1.00),
    "Wellhead & Choke": ("well", 1.00),
    "Gas Compressor": ("asset_lift:Gas Lift", 0.40),
    "Production Separator": ("asset_all", 0.50),
    "Crude Export Pump": ("asset_all", 0.30),
    "Power Generator": ("asset_lift:ESP|Rod Pump", 0.50),
    "Water Injection Pump": ("asset_all", 0.00),   # no immediate deferment
    "Control System": ("asset_all", 1.00),
}

LATE_PM_PROB = {1: 0.12, 2: 0.24}          # scenario assumption: crew constraints in year 2
OVERDUE_HAZARD_MULT = 1.5
PM_AGE_RESET = 0.4                           # imperfect maintenance: age *= 0.4 after PM
BAD_ACTOR_SHARE = 0.10
BAD_ACTOR_ETA_MULT = 0.5


def build_masters():
    fields = pd.DataFrame(FIELDS, columns=["field_id", "field_name", "environment", "basin",
                                           "discovery_year", "working_interest"])
    assets, wells = [], []
    wn = 1
    for aid, fid, name, atype, yr, n, lifts in ASSETS:
        cap = 0
        for i in range(n):
            lift = lifts[i]
            env = fields.set_index("field_id").loc[fid, "environment"]
            qi = float(RNG.uniform(500, 2100) * (1.25 if env == "Shallow Offshore" else 1.0))
            di = float(RNG.uniform(0.10, 0.28))          # nominal annual decline
            b = float(RNG.uniform(0.3, 0.8))
            wc0 = float(np.clip(RNG.normal({"F01": 0.55, "F02": 0.35, "F03": 0.15, "F04": 0.40}[fid], 0.08), 0.03, 0.85))
            wcmax = float(min(0.95, wc0 + RNG.uniform(0.08, 0.25)))
            wells.append(dict(
                well_id=f"W{wn:03d}", well_name=f"{name.split()[0]}-{wn:02d}", field_id=fid, asset_id=aid,
                lift_type=lift, well_type="Producer", reservoir=f"{fid}-R{int(RNG.integers(1, 4))}",
                completion_date=(pd.Timestamp(f"{int(RNG.integers(max(yr, 2000), 2023))}-01-01")
                                 + pd.to_timedelta(int(RNG.integers(0, 360)), "D")).date(),
                total_depth_ft=int(RNG.uniform(6500, 13500)), api_gravity=round(float(RNG.uniform(24, 38)), 1),
                x_qi=qi, x_di=di, x_b=b, x_wc0=wc0, x_wcmax=wcmax, x_wck=float(RNG.uniform(0.6, 1.6)),
                x_gor=float(RNG.uniform(400, 1600)),
            ))
            cap += qi
            wn += 1
        assets.append(dict(asset_id=aid, field_id=fid, asset_name=name, asset_type=atype,
                           commission_year=yr, design_capacity_bopd=int(round(cap * 1.35, -2))))
    return fields, pd.DataFrame(assets), pd.DataFrame(wells)


def build_equipment(assets, wells):
    rows = []
    n = 1

    def add(asset_id, well_id, cls, tag):
        nonlocal n
        tr = CLASS_TRUTH[cls]
        bad = RNG.random() < BAD_ACTOR_SHARE
        rows.append(dict(
            equipment_id=f"EQ{n:04d}", equipment_tag=tag, equipment_class=cls, asset_id=asset_id,
            well_id=well_id, manufacturer=str(RNG.choice(MANUFACTURERS)),
            install_date=(T0 - pd.to_timedelta(int(RNG.integers(200, 4500)), "D")).date(),
            criticality="A" if IMPACT[cls][1] >= 0.5 else ("B" if IMPACT[cls][1] > 0 else "C"),
            pm_interval_days=tr["pm"] if tr["pm"] else np.nan,
            x_eta=tr["eta"] * (BAD_ACTOR_ETA_MULT if bad else 1.0), x_bad_actor=bad,
        ))
        n += 1

    for w in wells.itertuples():
        lift_cls = {"ESP": "ESP", "Gas Lift": "Gas Lift System", "Rod Pump": "Rod Pump Unit"}.get(w.lift_type)
        if lift_cls:
            add(w.asset_id, w.well_id, lift_cls, f"{w.well_name}-{''.join(x[0] for x in lift_cls.split())}")
        add(w.asset_id, w.well_id, "Wellhead & Choke", f"{w.well_name}-WH")
    for a in assets.itertuples():
        lifts = set(wells.loc[wells.asset_id == a.asset_id, "lift_type"])
        if "Gas Lift" in lifts:
            for k in (1, 2):
                add(a.asset_id, None, "Gas Compressor", f"{a.asset_id}-K-10{k}")
        for k in (1, 2):
            add(a.asset_id, None, "Production Separator", f"{a.asset_id}-V-20{k}")
            add(a.asset_id, None, "Crude Export Pump", f"{a.asset_id}-P-30{k}")
            add(a.asset_id, None, "Power Generator", f"{a.asset_id}-G-40{k}")
        add(a.asset_id, None, "Water Injection Pump", f"{a.asset_id}-P-501")
        add(a.asset_id, None, "Control System", f"{a.asset_id}-DCS")
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- reliability simulation
def weibull_cum_hazard(t, beta, eta):
    return (np.maximum(t, 0) / eta) ** beta


def simulate_equipment_clean(equip):
    """Daily-step Weibull hazard simulation with imperfect PM and overdue-PM hazard uplift.
    Returns failure events, PM events, a down-day mask and a 0..1 precursor index."""
    failures, pms = [], []
    down_mask = np.zeros((len(equip), N_DAYS), dtype=bool)
    precursor = np.zeros((len(equip), N_DAYS))
    for i, e in enumerate(equip.itertuples()):
        tr = CLASS_TRUTH[e.equipment_class]
        beta, eta, pm_int = tr["beta"], e.x_eta, tr["pm"]
        age = float(RNG.uniform(0, eta * 0.9))
        next_due = float(RNG.uniform(0, pm_int)) if pm_int else math.inf
        pending = None            # (due_day, perform_day)
        d = 0
        while d < N_DAYS:
            if pm_int and pending is None and d >= next_due:
                year = 1 if d < 365 else 2
                late = RNG.random() < LATE_PM_PROB[year]
                perform = next_due + (float(RNG.uniform(20, 60)) if late else float(RNG.uniform(0, 3)))
                pending = (next_due, perform, late)
            if pending is not None and d >= pending[1]:
                if pending[1] < N_DAYS:
                    pms.append(dict(eq_idx=i, due=pending[0], start=pending[1], late=pending[2]))
                age *= PM_AGE_RESET
                next_due = pending[1] + pm_int
                pending = None
            overdue = pending is not None and d > pending[0]
            mult = OVERDUE_HAZARD_MULT if (overdue and beta > 1.15) else 1.0
            p_fail = 1 - math.exp(-(weibull_cum_hazard(age + 1, beta, eta) - weibull_cum_hazard(age, beta, eta)) * mult)
            if RNG.random() < p_fail:
                start = d + float(RNG.uniform(0, 1))
                dur_h = float(np.exp(RNG.normal(math.log(tr["rep_med"]), tr["rep_sig"])))
                if e.equipment_class == "ESP":
                    dur_h += float(RNG.uniform(0, 72))
                has_pre = bool(RNG.random() < tr["precursor"])
                lead = int(RNG.integers(5, 22))
                failures.append(dict(eq_idx=i, start=start, dur_h=dur_h, precursor=has_pre, lead=lead,
                                     overdue_pm=bool(overdue), age_at_failure=age))
                if has_pre:
                    for k in range(lead):
                        dd = int(start) - k
                        if 0 <= dd < N_DAYS:
                            precursor[i, dd] = max(precursor[i, dd], (lead - k) / lead)
                end = start + dur_h / 24
                down_mask[i, int(start):min(N_DAYS, int(math.ceil(end)))] = True
                age = 0.0
                if pending is not None:          # failure supersedes the pending PM
                    pms.append(dict(eq_idx=i, due=pending[0], start=None, late=True, cancel_at=start))
                    pending = None
                    next_due = end + pm_int
                d = int(math.ceil(end))
                continue
            age += 1
            d += 1
        if pending is not None and pending[0] < N_DAYS:   # PM due but not done at end -> open backlog
            pms.append(dict(eq_idx=i, due=pending[0], start=None, late=True, cancel_at=None))
    return failures, pms, down_mask, precursor


# --------------------------------------------------------------------------- production
def arps(qi, di, b, t_days):
    t = t_days / 365.0
    return qi / (1 + b * di * t) ** (1 / b)


def build_all():
    fields, assets, wells = build_masters()
    equip = build_equipment(assets, wells)
    failures, pms, down_mask, precursor = simulate_equipment_clean(equip)

    w_idx = {w: k for k, w in enumerate(wells.well_id)}
    wells_by_asset = wells.groupby("asset_id")["well_id"].apply(list).to_dict()
    lift_of = wells.set_index("well_id")["lift_type"].to_dict()

    # ---------------- downtime events (equipment) -----------------------
    dt_rows = []
    affect = []   # (event_id, source, category, subcat, well_id, start_day, end_day, impact, logged)

    def affected_wells(eq, scope):
        if scope == "well":
            return [eq.well_id]
        if scope == "asset_all":
            return wells_by_asset[eq.asset_id]
        lifts = scope.split(":")[1].split("|")
        return [w for w in wells_by_asset[eq.asset_id] if lift_of[w] in lifts]

    ev = 1
    for f in sorted(failures, key=lambda x: x["start"]):
        eq = equip.iloc[f["eq_idx"]]
        cls = eq.equipment_class
        eid = f"DT{ev:05d}"
        ev += 1
        start, end = f["start"], f["start"] + f["dur_h"] / 24
        dt_rows.append(dict(event_id=eid, equipment_id=eq.equipment_id, asset_id=eq.asset_id, well_id=eq.well_id,
                            start_ts=ts(start), end_ts=ts(end), downtime_type="Unplanned",
                            event_category="Equipment Failure", failure_mode=str(RNG.choice(FAILURE_MODES[cls])),
                            x_precursor=f["precursor"], x_overdue_pm=f["overdue_pm"]))
        scope, imp = IMPACT[cls]
        if imp > 0:
            for w in affected_wells(eq, scope):
                affect.append((eid, "Unplanned Equipment Failure", cls, w, start, end, imp, True))
    pm_rows = []
    pm_unperformed = [p for p in pms if p["start"] is None]
    for p in sorted([p for p in pms if p["start"] is not None], key=lambda x: x["start"]):
        eq = equip.iloc[p["eq_idx"]]
        cls = eq.equipment_class
        hrs = CLASS_TRUTH[cls]["pm_hrs"]
        if hrs <= 0:
            pm_rows.append((p, eq, None))
            continue
        hrs = float(hrs * RNG.uniform(0.8, 1.4))
        eid = f"DT{ev:05d}"
        ev += 1
        start = math.floor(p["start"]) + float(RNG.uniform(0.29, 0.4))   # day shift start ~07:00-09:30
        end = start + hrs / 24
        dt_rows.append(dict(event_id=eid, equipment_id=eq.equipment_id, asset_id=eq.asset_id, well_id=eq.well_id,
                            start_ts=ts(start), end_ts=ts(end), downtime_type="Planned",
                            event_category="Preventive Maintenance", failure_mode=None,
                            x_precursor=False, x_overdue_pm=False))
        pm_rows.append((p, eq, eid))
        scope, imp = IMPACT[cls]
        if imp > 0:
            for w in affected_wells(eq, scope):
                affect.append((eid, "Planned Maintenance", cls, w, start, end, imp, True))
    downtime = pd.DataFrame(dt_rows)

    # ---------------- operational (non-equipment) events --------------------
    op_rows = []
    oe = 1

    def add_op(etype, asset_id, well_id, start, dur_days, imp, desc, logged=True, category=None):
        nonlocal oe
        eid = f"OE{oe:05d}"
        oe += 1
        if logged:
            op_rows.append(dict(event_id=eid, event_type=etype, asset_id=asset_id, well_id=well_id,
                                start_ts=ts(start), end_ts=ts(start + dur_days), deferment_pct=round(imp * 100, 1),
                                severity="High" if imp >= 0.6 else ("Medium" if imp >= 0.3 else "Low"),
                                description=desc))
        targets = [well_id] if well_id else wells_by_asset[asset_id]
        for w in targets:
            affect.append((eid, category or etype, etype, w, start, start + dur_days, imp, logged))

    for a in assets.itertuples():
        env = fields.set_index("field_id").loc[a.field_id, "environment"]
        # third-party export pipeline restriction (field-level evacuation constraint)
        rate = {"Onshore": 1 / 75, "Swamp": 1 / 45, "Shallow Offshore": 1 / 120}[env]
        d = float(RNG.exponential(1 / rate))
        while d < N_DAYS:
            add_op("Third-Party Export Restriction", a.asset_id, None, d, float(RNG.uniform(0.5, 4.5)),
                   float(RNG.uniform(0.2, 0.6)), "Export pipeline / terminal nomination cut by third party")
            d += float(RNG.exponential(1 / rate))
        # weather: rainy season (Jun-Oct) for onshore/swamp, storms offshore
        for day in range(N_DAYS):
            m = DATES[day].month
            p = 0.0
            if env in ("Onshore", "Swamp") and 6 <= m <= 10:
                p = 0.012 if env == "Onshore" else 0.02
            if env == "Shallow Offshore" and m in (6, 7, 8, 9):
                p = 0.01
            if RNG.random() < p:
                add_op("Weather / Flooding", a.asset_id, None, day + float(RNG.uniform(0, 0.8)),
                       float(RNG.uniform(0.2, 1.5)), float(RNG.uniform(0.3, 1.0)),
                       "Access or operations restricted by weather")
        # planned turnaround once in window
        tday = float(RNG.uniform(60, N_DAYS - 60))
        add_op("Planned Turnaround", a.asset_id, None, math.floor(tday), float(RNG.uniform(3, 6)), 1.0,
               "Planned facility turnaround / statutory inspection", category="Planned Maintenance")
    for w in wells.itertuples():
        # well/reservoir interventions (scale, sand clean-out, re-perforation)
        rate = 1 / (160 if w.field_id in ("F01", "F02") else 260)
        d = float(RNG.exponential(1 / rate))
        while d < N_DAYS:
            add_op("Well / Reservoir Intervention", w.asset_id, w.well_id, d, float(RNG.uniform(0.5, 4)), 1.0,
                   str(RNG.choice(["Sand clean-out", "Scale squeeze", "Wax removal", "Re-perforation"])))
            d += float(RNG.exponential(1 / rate))
        # unlogged minor trips -> the unexplained loss
        d = float(RNG.exponential(18))
        while d < N_DAYS:
            add_op("Unlogged Minor Trip", w.asset_id, w.well_id, d, float(RNG.uniform(1, 8)) / 24, 1.0,
                   "not recorded", logged=False)
            d += float(RNG.exponential(18))
    operational = pd.DataFrame(op_rows)

    # ---------------- daily production ---------------------------------------
    n_w = len(wells)
    frac = [[[] for _ in range(N_DAYS)] for _ in range(n_w)]   # per well-day list of (k_affect, f)
    full_shut = np.zeros((n_w, N_DAYS))
    for k, (eid, cat, sub, w, s, e, imp, logged) in enumerate(affect):
        wi = w_idx[w]
        for day in range(max(0, int(s)), min(N_DAYS, int(math.ceil(e)))):
            ov = min(e, day + 1) - max(s, day)
            if ov <= 0:
                continue
            frac[wi][day].append((k, imp * ov))
            if imp >= 0.99:
                full_shut[wi, day] += ov

    t_days = np.arange(N_DAYS)
    prod_rows, loss_rows = [], []
    loss_id = 1
    for wi, w in enumerate(wells.itertuples()):
        noise = np.zeros(N_DAYS)
        for d in range(1, N_DAYS):                                    # AR(1) reservoir noise
            noise[d] = 0.85 * noise[d - 1] + RNG.normal(0, 0.012)
        pot = arps(w.x_qi, w.x_di, w.x_b, t_days) * (1 + noise)
        wc = w.x_wcmax - (w.x_wcmax - w.x_wc0) * np.exp(-w.x_wck * t_days / 730 * 1.0) \
            + RNG.normal(0, 0.006, N_DAYS)
        wc = np.clip(wc, 0.01, 0.97)
        gor = w.x_gor * (1 + 0.15 * t_days / 730) * (1 + RNG.normal(0, 0.02, N_DAYS))
        alloc = 1 + RNG.normal(0, 0.012, N_DAYS)
        thp0 = RNG.uniform(250, 900)
        for d in range(N_DAYS):
            fl = frac[wi][d]
            keep = 1.0
            for _, f in fl:
                keep *= max(0.0, 1 - f)
            L = 1 - keep
            oil = pot[d] * keep * alloc[d]
            hours = 24 * (1 - min(1.0, full_shut[wi, d]))
            water = oil * wc[d] / (1 - wc[d])
            gas = oil * gor[d] / 1000
            prod_rows.append(dict(
                date=DATES[d].date(), well_id=w.well_id, hours_on=round(hours, 2),
                oil_bbl=round(oil, 1), gas_mscf=round(gas, 1), water_bbl=round(water, 1),
                gas_unit="MSCF", tubing_head_pressure_psi=round(thp0 * (1 - 0.18 * d / N_DAYS) * keep ** 0.3
                                                                + RNG.normal(0, 8), 1),
                choke_size_64th=int(RNG.choice([24, 28, 32, 36, 40])) if d == 0 else None,
                x_potential_oil=pot[d], x_wc=wc[d]))
            if L > 0:
                tot = sum(f for _, f in fl)
                for k, f in fl:
                    eid, cat, sub, *_rest, logged = affect[k]
                    if not logged:
                        continue
                    lost = pot[d] * L * f / tot
                    loss_rows.append(dict(loss_id=f"L{loss_id:06d}", date=DATES[d].date(), well_id=w.well_id,
                                          event_id=eid, loss_category=cat, loss_subcategory=sub,
                                          lost_oil_bbl=round(lost, 1),
                                          lost_gas_mscf=round(lost * gor[d] / 1000, 1)))
                    loss_id += 1
    production = pd.DataFrame(prod_rows)
    # choke persists until changed: forward fill realistic constant with rare changes
    production["choke_size_64th"] = production.groupby("well_id")["choke_size_64th"].ffill()
    losses = pd.DataFrame(loss_rows)

    # ---------------- targets (business plan set before the period) -------------
    tgt_rows = []
    months = pd.period_range(DATES[0], DATES[-1], freq="M")
    for w in wells.itertuples():
        plan_qi, plan_di = w.x_qi * 1.02, w.x_di * 0.75     # optimistic plan decline (assumption)
        for m in months:
            days = pd.date_range(m.start_time, m.end_time, freq="D")
            td = (days - T0).days.values
            target = float(np.sum(arps(plan_qi, plan_di, w.x_b, td)) * 0.94)  # 94% planned uptime
            tgt_rows.append(dict(target_id=f"T{w.well_id}{m.strftime('%Y%m')}", well_id=w.well_id,
                                 month=m.strftime("%Y-%m"), target_oil_bbl=round(target, 0),
                                 target_gas_mscf=round(target * w.x_gor / 1000, 0), plan_version="BP2025 v1"))
    targets = pd.DataFrame(tgt_rows)

    # ---------------- fluid / well tests ------------------------------------
    pidx = production.set_index(["well_id", "date"])
    ft_rows = []
    ftn = 1
    for w in wells.itertuples():
        d = int(RNG.integers(0, 10))
        while d < N_DAYS:
            r = pidx.loc[(w.well_id, DATES[d].date())]
            if r.hours_on > 20:
                oil = r.x_potential_oil * (1 + RNG.normal(0, 0.04))
                wc = float(np.clip(r.x_wc + RNG.normal(0, 0.015), 0.005, 0.98))
                ft_rows.append(dict(test_id=f"FT{ftn:05d}", well_id=w.well_id, test_date=DATES[d].date(),
                                    test_duration_hrs=int(RNG.choice([6, 8, 12, 24])),
                                    oil_rate_bopd=round(oil, 1), water_rate_bwpd=round(oil * wc / (1 - wc), 1),
                                    gas_rate_mscfd=round(oil * w.x_gor * (1 + 0.15 * d / 730) / 1000, 1),
                                    water_cut_pct=round(wc * 100, 2), bsw_pct=round(wc * 100 + RNG.uniform(0, 0.6), 2),
                                    api_gravity=round(w.api_gravity + RNG.normal(0, 0.3), 1),
                                    sand_ppm=round(float(RNG.lognormal(2.5, 0.8)), 1)))
                ftn += 1
            d += int(RNG.integers(12, 30))
    fluid = pd.DataFrame(ft_rows)

    # ---------------- equipment operating parameters -------------------------
    base = {
        "ESP": (1.8, 95, 2200, 62), "Gas Lift System": (0.8, 45, 1150, 0), "Rod Pump Unit": (3.2, 55, 300, 70),
        "Wellhead & Choke": (0.6, 40, 900, 0), "Gas Compressor": (4.5, 88, 1250, 78),
        "Production Separator": (0.5, 52, 180, 0), "Crude Export Pump": (3.0, 70, 950, 72),
        "Power Generator": (5.2, 92, 0, 74), "Water Injection Pump": (3.4, 68, 2600, 75),
        "Control System": (0.0, 32, 0, 0)}
    op_par = []
    doy = np.array([dd.dayofyear for dd in DATES])
    ambient = 3 * np.sin(2 * np.pi * (doy - 60) / 365)
    for i, e in enumerate(equip.itertuples()):
        vb, tb, pb, lb = base[e.equipment_class]
        unit_off = RNG.normal(0, 0.06)
        pre = precursor[i]
        vib = vb * (1 + unit_off) * (1 + 0.9 * pre ** 1.5) + RNG.normal(0, vb * 0.07 + 0.02, N_DAYS)
        tmp = tb * (1 + unit_off / 2) + ambient + 9 * pre ** 1.5 + RNG.normal(0, 1.6, N_DAYS)
        prs = pb * (1 - 0.10 * pre) + RNG.normal(0, pb * 0.025 + 1, N_DAYS)
        load = lb * (1 + 0.12 * pre) + RNG.normal(0, 2.5, N_DAYS) if lb else np.full(N_DAYS, np.nan)
        dm = down_mask[i]
        run = np.where(dm, RNG.uniform(0, 12, N_DAYS), 24.0)
        for d in range(N_DAYS):
            op_par.append(dict(
                equipment_id=e.equipment_id, date=DATES[d].date(), runtime_hrs=round(run[d], 1),
                vibration_mm_s=round(max(vib[d], 0), 3) if vb else np.nan,
                temperature_c=round(tmp[d], 2),
                pressure_bar=round(prs[d] / 14.5038, 2) if pb else np.nan,   # psi -> bar
                load_pct=round(load[d], 1) if lb else np.nan, temp_unit="C"))
    params = pd.DataFrame(op_par)

    # ---------------- work orders & costs ---------------------------------
    wo_rows, cost_rows = [], []
    won, cn = 1, 1
    labour_rate = 95.0
    parts_med = {"ESP": 180000, "Gas Lift System": 12000, "Rod Pump Unit": 9000, "Wellhead & Choke": 6000,
                 "Gas Compressor": 35000, "Production Separator": 8000, "Crude Export Pump": 15000,
                 "Power Generator": 22000, "Water Injection Pump": 14000, "Control System": 3000}
    eq_by_id = equip.set_index("equipment_id")

    def add_cost(wo_id, date, ctype, amount):
        nonlocal cn
        cost_rows.append(dict(cost_id=f"C{cn:06d}", wo_id=wo_id, cost_date=date, cost_type=ctype,
                              amount_usd=round(float(amount), 2), currency="USD"))
        cn += 1

    for r in downtime.itertuples():
        cls = eq_by_id.loc[r.equipment_id, "equipment_class"]
        wo = f"WO{won:06d}"
        won += 1
        dur_h = (r.end_ts - r.start_ts).total_seconds() / 3600
        if r.downtime_type == "Unplanned":
            lab = round(max(2, dur_h * RNG.uniform(0.8, 2.2) * (0.35 if cls == "ESP" else 1)), 1)
            wo_rows.append(dict(wo_id=wo, equipment_id=r.equipment_id, event_id=r.event_id, wo_type="Corrective",
                                priority="P1" if IMPACT[cls][1] >= 0.5 else "P2", created_ts=r.start_ts,
                                scheduled_date=r.start_ts.date(), actual_start_ts=r.start_ts + pd.Timedelta(minutes=int(RNG.integers(10, 240))),
                                actual_finish_ts=r.end_ts, status="Completed", labour_hours=lab,
                                failure_mode=r.failure_mode, crew=str(RNG.choice(["Mech-1", "Mech-2", "E&I-1", "Rig Crew"]))
                                if cls == "ESP" else str(RNG.choice(["Mech-1", "Mech-2", "E&I-1"]))))
            add_cost(wo, r.end_ts.date(), "Labour", lab * labour_rate)
            add_cost(wo, r.end_ts.date(), "Spare Parts", RNG.lognormal(math.log(parts_med[cls]), 0.35))
            if cls == "ESP":
                add_cost(wo, r.end_ts.date(), "Contractor / Rig", 9000 * dur_h / 24 * RNG.uniform(0.9, 1.1))
            add_cost(wo, r.end_ts.date(), "Logistics", RNG.uniform(0.04, 0.09) * parts_med[cls])
    for p, eq, eid in pm_rows:
        wo = f"WO{won:06d}"
        won += 1
        start = ts(p["start"])
        due = ts(p["due"]).date()
        lab = round(float(RNG.uniform(6, 20)), 1)
        wo_rows.append(dict(wo_id=wo, equipment_id=eq.equipment_id, event_id=eid, wo_type="Preventive",
                            priority="P3", created_ts=ts(p["due"] - 14), scheduled_date=due,
                            actual_start_ts=start, actual_finish_ts=start + pd.Timedelta(hours=float(lab / 2)),
                            status="Completed", labour_hours=lab, failure_mode=None,
                            crew=str(RNG.choice(["Mech-1", "Mech-2", "E&I-1"]))))
        add_cost(wo, start.date(), "Labour", lab * labour_rate)
        add_cost(wo, start.date(), "Spare Parts", RNG.lognormal(math.log(max(800, parts_med[eq.equipment_class] * 0.05)), 0.3))
    for p in pm_unperformed:          # superseded (cancelled) or still-open overdue PMs
        eq = equip.iloc[p["eq_idx"]]
        wo = f"WO{won:06d}"
        won += 1
        cancelled = p["cancel_at"] is not None
        wo_rows.append(dict(wo_id=wo, equipment_id=eq.equipment_id, event_id=None, wo_type="Preventive",
                            priority="P3", created_ts=ts(p["due"] - 14), scheduled_date=ts(p["due"]).date(),
                            actual_start_ts=pd.NaT, actual_finish_ts=pd.NaT,
                            status="Cancelled" if cancelled else "Open", labour_hours=round(float(RNG.uniform(6, 20)), 1),
                            failure_mode="Superseded by corrective repair" if cancelled else None,
                            crew=str(RNG.choice(["Mech-1", "Mech-2", "E&I-1"])),
                            cancelled_ts=ts(p["cancel_at"]) if cancelled else pd.NaT))
    # deferrable minor corrective defects -> backlog behaviour
    for e in equip.itertuples():
        d = float(RNG.exponential(70))
        while d < N_DAYS:
            year = 1 if d < 365 else 2
            delay = float(RNG.exponential(22 if year == 1 else 48))
            wo = f"WO{won:06d}"
            won += 1
            created = ts(d)
            finish_day = d + delay
            done = finish_day < N_DAYS
            lab = round(float(RNG.uniform(2, 12)), 1)
            wo_rows.append(dict(wo_id=wo, equipment_id=e.equipment_id, event_id=None, wo_type="Corrective (Deferrable)",
                                priority="P4", created_ts=created, scheduled_date=ts(d + 14).date(),
                                actual_start_ts=ts(finish_day - lab / 48) if done else pd.NaT,
                                actual_finish_ts=ts(finish_day) if done else pd.NaT,
                                status="Completed" if done else ("In Progress" if RNG.random() < 0.2 else "Open"),
                                labour_hours=lab, failure_mode="Minor defect",
                                crew=str(RNG.choice(["Mech-1", "Mech-2", "E&I-1"]))))
            if done:
                add_cost(wo, ts(finish_day).date(), "Labour", lab * labour_rate)
                add_cost(wo, ts(finish_day).date(), "Spare Parts", RNG.lognormal(math.log(1200), 0.6))
            d += float(RNG.exponential(70))
    # PM backlog: PMs that came due before the end but were not yet performed
    workorders = pd.DataFrame(wo_rows)
    costs = pd.DataFrame(cost_rows)

    # ---------------- ground truth (QA only) ---------------------------------
    fail_df = pd.DataFrame(failures)
    gt = dict(
        seed=C.SEED, class_truth=CLASS_TRUTH, impact=IMPACT, late_pm_prob=LATE_PM_PROB,
        overdue_hazard_mult=OVERDUE_HAZARD_MULT, pm_age_reset=PM_AGE_RESET,
        bad_actors=equip.loc[equip.x_bad_actor, "equipment_id"].tolist(),
        n_failures=int(len(fail_df)), share_failures_with_precursor=float(fail_df.precursor.mean()),
        plan_assumption="targets use 1.02 x qi, 0.75 x decline, 94% uptime",
        unlogged_minor_trip_mean_interval_days=18,
        true_potential_oil_bbl=float(production.x_potential_oil.sum()),
        true_actual_oil_bbl=float(production.oil_bbl.sum()),
    )
    wells_out = wells[[c for c in wells.columns if not c.startswith("x_")]]
    equip_out = equip[[c for c in equip.columns if not c.startswith("x_")]]
    downtime_out = downtime[[c for c in downtime.columns if not c.startswith("x_")]]
    prod_out = production[[c for c in production.columns if not c.startswith("x_")]]
    return dict(fields=fields, assets=assets, wells=wells_out, equipment=equip_out,
                downtime_events=downtime_out, operational_events=operational, daily_production=prod_out,
                production_targets=targets, production_losses=losses, fluid_measurements=fluid,
                equipment_parameters=params, work_orders=workorders, maintenance_costs=costs), gt


# --------------------------------------------------------------------------- DQ defects
def inject_defects(t: dict) -> dict:
    """Inject realistic, documented data-quality defects into the RAW layer."""
    rng = np.random.default_rng(C.SEED + 1)
    log = {}
    p = t["daily_production"].copy()
    p["date"] = pd.to_datetime(p["date"]).dt.strftime("%Y-%m-%d").astype(object)
    # 1. alternate date format (1%)
    idx = rng.choice(p.index, int(0.01 * len(p)), replace=False)
    p.loc[idx, "date"] = pd.to_datetime(p.loc[idx, "date"]).dt.strftime("%d/%m/%Y")
    log["production_alt_date_format"] = len(idx)
    # 2. well id formatting noise
    idx = rng.choice(p.index, 60, replace=False)
    p.loc[idx, "well_id"] = " " + p.loc[idx, "well_id"].str.lower()
    log["production_wellid_format"] = 60
    # 3. missing oil values
    idx = rng.choice(p.index, int(0.006 * len(p)), replace=False)
    p.loc[idx, "oil_bbl"] = np.nan
    log["production_missing_oil"] = len(idx)
    # 4. negative water (sign error)
    idx = rng.choice(p.index[p.water_bbl > 0], 15, replace=False)
    p.loc[idx, "water_bbl"] = -p.loc[idx, "water_bbl"]
    log["production_negative_water"] = 15
    # 5. 10x keying spikes in oil
    idx = rng.choice(p.index[p.oil_bbl > 200], 12, replace=False)
    p.loc[idx, "oil_bbl"] = p.loc[idx, "oil_bbl"] * 10
    log["production_oil_10x_spike"] = 12
    # 6. gas reported in MMSCF for Boreal (F02) wells, first 3 months
    f02 = t["wells"].loc[t["wells"].field_id == "F02", "well_id"]
    dts = pd.to_datetime(p["date"], format="mixed", dayfirst=True)
    m = p.well_id.str.strip().str.upper().isin(f02) & (dts < "2025-03-01")
    p.loc[m, "gas_mscf"] = (p.loc[m, "gas_mscf"] / 1000).round(4)
    p.loc[m, "gas_unit"] = "MMSCF"
    log["production_gas_in_mmscf"] = int(m.sum())
    # 7. exact duplicates
    dup = p.sample(40, random_state=C.SEED)
    p = pd.concat([p, dup]).sort_index(kind="stable").reset_index(drop=True)
    log["production_duplicates"] = 40
    t["daily_production"] = p

    d = t["downtime_events"].copy()
    idx = rng.choice(d.index[d.downtime_type == "Unplanned"], 8, replace=False)
    d.loc[idx, ["start_ts", "end_ts"]] = d.loc[idx, ["end_ts", "start_ts"]].values
    log["downtime_start_end_swapped"] = 8
    idx2 = rng.choice(d.index.difference(idx)[d.loc[d.index.difference(idx), "downtime_type"] == "Unplanned"], 5, replace=False)
    d["end_ts"] = d["end_ts"].astype(object)
    d.loc[idx2, "end_ts"] = None
    log["downtime_missing_end"] = 5
    orphan = d.sample(3, random_state=7).copy()
    orphan["equipment_id"] = "EQ9999"
    orphan["event_id"] = ["DT9" + str(i).zfill(4) for i in range(3)]
    d = pd.concat([d, orphan, d.sample(6, random_state=11)], ignore_index=True)
    log["downtime_orphan_equipment"] = 3
    log["downtime_duplicates"] = 6
    t["downtime_events"] = d

    c = t["maintenance_costs"]
    t["maintenance_costs"] = pd.concat([c, c.sample(12, random_state=5)], ignore_index=True)
    log["cost_duplicates"] = 12

    w = t["work_orders"].copy()
    o = w.sample(4, random_state=3).copy()
    o["equipment_id"] = "EQ8888"
    o["wo_id"] = ["WO99999" + str(i) for i in range(4)]
    t["work_orders"] = pd.concat([w, o], ignore_index=True)
    log["workorder_orphan_equipment"] = 4

    par = t["equipment_parameters"].copy()
    idx = rng.choice(par.index, int(0.02 * len(par)), replace=False)
    par.loc[idx, ["vibration_mm_s", "temperature_c"]] = np.nan
    log["params_missing"] = len(idx)
    idx = rng.choice(par.index[par.vibration_mm_s.notna()], 40, replace=False)
    par.loc[idx, "vibration_mm_s"] = 9999.0
    log["params_sentinel_9999"] = 40
    a03 = t["equipment"].loc[t["equipment"].asset_id == "A03", "equipment_id"]
    m = par.equipment_id.isin(a03) & (pd.to_datetime(par.date).between("2025-06-01", "2025-07-31"))
    par.loc[m, "temperature_c"] = (par.loc[m, "temperature_c"] * 9 / 5 + 32).round(2)
    par.loc[m, "temp_unit"] = "F"
    log["params_temp_in_fahrenheit"] = int(m.sum())
    t["equipment_parameters"] = par

    f = t["fluid_measurements"].copy()
    idx = rng.choice(f.index, 18, replace=False)
    f.loc[idx, "water_cut_pct"] = (f.loc[idx, "water_cut_pct"] / 100).round(4)
    log["fluid_watercut_as_fraction"] = 18
    t["fluid_measurements"] = f
    return t, log


def main():
    tables, gt = build_all()
    tables, log = inject_defects(tables)
    for name, df in tables.items():
        df.to_csv(C.RAW / f"{name}.csv", index=False)
        print(f"raw/{name}.csv  {len(df):>7,} rows")
    (C.RAW / "_injected_defects.json").write_text(json.dumps(log, indent=2))
    (C.MODELS / "ground_truth.json").write_text(json.dumps(gt, indent=2, default=str))


if __name__ == "__main__":
    main()
