"""Build executed Jupyter notebooks (nbformat v4) without requiring Jupyter:
each code cell is executed here, and its printed output and figures are
embedded. Opening them in Jupyter shows the results; re-running works as normal.

Run:  python -m src.make_notebooks
"""
from __future__ import annotations

import base64
import contextlib
import io
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src import config as C

NB = {
    "01_data_quality_and_eda.ipynb": [
        ("md", "# 01 · Data quality and exploratory analysis\n\n*All data is synthetic (seed 42). Portfolio project.*\n\n"
               "Profiles the processed tables, reviews the data-quality log and explores production, water cut and losses."),
        ("code", "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path.cwd().parent)) if pathlib.Path.cwd().name == 'notebooks' else None\n"
                 "import pandas as pd, matplotlib.pyplot as plt\nfrom src import config as C\nfrom src.data_io import load\n"
                 "pd.set_option('display.width', 140)\nt = load()\nfor k, v in t.items():\n    print(f'{k:<22}{len(v):>8,} rows  {v.shape[1]:>3} cols')"),
        ("md", "## Data-quality log\nEvery check performed by `src/clean.py`, with the number of rows affected and the action taken."),
        ("code", "dq = pd.read_csv(C.TABLES / 'dq_log.csv')\nprint(dq[dq.rows_affected > 0][['table','check','rows_affected']].to_string(index=False))"),
        ("md", "## Missing values (raw layer)\nStructural nulls (e.g. `well_id` on facility equipment) are expected by design."),
        ("code", "print(pd.read_csv(C.TABLES / 'missing_values_raw.csv').to_string(index=False))"),
        ("md", "## Production profile"),
        ("code", "p = t['daily_production'].merge(t['wells'][['well_id','field_id']], on='well_id')\n"
                 "d = p.groupby(['date','field_id']).oil_bbl.sum().unstack()\nax = d.plot.area(figsize=(10,3.5), color=C.CATEGORICAL[:4], linewidth=0)\n"
                 "ax.set_ylabel('Oil, bbl/day'); ax.set_title('Daily oil by field'); plt.show()\nprint(p[['oil_bbl','gas_mscf','water_bbl','hours_on']].describe().round(1))"),
        ("md", "## Water-cut trend and distribution of daily oil by lift type"),
        ("code", "m = p.groupby('month')[['oil_bbl','water_bbl']].sum()\nwc = 100*m.water_bbl/(m.water_bbl+m.oil_bbl)\n"
                 "fig, ax = plt.subplots(1,2, figsize=(11,3.4))\nax[0].plot(pd.to_datetime(wc.index), wc, color=C.CATEGORICAL[0], lw=2); ax[0].set_title('Water cut, %')\n"
                 "pl = p.merge(t['wells'][['well_id','lift_type']], on='well_id')\npl.boxplot(column='oil_bbl', by='lift_type', ax=ax[1], grid=False)\n"
                 "ax[1].set_title('Daily oil by lift type'); fig.suptitle(''); plt.tight_layout(); plt.show()"),
        ("md", "## Outlier review\nFlags written by the cleaning step (kept for audit)."),
        ("code", "print(p[['flag_oil_outlier_fixed','flag_oil_imputed','flag_water_sign_fixed']].sum())"),
    ],
    "02_production_loss_and_reliability.ipynb": [
        ("md", "# 02 · Production loss diagnosis and reliability\n\n*Synthetic data. Associations only - no causal claims.*"),
        ("code", "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path.cwd().parent)) if pathlib.Path.cwd().name == 'notebooks' else None\n"
                 "import pandas as pd, json, matplotlib.pyplot as plt\nfrom src import config as C\nT = lambda n: pd.read_csv(C.TABLES / f'{n}.csv')\n"
                 "m = json.loads((C.OUTPUTS/'metrics.json').read_text())\nprint(json.dumps(m['production'], indent=1))"),
        ("md", "## Target-to-actual bridge\n`target - actual = plan variance + logged losses (by category) + unlogged/allocation`"),
        ("code", "print(T('gap_decomposition_waterfall').round(1).to_string(index=False))"),
        ("md", "## Loss Pareto"),
        ("code", "d = T('loss_pareto_by_driver').head(12)\nax = d.iloc[::-1].plot.barh(x='driver', y='lost_oil_bbl', figsize=(9,4), color=C.CATEGORICAL[0], legend=False)\n"
                 "ax.set_xlabel('bbl (24 months)'); plt.tight_layout(); plt.show()\nprint(d[['driver','share_pct','cumulative_pct']].round(1).to_string(index=False))"),
        ("md", "## Reliability KPIs by equipment class\nAvailability, MTBF, MTTR, failure rate and repeat-failure rate (see `src/kpis.py` for formulas)."),
        ("code", "r = T('reliability_by_class')\nprint(r[['equipment_class','n_failures','availability_pct','mtbf_days','mttr_hrs','failures_per_eq_year','repeat_failure_rate_pct']].round(2).to_string(index=False))"),
        ("md", "## Survival analysis\nKaplan-Meier on renewal intervals (repair → next failure, right-censored at study end) and censored Weibull MLE with bootstrap intervals."),
        ("code", "km = T('kaplan_meier_by_class')\nfig, ax = plt.subplots(figsize=(9,3.5))\nfor i, c in enumerate(['Gas Compressor','Power Generator','Crude Export Pump','ESP']):\n"
                 "    k = km[km.equipment_class == c]; ax.step(k.t, k.survival, where='post', label=c, color=C.CATEGORICAL[i])\n"
                 "ax.set_xlabel('days since repair'); ax.set_ylabel('S(t)'); ax.legend(); plt.show()\nprint(T('weibull_by_class').round(2).to_string(index=False))"),
        ("md", "## Ground-truth recovery check\nBecause the data is simulated we can compare estimates with the generator's true parameters (QA only)."),
        ("code", "print(T('ground_truth_recovery').to_string(index=False))"),
        ("md", "## Root-cause regression (well-month panel)\nStandardised OLS coefficients with 95% cluster-bootstrap intervals (clusters = wells). R² and drop-column importance shown."),
        ("code", "print('R2 =', round(m['rca']['r2'],3), ' n =', m['rca']['n_obs'])\nprint(T('rca_regression').round(3).to_string(index=False))"),
    ],
    "03_predictive_maintenance_and_forecasting.ipynb": [
        ("md", "# 03 · Predictive maintenance, forecasting and scenarios\n\n*Synthetic data.*"),
        ("code", "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path.cwd().parent)) if pathlib.Path.cwd().name == 'notebooks' else None\n"
                 "import pandas as pd, json, matplotlib.pyplot as plt\nfrom src import config as C\nT = lambda n: pd.read_csv(C.TABLES / f'{n}.csv')\n"
                 "pm = json.loads((C.OUTPUTS/'pdm_metrics.json').read_text())\nprint('splits:', pm['splits']); print('rows:', pm['rows']); print('positives:', pm['positives'])"),
        ("md", "## Model comparison on the untouched test window"),
        ("code", "print(T('pdm_model_comparison').round(3).to_string(index=False))"),
        ("md", "## Precision-recall curves and decile lift"),
        ("code", "cv = T('pdm_curves'); fig, ax = plt.subplots(1,2, figsize=(11,3.5))\nfor i, mdl in enumerate(['Sensor alarm rule','History-only logistic','Gradient boosting']):\n"
                 "    d = cv[(cv.model==mdl)&(cv.curve=='PR')]; ax[0].plot(d.x, d.y, label=mdl, color=C.CATEGORICAL[i])\n"
                 "ax[0].set_xlabel('recall'); ax[0].set_ylabel('precision'); ax[0].legend()\nl = T('pdm_decile_lift'); ax[1].bar(l.decile, l.failure_rate_pct, color=C.CATEGORICAL[0])\n"
                 "ax[1].set_xlabel('risk decile'); ax[1].set_ylabel('14-day failure rate %'); plt.tight_layout(); plt.show()"),
        ("md", "## Feature importance (permutation, PR-AUC drop)"),
        ("code", "print(T('pdm_feature_importance').head(12).round(4).to_string(index=False))"),
        ("md", "## Forecast backtest (27 weekly origins × 28-day horizon)"),
        ("code", "print(T('forecast_backtest_metrics').round(2).to_string(index=False))"),
        ("md", "## Downtime-reduction scenarios (trailing 12 months)"),
        ("code", "s = T('scenario_downtime_reduction')\nprint(s.pivot(index='scenario', columns='reduction_pct', values='recovered_bopd').round(1).to_string())"),
    ],
}


def run_cell(src, ns):
    out = io.StringIO()
    figs = []
    real_show = plt.show

    def capture_show(*a, **k):
        for num in plt.get_fignums():
            buf = io.BytesIO()
            plt.figure(num).savefig(buf, format="png", dpi=90, bbox_inches="tight")
            figs.append(base64.b64encode(buf.getvalue()).decode())
        plt.close("all")
    plt.show = capture_show
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(src, "<cell>", "exec"), ns)
    finally:
        plt.show = real_show
    outputs = []
    if out.getvalue():
        outputs.append({"output_type": "stream", "name": "stdout", "text": out.getvalue().splitlines(True)})
    for f in figs:
        outputs.append({"output_type": "display_data", "data": {"image/png": f, "text/plain": ["<Figure>"]}, "metadata": {}})
    return outputs


def main():
    import os
    os.chdir(C.ROOT)
    for name, cells in NB.items():
        ns, nb_cells, n = {"__name__": "__main__"}, [], 1
        for kind, src in cells:
            if kind == "md":
                nb_cells.append({"cell_type": "markdown", "metadata": {}, "source": src.splitlines(True)})
            else:
                outs = run_cell(src, ns)
                nb_cells.append({"cell_type": "code", "metadata": {}, "execution_count": n, "outputs": outs,
                                 "source": src.splitlines(True)})
                n += 1
        nb = {"cells": nb_cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                              "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
        (C.ROOT / "notebooks" / name).write_text(json.dumps(nb, indent=1))
        print("notebook:", name, len(nb_cells), "cells")


if __name__ == "__main__":
    main()
