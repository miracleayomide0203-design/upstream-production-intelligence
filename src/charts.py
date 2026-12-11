"""Static charts (matplotlib) generated from analysis outputs, for the PDF
summary, notebooks and image slides. Every chart reads outputs/tables/*.csv.

Run:  python -m src.charts
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mt
import numpy as np
import pandas as pd

from src import config as C

plt.rcParams.update({
    "font.family": ["Inter", "DejaVu Sans"], "font.size": 9.5, "axes.edgecolor": C.GRID,
    "axes.labelcolor": C.INK_2, "xtick.color": C.INK_2, "ytick.color": C.INK_2, "axes.grid": True,
    "grid.color": C.GRID, "grid.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "axes.titleweight": "semibold", "axes.titlesize": 11, "axes.titlecolor": C.INK,
    "axes.titlelocation": "left", "legend.frameon": False, "figure.dpi": 200, "savefig.dpi": 200,
    "axes.axisbelow": True,
})
CAT_COLORS = {
    "Unplanned Equipment Failure": C.CATEGORICAL[0], "Third-Party Export Restriction": C.CATEGORICAL[1],
    "Planned Maintenance": C.CATEGORICAL[2], "Well / Reservoir Intervention": C.CATEGORICAL[3],
    "Weather / Flooding": C.CATEGORICAL[4],
}


def T(name):
    return pd.read_csv(C.TABLES / f"{name}.csv")


def _save(fig, name):
    fig.savefig(C.CHARTS / f"{name}.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def kfmt(ax, axis="y"):
    f = mt.FuncFormatter(lambda v, _: f"{v / 1000:,.0f}k" if abs(v) >= 1000 else f"{v:,.0f}")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(f)


def actual_vs_target():
    c = T("monthly_company_performance")
    fig, ax = plt.subplots(figsize=(8, 3.4))
    x = pd.to_datetime(c.month)
    ax.fill_between(x, c.actual_bopd, c.target_bopd, where=c.target_bopd > c.actual_bopd, color=C.STATUS["critical"],
                    alpha=0.08, step=None, label="Shortfall")
    ax.plot(x, c.target_bopd, color=C.NEUTRAL, lw=2, ls="--", label="Business-plan target")
    ax.plot(x, c.actual_bopd, color=C.TEAL, lw=2.2, marker="o", ms=4, label="Actual")
    ax.set_ylabel("Oil, bopd (monthly average)")
    kfmt(ax)
    ax.legend(loc="upper right", ncol=3)
    ax.set_title("Actual production vs target")
    _save(fig, "actual_vs_target")


def loss_pareto():
    d = T("loss_pareto_by_driver").head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    cols = [CAT_COLORS[c] for c in d.loss_category]
    ax.barh(d.driver, d.lost_oil_bbl, color=cols, height=0.62, edgecolor="white", linewidth=2)
    for y, (v, s) in enumerate(zip(d.lost_oil_bbl, d.share_pct)):
        ax.text(v + d.lost_oil_bbl.max() * 0.01, y, f"{v / 1000:,.0f}k bbl  ({s:.1f}%)", va="center", fontsize=8.5, color=C.INK)
    kfmt(ax, "x")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, d.lost_oil_bbl.max() * 1.28)
    ax.set_xlabel("Logged oil loss, bbl (24 months)")
    handles = [plt.Rectangle((0, 0), 1, 1, color=v) for v in CAT_COLORS.values()]
    ax.legend(handles, CAT_COLORS.keys(), loc="lower right", fontsize=7.5)
    ax.set_title("Top 10 production-loss drivers")
    _save(fig, "loss_pareto")


def gap_waterfall():
    w = T("gap_decomposition_waterfall")
    fig, ax = plt.subplots(figsize=(8, 3.6))
    labels = ["Target", "Plan vs\npotential", "Equipment\nfailure", "Export\nrestriction", "Planned\nmaint.",
              "Well\nintervention", "Weather", "Unlogged /\nallocation", "Actual"]
    names = w.component.tolist()
    order_map = {"Business-plan target": 0, "Plan vs test potential (decline / plan optimism)": 1,
                 "Unplanned Equipment Failure": 2, "Third-Party Export Restriction": 3, "Planned Maintenance": 4,
                 "Well / Reservoir Intervention": 5, "Weather / Flooding": 6, "Unlogged loss & allocation variance": 7,
                 "Actual production": 8}
    w = w.assign(o=w.component.map(order_map)).sort_values("o")
    level = w.bbl.iloc[0]
    for i, r in enumerate(w.itertuples()):
        if r.kind == "total":
            ax.bar(i, r.bbl / 1e6, color=C.NAVY if i == 0 else C.TEAL, width=0.6)
            ax.text(i, r.bbl / 1e6 + 0.03, f"{r.bbl / 1e6:.2f}M", ha="center", fontsize=8.5)
        else:
            bottom = (level - r.bbl) / 1e6
            ax.bar(i, r.bbl / 1e6, bottom=bottom, color=C.STATUS["critical"] if r.bbl > 0 else C.STATUS["good"], width=0.6)
            ax.text(i, level / 1e6 + 0.03, f"-{r.bbl / 1e3:,.0f}k", ha="center", fontsize=8)
            level -= r.bbl
    ax.set_xticks(range(len(labels)), labels, fontsize=8)
    lo = w[w.kind == "total"].bbl.min() / 1e6
    ax.set_ylim(lo * 0.9, w.bbl.iloc[0] / 1e6 * 1.02)
    ax.set_ylabel("Oil, million bbl (axis starts at 17M)")
    ax.grid(axis="x", visible=False)
    ax.set_title("From target to actual: where the 1.59M bbl gap went")
    _save(fig, "gap_waterfall")


def reliability():
    r = T("reliability_by_class").sort_values("unplanned_downtime_hrs")
    fig, axs = plt.subplots(1, 2, figsize=(8, 3.4), sharey=True)
    axs[0].barh(r.equipment_class, r.n_failures, color=C.CATEGORICAL[0], height=0.6)
    axs[0].set_title("Failures (24 months)")
    axs[1].barh(r.equipment_class, r.mttr_hrs, color=C.CATEGORICAL[1], height=0.6)
    axs[1].set_title("MTTR, hours")
    for ax, col in zip(axs, ["n_failures", "mttr_hrs"]):
        ax.grid(axis="y", visible=False)
        for y, v in enumerate(r[col]):
            ax.text(v, y, f" {v:,.0f}", va="center", fontsize=8)
    fig.tight_layout()
    _save(fig, "reliability_by_class")


def km_curves():
    km = T("kaplan_meier_by_class")
    cls = ["Gas Compressor", "Power Generator", "Crude Export Pump", "ESP"]
    fig, ax = plt.subplots(figsize=(8, 3.4))
    for i, c in enumerate(cls):
        d = km[km.equipment_class == c]
        ax.step(d.t, d.survival, where="post", color=C.CATEGORICAL[i], lw=2, label=c)
    ax.set_xlabel("Days since last repair")
    ax.set_ylabel("Probability still running")
    ax.yaxis.set_major_formatter(mt.PercentFormatter(1.0))
    ax.set_xlim(0, km[km.equipment_class.isin(cls)].t.max() * 1.05)
    ax.legend(loc="upper right")
    ax.set_title("Kaplan-Meier survival after repair")
    _save(fig, "km_curves")


def pdm_curves():
    cv = T("pdm_curves")
    fig, axs = plt.subplots(1, 2, figsize=(8, 3.3))
    for i, m in enumerate(["Sensor alarm rule", "History-only logistic", "Gradient boosting"]):
        for ax, curve in zip(axs, ["ROC", "PR"]):
            d = cv[(cv.model == m) & (cv.curve == curve)]
            ax.plot(d.x, d.y, color=C.CATEGORICAL[i], lw=2, label=m)
    axs[0].plot([0, 1], [0, 1], color=C.NEUTRAL, ls=":", lw=1)
    axs[0].set(xlabel="False positive rate", ylabel="True positive rate", title="ROC (test window)")
    axs[1].set(xlabel="Recall", ylabel="Precision", title="Precision-recall (test window)")
    axs[1].legend(loc="upper right", fontsize=7.5)
    fig.tight_layout()
    _save(fig, "pdm_curves")


def forecast_fan():
    h = T("forecast_history")
    f = T("forecast_forward_28d")
    h = h[h.series == "Company"].tail(120)
    f = f[f.series == "Company"]
    fig, ax = plt.subplots(figsize=(8, 3.3))
    ax.plot(pd.to_datetime(h.date), h.actual, color=C.INK_2, lw=1.2, label="Actual (daily)")
    ax.fill_between(pd.to_datetime(f.date), f.p10, f.p90, color=C.TEAL, alpha=0.18, label="P10-P90 (backtest)")
    ax.plot(pd.to_datetime(f.date), f.forecast, color=C.TEAL, lw=2.2, label="Forecast: decline x uptime")
    kfmt(ax)
    ax.set_ylabel("Oil, bopd")
    ax.legend(loc="lower left", ncol=3, fontsize=8)
    ax.set_title("28-day company forecast")
    _save(fig, "forecast_fan")


def scenario():
    s = T("scenario_downtime_reduction")
    keep = ["All unplanned equipment failures", "Third-party export restrictions", "Planned maintenance deferment",
            "ESP failures", "Gas compressor failures"]
    s = s[s.scenario.isin(keep)]
    fig, ax = plt.subplots(figsize=(8, 3.4))
    w = 0.18
    for i, r in enumerate([5, 10, 15, 20]):
        d = s[s.reduction_pct == r].set_index("scenario").loc[keep]
        ax.bar(np.arange(len(keep)) + (i - 1.5) * w, d.recovered_bopd, width=w - 0.02, color=C.SEQ_BLUE[i + 2],
               label=f"-{r}%")
    ax.set_xticks(range(len(keep)), [k.replace(" ", "\n", 2) for k in keep], fontsize=8)
    ax.set_ylabel("Recovered oil, bopd")
    ax.grid(axis="x", visible=False)
    ax.set_ylim(0, s.recovered_bopd.max() * 1.3)
    ax.legend(title="Downtime reduction", ncol=4, loc="upper right", fontsize=8, title_fontsize=8)
    ax.set_title("Scenario: oil recovered by reducing downtime (last 12 months basis)")
    _save(fig, "scenario")


def backlog():
    b = T("backlog_weekly")
    fig, ax = plt.subplots(figsize=(8, 3.0))
    ax.plot(pd.to_datetime(b.date), b.open_wos, color=C.CATEGORICAL[1], lw=2, label="Open work orders")
    ax.plot(pd.to_datetime(b.date), b.open_over_30d, color=C.CATEGORICAL[0], lw=2, label="Open > 30 days")
    ax.set_ylabel("Work orders")
    ax.legend(loc="upper left")
    ax.set_title("Maintenance backlog (weekly snapshot)")
    _save(fig, "backlog")


def cost_monthly():
    c = T("cost_by_month_wotype")
    c = c[c.month <= C.END_DATE[:7]]
    pv = c.pivot(index="month", columns="wo_type", values="amount_usd").fillna(0)
    fig, ax = plt.subplots(figsize=(8, 3.2))
    bottom = np.zeros(len(pv))
    for i, col in enumerate(["Corrective", "Preventive", "Corrective (Deferrable)"]):
        if col in pv:
            ax.bar(pd.to_datetime(pv.index), pv[col] / 1e3, bottom=bottom, width=24, color=C.CATEGORICAL[i],
                   label=col, edgecolor="white", linewidth=1)
            bottom += pv[col].values / 1e3
    ax.set_ylabel("USD thousand")
    ax.legend(loc="upper left", ncol=3, fontsize=8)
    ax.set_title("Monthly maintenance cost by work type")
    _save(fig, "cost_monthly")


def main():
    for f in (actual_vs_target, loss_pareto, gap_waterfall, reliability, km_curves, pdm_curves, forecast_fan,
              scenario, backlog, cost_monthly):
        f()
        print("chart:", f.__name__)


if __name__ == "__main__":
    main()
