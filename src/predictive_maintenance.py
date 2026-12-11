"""Predictive maintenance: probability that an equipment item suffers an
UNPLANNED failure within the next H days (H = config.PDM_HORIZON_DAYS).

Run:  python -m src.predictive_maintenance

Leakage controls
----------------
* Unit of analysis = equipment-day t. Features use data dated <= t only
  (trailing windows, shift-safe). Label looks at failures starting in (t, t+H].
* Days when the unit is already down are excluded (you cannot predict a failure
  that is in progress).
* Time-based split with an H-day embargo between periods so no label window
  straddles two sets:
      train  2024-12-01 .. 2026-02-28
      valid  2026-03-15 .. 2026-05-17   (threshold selection only)
      test   2026-06-01 .. 2026-11-16   (last day whose label window is complete)
* Final model is refit on train+valid; the test set is touched once.
"""
from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, f1_score, precision_recall_curve, precision_score,
                             recall_score, roc_auc_score, roc_curve)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src import config as C
from src.data_io import load

H = C.PDM_HORIZON_DAYS
SPLITS = dict(train=("2024-12-01", "2026-02-28"), valid=("2026-03-15", "2026-05-17"),
              test=("2026-06-01", str((pd.Timestamp(C.END_DATE) - pd.Timedelta(days=H)).date())))
SENSORS = ["vibration_mm_s", "temperature_c", "pressure_bar", "load_pct"]


NAT = np.datetime64("NaT", "ns")


def _pick(arr, idx, valid):
    """arr[idx] where valid else NaT; safe for empty arrays."""
    if len(arr) == 0:
        return np.full(len(idx), NAT)
    return np.where(valid, arr[np.clip(idx, 0, len(arr) - 1)], NAT)


def build_features(t) -> pd.DataFrame:
    par, ev, eq, wo = t["equipment_parameters"], t["downtime_events"], t["equipment"], t["work_orders"]
    df = par.sort_values(["equipment_id", "date"]).reset_index(drop=True)
    g = df.groupby("equipment_id")
    for s in SENSORS:
        x = g[s]
        df[f"{s}_m7"] = x.transform(lambda v: v.rolling(7, min_periods=3).mean())
        base = x.transform(lambda v: v.shift(14).rolling(90, min_periods=20).median())
        df[f"{s}_rel7"] = df[f"{s}_m7"] / base
        df[f"{s}_slope14"] = x.transform(lambda v: v.rolling(14, min_periods=7).apply(
            lambda a: np.polyfit(np.arange(len(a))[~np.isnan(a)], a[~np.isnan(a)], 1)[0] if np.sum(~np.isnan(a)) > 3 else np.nan,
            raw=True))
        df[f"{s}_max7_rel"] = x.transform(lambda v: v.rolling(7, min_periods=3).max()) / base
    df["runtime_m7"] = g["runtime_hrs"].transform(lambda v: v.rolling(7, min_periods=1).mean())

    f = ev[ev.downtime_type == "Unplanned"][["equipment_id", "start_ts", "end_ts"]].copy()
    f["fday"] = f.start_ts.dt.normalize()
    # history features (as of day t, using failures that started on or before t)
    out = []
    pm = wo[(wo.wo_type == "Preventive")]
    for e_id, gdf in df.groupby("equipment_id", sort=False):
        days = gdf["date"].values.astype("datetime64[ns]")
        fe = f[f.equipment_id == e_id]
        starts = np.sort(fe.fday.values.astype("datetime64[ns]"))
        # days since last failure start (<= t), failures in last 180 days
        idx = np.searchsorted(starts, days, side="right")
        last = _pick(starts, idx - 1, idx > 0)
        dsl = (days - last) / np.timedelta64(1, "D")
        n180 = idx - np.searchsorted(starts, days - np.timedelta64(180, "D"), side="right")
        # label: a failure starts in (t, t+H]
        nxt = np.searchsorted(starts, days, side="right")
        nxt_day = _pick(starts, nxt, nxt < len(starts))
        days_to_next = (nxt_day - days) / np.timedelta64(1, "D")
        label = (days_to_next >= 1) & (days_to_next <= H)
        # down today? (a failure is in progress at any point today)
        down = np.zeros(len(days), bool)
        for r in fe.itertuples():
            down |= (days >= np.datetime64(r.start_ts.normalize())) & (days <= np.datetime64(r.end_ts.normalize()))
        # PM status known at t: last performed PM, and overdue flag
        pe = pm[pm.equipment_id == e_id]
        done = np.sort(pe.actual_start_ts.dropna().dt.normalize().values.astype("datetime64[ns]"))
        j = np.searchsorted(done, days, side="right")
        last_pm = _pick(done, j - 1, j > 0)
        ds_pm = (days - last_pm) / np.timedelta64(1, "D")
        overdue = np.zeros(len(days), bool)
        for r in pe.itertuples():
            due = np.datetime64(r.scheduled_date + pd.Timedelta(days=7))
            fin = r.actual_start_ts if pd.notna(r.actual_start_ts) else (
                r.cancelled_ts if pd.notna(r.cancelled_ts) else pd.Timestamp("2100-01-01"))
            overdue |= (days > due) & (days < np.datetime64(fin.normalize()))
        out.append(pd.DataFrame(dict(idx=gdf.index, days_since_failure=dsl, failures_180d=n180, label=label,
                                     down_today=down, days_since_pm=ds_pm, pm_overdue=overdue.astype(int),
                                     days_to_next_failure=days_to_next)))
    h = pd.concat(out).set_index("idx").sort_index()
    df = df.join(h)
    df = df.merge(eq[["equipment_id", "equipment_class", "criticality", "install_date", "asset_id"]], on="equipment_id")
    df["age_years"] = (df.date - pd.to_datetime(df.install_date)).dt.days / 365.25
    df["days_since_failure"] = df["days_since_failure"].fillna(9999).clip(upper=730)
    df["days_since_pm"] = df["days_since_pm"].fillna(9999).clip(upper=730)
    for c in sorted(eq.equipment_class.unique()):
        df[f"cls_{c}"] = (df.equipment_class == c).astype(int)
    return df


def feature_lists(df):
    sensor = [c for c in df.columns if any(c.startswith(s) for s in SENSORS) and c not in SENSORS] + ["runtime_m7"]
    hist = ["days_since_failure", "failures_180d", "days_since_pm", "pm_overdue", "age_years"]
    cls = [c for c in df.columns if c.startswith("cls_")]
    return sensor + hist + cls, hist + cls


def split(df, name):
    s, e = SPLITS[name]
    return df[(df.date >= s) & (df.date <= e) & (~df.down_today)]


def metrics_at(y, p, thr):
    yhat = p >= thr
    return dict(precision=precision_score(y, yhat, zero_division=0), recall=recall_score(y, yhat),
                f1=f1_score(y, yhat), roc_auc=roc_auc_score(y, p), pr_auc=average_precision_score(y, p),
                alerts=int(yhat.sum()), threshold=float(thr))


def best_f1_threshold(y, p):
    pr, rc, th = precision_recall_curve(y, p)
    f1 = 2 * pr * rc / np.maximum(pr + rc, 1e-9)
    k = int(np.nanargmax(f1[:-1]))
    return float(th[k])


def event_recall(test_df, p, thr):
    """Share of distinct failures in the test window that received >=1 alert in
    the H days before they started (what a planner actually cares about)."""
    d = test_df.assign(alert=p >= thr)
    caught, total = 0, 0
    for e_id, g in d[d.label].groupby("equipment_id"):
        for nd, gg in g.groupby(g.date + pd.to_timedelta(g.days_to_next_failure, "D")):
            total += 1
            caught += int(gg.alert.any())
    return caught, total


def main():
    t = load()
    df = build_features(t)
    feats, hist_feats = feature_lists(df)
    tr, va, te = split(df, "train"), split(df, "valid"), split(df, "test")
    trva = pd.concat([tr, va])
    res = {"splits": SPLITS, "horizon_days": H,
           "rows": {k: int(len(v)) for k, v in dict(train=tr, valid=va, test=te).items()},
           "positives": {k: int(v.label.sum()) for k, v in dict(train=tr, valid=va, test=te).items()},
           "base_rate_test": float(te.label.mean())}

    # Baseline 1: sensor alarm rule (7-day mean vibration or temperature >= 115% / +5% of trailing baseline)
    def rule_score(d):
        v = d["vibration_mm_s_rel7"].fillna(1)
        tt = d["temperature_c_rel7"].fillna(1)
        return np.maximum((v - 1) / 0.15, (tt - 1) / 0.05)
    rs_va, rs_te = rule_score(va), rule_score(te)
    rule_thr = 1.0
    # Baseline 2: reliability-history logistic regression (no sensors)
    base = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced"))
    base.fit(tr[hist_feats], tr.label)
    thr_b = best_f1_threshold(va.label, base.predict_proba(va[hist_feats])[:, 1])
    base.fit(trva[hist_feats], trva.label)
    pb_te = base.predict_proba(te[hist_feats])[:, 1]
    # Model: gradient boosting on sensors + history
    gbm = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=80,
                                         l2_regularization=1.0, class_weight="balanced", random_state=C.SEED)
    gbm.fit(tr[feats], tr.label)
    pv = gbm.predict_proba(va[feats])[:, 1]
    thr = best_f1_threshold(va.label, pv)
    res["valid_gbm"] = metrics_at(va.label, pv, thr)
    gbm.fit(trva[feats], trva.label)
    pg_te = gbm.predict_proba(te[feats])[:, 1]

    comp = {
        "Baseline A: sensor alarm rule": metrics_at(te.label, rs_te.values, rule_thr),
        "Baseline B: history-only logistic": metrics_at(te.label, pb_te, thr_b),
        "Gradient boosting (sensors + history)": metrics_at(te.label, pg_te, thr),
    }
    for k, scores, th in [("Baseline A: sensor alarm rule", rs_te.values, rule_thr),
                          ("Baseline B: history-only logistic", pb_te, thr_b),
                          ("Gradient boosting (sensors + history)", pg_te, thr)]:
        c, n = event_recall(te, scores, th)
        comp[k].update(events_caught=c, events_total=n, event_recall=c / max(n, 1),
                       alerts_per_week=float((scores >= th).sum() / (len(te.date.unique()) / 7)))
    res["test_comparison"] = comp
    cmp_df = pd.DataFrame(comp).T.reset_index().rename(columns={"index": "model"})
    cmp_df.to_csv(C.TABLES / "pdm_model_comparison.csv", index=False)

    # curves for charts
    curves = []
    for name, sc in [("Sensor alarm rule", rs_te.values), ("History-only logistic", pb_te), ("Gradient boosting", pg_te)]:
        fpr, tpr, _ = roc_curve(te.label, sc)
        pr, rc, _ = precision_recall_curve(te.label, sc)
        curves.append(pd.DataFrame(dict(model=name, curve="ROC", x=fpr, y=tpr)))
        curves.append(pd.DataFrame(dict(model=name, curve="PR", x=rc, y=pr)))
    pd.concat(curves).to_csv(C.TABLES / "pdm_curves.csv", index=False)

    # permutation importance on the test window (interpretation only)
    sample = te.sample(min(len(te), 6000), random_state=C.SEED)
    pi = permutation_importance(gbm, sample[feats], sample.label, scoring="average_precision", n_repeats=5,
                                random_state=C.SEED)
    imp = pd.DataFrame(dict(feature=feats, importance=pi.importances_mean, std=pi.importances_std)).sort_values(
        "importance", ascending=False)
    imp.to_csv(C.TABLES / "pdm_feature_importance.csv", index=False)

    # decile lift on test
    te_out = te[["equipment_id", "date", "equipment_class", "asset_id", "label"]].assign(risk=pg_te)
    te_out["decile"] = pd.qcut(te_out.risk.rank(method="first"), 10, labels=False) + 1
    lift = te_out.groupby("decile").agg(n=("label", "size"), positives=("label", "sum"), mean_risk=("risk", "mean"))
    lift["failure_rate_pct"] = 100 * lift.positives / lift.n
    lift["lift_vs_base"] = lift.failure_rate_pct / (100 * te_out.label.mean())
    lift.reset_index().to_csv(C.TABLES / "pdm_decile_lift.csv", index=False)
    te_out.to_csv(C.TABLES / "pdm_test_predictions.csv", index=False)

    # current risk register: score every running unit on the last available day
    last = df[df.date == df.date.max()].copy()
    last["failure_risk_14d"] = gbm.predict_proba(last[feats])[:, 1]
    last["risk_band"] = pd.cut(last.failure_risk_14d, [-0.01, thr * 0.5, thr, 1.01], labels=["Low", "Elevated", "High"])
    reg = last.merge(t["equipment"][["equipment_id", "equipment_tag"]], on="equipment_id")[
        ["equipment_id", "equipment_tag", "equipment_class", "asset_id", "criticality", "failure_risk_14d", "risk_band",
         "vibration_mm_s_rel7", "temperature_c_rel7", "days_since_failure", "days_since_pm", "pm_overdue",
         "failures_180d", "down_today"]].sort_values("failure_risk_14d", ascending=False)
    reg.to_csv(C.TABLES / "pdm_risk_register.csv", index=False)

    joblib.dump(dict(model=gbm, features=feats, threshold=thr, horizon_days=H), C.MODELS / "pdm_gbm.joblib")
    joblib.dump(dict(model=base, features=hist_feats, threshold=thr_b), C.MODELS / "pdm_baseline_logistic.joblib")
    res["top_features"] = imp.head(8).to_dict("records")
    (C.OUTPUTS / "pdm_metrics.json").write_text(json.dumps(res, indent=2, default=float))
    print(json.dumps(res, indent=1, default=float))
    print(lift)


if __name__ == "__main__":
    main()
