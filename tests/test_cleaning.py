"""Tests for cleaning transformations and invariants of the processed layer."""
import json

import numpy as np
import pandas as pd
import pytest

from src import clean
from src import config as C
from src.data_io import load


def test_parse_mixed_dates():
    s = pd.Series(["2025-03-04", "04/03/2025", "2025-12-31"])
    out, n_alt = clean.parse_mixed_dates(s)
    assert n_alt == 1
    assert (out == pd.to_datetime(["2025-03-04", "2025-03-04", "2025-12-31"])).all()


def test_norm_id():
    out, n = clean.norm_id(pd.Series([" w001", "W002"]))
    assert out.tolist() == ["W001", "W002"] and n == 1


def _toy_prod():
    dates = pd.date_range("2025-01-01", periods=20).strftime("%Y-%m-%d").tolist()
    df = pd.DataFrame({"date": dates, "well_id": "W001", "hours_on": 24.0, "oil_bbl": 1000.0, "gas_mscf": 500.0,
                       "water_bbl": 200.0, "gas_unit": "MSCF", "tubing_head_pressure_psi": 500.0,
                       "choke_size_64th": 32})
    df.loc[3, "gas_mscf"], df.loc[3, "gas_unit"] = 0.5, "MMSCF"
    df.loc[5, "water_bbl"] = -200.0
    df.loc[8, "oil_bbl"] = 10000.0       # 10x keying error
    df.loc[11, "oil_bbl"] = np.nan
    df = pd.concat([df, df.iloc[[2]]], ignore_index=True)   # duplicate
    return df


def test_clean_production_fixes_all_defects():
    clean.LOG.clear()
    out = clean.clean_production(_toy_prod(), pd.DataFrame({"well_id": ["W001"]}))
    assert len(out) == 20
    assert out.gas_mscf.eq(500).all()
    assert (out.water_bbl >= 0).all()
    assert out.oil_bbl.max() == pytest.approx(1000)
    assert out.oil_bbl.notna().all() and out.flag_oil_imputed.sum() == 1
    assert out.water_cut_pct.round(4).eq(round(100 * 200 / 1200, 4)).all()


@pytest.fixture(scope="module")
def processed():
    return load()


def test_processed_invariants(processed):
    p = processed["daily_production"]
    assert not p.duplicated(["date", "well_id"]).any()
    assert (p[["oil_bbl", "gas_mscf", "water_bbl"]] >= 0).all().all()
    assert p.hours_on.between(0, 24).all()
    assert p.oil_bbl.notna().all()
    assert len(p) >= 10_000
    assert p.date.min() == pd.Timestamp(C.START_DATE) and p.date.max() == pd.Timestamp(C.END_DATE)
    assert p.month.nunique() == 24


def test_referential_integrity(processed):
    d = processed
    assert d["daily_production"].well_id.isin(d["wells"].well_id).all()
    assert d["wells"].asset_id.isin(d["assets"].asset_id).all()
    assert d["assets"].field_id.isin(d["fields"].field_id).all()
    assert d["equipment"].asset_id.isin(d["assets"].asset_id).all()
    assert d["downtime_events"].equipment_id.isin(d["equipment"].equipment_id).all()
    assert d["work_orders"].equipment_id.isin(d["equipment"].equipment_id).all()
    assert d["maintenance_costs"].wo_id.isin(d["work_orders"].wo_id).all()
    ev_ids = set(d["downtime_events"].event_id) | set(d["operational_events"].event_id)
    assert d["production_losses"].event_id.isin(ev_ids).all()
    assert (d["downtime_events"].end_ts > d["downtime_events"].start_ts).all()


def test_units_consistent(processed):
    par = processed["equipment_parameters"]
    assert par.temp_unit.eq("C").all() and par.temperature_c.dropna().lt(150).all()
    assert par.vibration_mm_s.dropna().lt(100).all()
    assert processed["daily_production"].gas_unit.eq("MSCF").all()
    ft = processed["fluid_measurements"]
    assert ft.water_cut_pct.between(1, 100).mean() > 0.97


def test_all_injected_defects_detected():
    inj = json.loads((C.RAW / "_injected_defects.json").read_text())
    dq = pd.read_csv(C.TABLES / "dq_log.csv")
    pairs = {"production_duplicates": "Exact duplicate rows", "production_gas_in_mmscf": "Gas reported in MMscf instead of Mscf",
             "production_negative_water": "Negative water volumes", "downtime_start_end_swapped": "End timestamp before start",
             "cost_duplicates": "Exact duplicate cost lines", "params_temp_in_fahrenheit": "Temperature reported in Fahrenheit"}
    for k, check in pairs.items():
        assert dq.loc[dq.check == check, "rows_affected"].sum() == inj[k], k
