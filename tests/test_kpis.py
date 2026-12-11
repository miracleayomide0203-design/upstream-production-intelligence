"""Unit tests for KPI formulas (hand-computed expectations)."""
import math

import numpy as np
import pandas as pd
import pytest

from src import kpis


def test_attainment_and_efficiency():
    assert kpis.attainment(90, 100) == pytest.approx(90.0)
    assert math.isnan(kpis.attainment(10, 0))
    assert kpis.production_efficiency(90, 10) == pytest.approx(90.0)


def test_availability_mtbf_mttr():
    assert kpis.availability(1000, 50) == pytest.approx(95.0)
    assert kpis.availability(100, 150) == 0.0          # floored
    assert kpis.mtbf_hours(1000, 4) == 250
    assert math.isnan(kpis.mtbf_hours(1000, 0))        # censored -> undefined
    assert kpis.mttr_hours(30, 3) == 10


def test_water_cut_and_cost_per_boe():
    assert kpis.water_cut(60, 40) == pytest.approx(40.0)
    # 600 Mscf gas = 100 boe; 900 bbl oil -> 1000 boe
    assert kpis.cost_per_boe(5000, 900, 600) == pytest.approx(5.0)


def _events():
    t = pd.Timestamp
    return pd.DataFrame({
        "event_id": ["a", "b", "c", "d", "e"],
        "equipment_id": ["E1", "E1", "E1", "E2", "E2"],
        "start_ts": [t("2025-01-01"), t("2025-02-01"), t("2025-08-01"), t("2025-01-10"), t("2025-01-15")],
        "end_ts": [t("2025-01-02"), t("2025-02-02"), t("2025-08-02"), t("2025-01-11"), t("2025-01-15 12:00")],
        "downtime_type": ["Unplanned", "Unplanned", "Unplanned", "Unplanned", "Planned"],
        "equipment_class": ["Pump", "Pump", "Pump", "Fan", "Fan"],
    })


def test_repeat_failures():
    ev = _events()
    rep = kpis.repeat_failures(ev, 90)
    # b is 30 days after a ends -> repeat; c is ~180 days after b -> not; d first on E2; e planned (ignored)
    assert rep.tolist() == [False, True, False, False, False]
    assert kpis.repeat_failure_rate(ev, 90) == pytest.approx(100 / 4)


def test_reliability_table_hand_calc():
    ev = _events()
    eq = pd.DataFrame({"equipment_id": ["E1", "E2"], "equipment_class": ["Pump", "Fan"]})
    r = kpis.reliability_table(ev, eq, "2025-01-01", "2025-12-31", by="equipment_class").set_index("equipment_class")
    period_h = 365 * 24
    assert r.loc["Pump", "n_failures"] == 3
    assert r.loc["Pump", "unplanned_downtime_hrs"] == pytest.approx(72)
    assert r.loc["Pump", "mttr_hrs"] == pytest.approx(24)
    assert r.loc["Pump", "availability_pct"] == pytest.approx(100 * (period_h - 72) / period_h)
    assert r.loc["Pump", "mtbf_days"] == pytest.approx((period_h - 72) / 3 / 24)
    assert r.loc["Fan", "planned_downtime_hrs"] == pytest.approx(12)
    assert r.loc["Fan", "availability_pct"] == pytest.approx(100 * (period_h - 36) / period_h)


def test_reliability_clips_to_period():
    ev = _events()
    eq = pd.DataFrame({"equipment_id": ["E1", "E2"], "equipment_class": ["Pump", "Fan"]})
    r = kpis.reliability_table(ev, eq, "2025-01-01", "2025-01-01 ", by="equipment_class").set_index("equipment_class")
    assert r.loc["Pump", "unplanned_downtime_hrs"] == pytest.approx(24)


def test_backlog_and_pm_compliance():
    t = pd.Timestamp
    wo = pd.DataFrame({
        "created_ts": [t("2025-01-01"), t("2025-01-05"), t("2025-01-10")],
        "actual_finish_ts": [t("2025-01-03"), pd.NaT, t("2025-02-20")],
        "status": ["Completed", "Open", "Completed"], "labour_hours": [4.0, 6.0, 10.0],
        "wo_type": ["Preventive", "Corrective", "Preventive"],
        "scheduled_date": [t("2025-01-01"), t("2025-01-05"), t("2025-01-10")],
        "actual_start_ts": [t("2025-01-02"), pd.NaT, t("2025-02-19")],
    })
    b = kpis.backlog_series(wo, pd.DatetimeIndex(["2025-01-02", "2025-01-20"]), 10)
    assert b.open_wos.tolist() == [1, 2]
    assert b.open_labour_hrs.tolist() == [4.0, 16.0]
    assert b.backlog_crew_weeks.iloc[1] == pytest.approx(1.6)
    assert kpis.pm_compliance(wo) == pytest.approx(50.0)   # one on time, one 40 days late


def test_kpi_definitions_complete():
    names = {k[0] for k in kpis.KPI_DEFINITIONS}
    for required in ["Production attainment", "MTBF", "MTTR", "Equipment availability", "Repeat-failure rate",
                     "Maintenance cost per boe", "Water cut", "Maintenance backlog", "Production efficiency"]:
        assert required in names
