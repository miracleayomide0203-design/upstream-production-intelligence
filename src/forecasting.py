"""Short-term production forecasting (daily oil, 28-day horizon) with a
rolling-origin backtest.

Run:  python -m src.forecasting

Models
------
1. Naive (last value):     y_hat(t+h) = y(t)
2. Naive 7-day mean:       y_hat(t+h) = mean(y[t-6..t])
3. Decline x uptime (proposed):
   * potential(t) = exp(a + b*t), fitted by least squares on log of the
     "high-uptime" days (rolling 7-day 85th percentile) over the trailing 120 days
   * expected uptime = median(actual / fitted potential) over the trailing 90 days
   * y_hat(t+h) = potential(t+h) x expected uptime
   This mirrors how production engineers forecast: reservoir decline times
   operating efficiency, both observable before the forecast origin.

Backtest: origins every 7 days from 2026-05-03 to 2026-11-02 (each origin uses
only data up to and including the origin day). Metrics: MAE, RMSE, MAPE.
MAPE is used only at field and company level where daily volumes never
approach zero; at well level it would be unstable (shut-in days = 0).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from src import config as C
from src.data_io import load

H = C.FORECAST_HORIZON_DAYS


def f_naive(y: pd.Series, h: int) -> np.ndarray:
    return np.repeat(y.iloc[-1], h)


def f_naive7(y: pd.Series, h: int) -> np.ndarray:
    return np.repeat(y.iloc[-7:].mean(), h)


def f_decline_uptime(y: pd.Series, h: int, fit_days: int = 120, uptime_days: int = 90) -> np.ndarray:
    hist = y.iloc[-fit_days:]
    env = hist.rolling(7, min_periods=4).quantile(0.85).dropna()
    tt = np.arange(len(hist))[-len(env):]
    b, a = np.polyfit(tt, np.log(env.values), 1)
    pot_hist = np.exp(a + b * np.arange(len(hist)))
    uptime = float(np.median((hist.values / pot_hist)[-uptime_days:]))
    fut = np.arange(len(hist), len(hist) + h)
    return np.exp(a + b * fut) * min(uptime, 1.0)


MODELS = {"Naive (last value)": f_naive, "Naive (7-day mean)": f_naive7, "Decline x uptime": f_decline_uptime}


def metrics(y, yhat):
    """MAPE is reported only when no actual is below 10% of the median actual
    (e.g. a full-field turnaround day makes percentage errors meaningless)."""
    e = y - yhat
    mape_ok = np.min(np.abs(y)) > 0.1 * np.median(np.abs(y))
    return dict(MAE=float(np.mean(np.abs(e))), RMSE=float(np.sqrt(np.mean(e ** 2))),
                MAPE=float(100 * np.mean(np.abs(e) / np.abs(y))) if mape_ok else float("nan"))


def backtest(series: pd.Series, origins) -> pd.DataFrame:
    rows = []
    for o in origins:
        hist = series[series.index <= o]
        fut = series[(series.index > o)].iloc[:H]
        if len(fut) < H:
            continue
        for name, f in MODELS.items():
            yhat = f(hist, H)
            for k in range(H):
                rows.append(dict(origin=o, model=name, horizon=k + 1, date=fut.index[k], actual=fut.iloc[k],
                                 forecast=yhat[k]))
    return pd.DataFrame(rows)


def main():
    t = load(["daily_production", "wells", "fields"])
    p = t["daily_production"].merge(t["wells"][["well_id", "field_id"]], on="well_id")
    series = {"Company": p.groupby("date")["oil_bbl"].sum()}
    for fid, g in p.groupby("field_id"):
        series[fid] = g.groupby("date")["oil_bbl"].sum()
    origins = pd.date_range("2026-05-03", "2026-11-02", freq="7D")
    bt_all, summ = [], []
    for name, s in series.items():
        bt = backtest(s.asfreq("D"), origins)
        bt["series"] = name
        bt_all.append(bt)
        for m, g in bt.groupby("model"):
            summ.append(dict(series=name, model=m, n_forecasts=len(g), **metrics(g.actual.values, g.forecast.values)))
    bt_all = pd.concat(bt_all)
    bt_all.to_csv(C.TABLES / "forecast_backtest_points.csv", index=False)
    summ = pd.DataFrame(summ)
    best = summ.loc[summ.groupby("series")["MAE"].idxmin(), ["series", "model"]].rename(columns={"model": "best_model"})
    naive = summ[summ.model == "Naive (7-day mean)"][["series", "MAE"]].rename(columns={"MAE": "naive7_MAE"})
    summ = summ.merge(naive, on="series")
    summ["MAE_skill_vs_naive7_pct"] = 100 * (1 - summ.MAE / summ.naive7_MAE)
    summ.to_csv(C.TABLES / "forecast_backtest_metrics.csv", index=False)
    by_h = bt_all[bt_all.series == "Company"].assign(ae=lambda d: (d.actual - d.forecast).abs()).groupby(
        ["model", "horizon"])["ae"].mean().reset_index().rename(columns={"ae": "MAE"})
    by_h.to_csv(C.TABLES / "forecast_mae_by_horizon.csv", index=False)

    # forward forecast with empirical P10-P90 band from backtest residual ratios by horizon
    fwd = []
    for name, s in series.items():
        s = s.asfreq("D")
        yhat = f_decline_uptime(s, H)
        r = bt_all[(bt_all.series == name) & (bt_all.model == "Decline x uptime")]
        ratio = (r.actual / r.forecast).groupby(r.horizon)
        # smooth the per-horizon quantiles (few origins per horizon -> noisy)
        q10 = ratio.quantile(0.10).rolling(7, center=True, min_periods=1).mean().values
        q90 = ratio.quantile(0.90).rolling(7, center=True, min_periods=1).mean().values
        dates = pd.date_range(s.index.max() + pd.Timedelta(days=1), periods=H)
        fwd.append(pd.DataFrame(dict(series=name, date=dates, forecast=yhat, p10=yhat * q10, p90=yhat * q90)))
    fwd = pd.concat(fwd)
    fwd.to_csv(C.TABLES / "forecast_forward_28d.csv", index=False)
    hist = pd.concat([pd.DataFrame(dict(series=k, date=v.index, actual=v.values)) for k, v in series.items()])
    hist.to_csv(C.TABLES / "forecast_history.csv", index=False)
    out = dict(horizon_days=H, origins=[str(o.date()) for o in origins], metrics=summ.to_dict("records"),
               best=best.to_dict("records"),
               company_next_28d_bopd=float(fwd[fwd.series == "Company"].forecast.mean()),
               company_last_28d_bopd=float(series["Company"].iloc[-28:].mean()))
    (C.OUTPUTS / "forecast_metrics.json").write_text(json.dumps(out, indent=2, default=str))
    print(summ.round(2).to_string())
    print(out["company_next_28d_bopd"], out["company_last_28d_bopd"])


if __name__ == "__main__":
    main()
