"""Reproducibility, reconciliation and model-validation guards."""
import hashlib
import json
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from src import config as C
from src import forecasting as FC
from src import predictive_maintenance as PDM


def _md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()


def test_generator_is_deterministic():
    files = ["daily_production.csv", "downtime_events.csv", "maintenance_costs.csv"]
    before = {f: _md5(C.RAW / f) for f in files}
    subprocess.run([sys.executable, "-m", "src.generate_data"], cwd=C.ROOT, check=True, capture_output=True)
    after = {f: _md5(C.RAW / f) for f in files}
    assert before == after


def test_loss_records_reconcile_with_production():
    p = pd.read_csv(C.PROCESSED / "daily_production.csv")
    loss = pd.read_csv(C.PROCESSED / "production_losses.csv")
    gt = json.loads((C.MODELS / "ground_truth.json").read_text())
    # actual + logged losses must not exceed true potential (unlogged trips make up the rest)
    assert p.oil_bbl.sum() + loss.lost_oil_bbl.sum() <= gt["true_potential_oil_bbl"] * 1.01
    # and logged losses explain most (but not all) of the deferment
    defer = gt["true_potential_oil_bbl"] - gt["true_actual_oil_bbl"]
    assert 0.6 < loss.lost_oil_bbl.sum() / defer < 0.99


def test_pdm_splits_are_ordered_with_embargo():
    s = {k: (pd.Timestamp(a), pd.Timestamp(b)) for k, (a, b) in PDM.SPLITS.items()}
    assert (s["valid"][0] - s["train"][1]).days >= PDM.H
    assert (s["test"][0] - s["valid"][1]).days >= PDM.H
    assert s["test"][1] <= pd.Timestamp(C.END_DATE) - pd.Timedelta(days=PDM.H)


def test_pdm_features_exclude_label_and_future():
    feats, hist = PDM.feature_lists(pd.DataFrame(columns=[
        "vibration_mm_s_m7", "vibration_mm_s_rel7", "label", "days_to_next_failure", "runtime_m7", "cls_ESP",
        "days_since_failure", "failures_180d", "days_since_pm", "pm_overdue", "age_years"]))
    assert "label" not in feats and "days_to_next_failure" not in feats


def test_pdm_metrics_file_sane():
    m = json.loads((C.OUTPUTS / "pdm_metrics.json").read_text())
    g = m["test_comparison"]["Gradient boosting (sensors + history)"]
    assert 0.5 <= g["roc_auc"] <= 1 and 0 <= g["pr_auc"] <= 1
    assert g["pr_auc"] > m["base_rate_test"]           # better than random ranking
    assert m["rows"]["test"] > 0 and m["positives"]["test"] > 0


def test_decline_model_recovers_exponential():
    t = np.arange(200)
    y = pd.Series(10000 * np.exp(-0.002 * t), index=pd.date_range("2025-01-01", periods=200))
    f = FC.f_decline_uptime(y, 10)
    expected = 10000 * np.exp(-0.002 * np.arange(200, 210))
    assert np.allclose(f, expected, rtol=0.01)


def test_forecast_metrics_and_mape_guard():
    m = FC.metrics(np.array([100.0, 200.0]), np.array([110.0, 180.0]))
    assert m["MAE"] == pytest.approx(15) and m["MAPE"] == pytest.approx(10)
    assert np.isnan(FC.metrics(np.array([0.0, 200.0, 200.0]), np.array([10.0, 190.0, 190.0]))["MAPE"])


def test_forecast_beats_naive_at_company_level():
    fm = pd.read_csv(C.TABLES / "forecast_backtest_metrics.csv")
    c = fm[fm.series == "Company"].set_index("model")
    assert c.loc["Decline x uptime", "MAE"] < c.loc["Naive (7-day mean)", "MAE"]
