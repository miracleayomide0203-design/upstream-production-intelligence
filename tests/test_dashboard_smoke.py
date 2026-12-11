"""Smoke test: executes every dashboard page end-to-end with stand-in
Streamlit and Plotly modules. It verifies that all data logic, filtering and
KPI code paths run without error for default and narrowed filters. (It does
not render the UI - run `streamlit run dashboard/app.py` for that.)"""
import datetime as dt
import importlib
import sys
import types
from unittest.mock import MagicMock

import pandas as pd
import pytest


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeSt(types.ModuleType):
    page = None
    overrides = {}

    def __init__(self):
        super().__init__("streamlit")
        self.__version__ = "1.50.0"
        self.sidebar = self
        self.session_state = {}
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cache_data(self, *a, **k):
        if a and callable(a[0]):
            return a[0]
        return lambda f: f

    def columns(self, spec, **k):
        n = spec if isinstance(spec, int) else len(spec)
        return [self] * n

    def tabs(self, names):
        return [self] * len(names)

    def expander(self, *a, **k):
        return _Ctx()

    def radio(self, label, options, index=0, **k):
        if label == "Navigate" and self.page:
            return self.page
        return options[index]

    def selectbox(self, label, options, index=0, **k):
        return list(options)[index]

    def multiselect(self, label, options, default=None, **k):
        if label in self.overrides:
            return self.overrides[label]
        return list(default or [])

    def date_input(self, label, value=None, **k):
        return self.overrides.get("Date range", value)

    def slider(self, label, min_value=None, max_value=None, value=None, *a, **k):
        return value

    def number_input(self, label, min_value=None, max_value=None, value=None, *a, **k):
        return value

    def __getattr__(self, name):          # markdown, caption, write, plotly_chart, dataframe, download_button...
        def f(*a, **k):
            self.calls.append(name)
            return None
        return f


PAGES = ["Executive Overview", "Production Performance", "Production Loss Intelligence", "Asset Reliability",
         "Predictive Maintenance", "Maintenance Cost Analysis", "Production Forecasting", "Scenario Modelling"]


def _run(page, overrides=None):
    fake = FakeSt()
    fake.page = page
    fake.overrides = overrides or {}
    plotly = MagicMock()
    sys.modules.update({"streamlit": fake, "plotly": plotly, "plotly.express": plotly.express,
                        "plotly.graph_objects": plotly.graph_objects})
    sys.modules.pop("app", None)
    importlib.import_module("app")
    return fake


@pytest.mark.parametrize("page", PAGES)
def test_page_runs_default_filters(page):
    fake = _run(page)
    assert "plotly_chart" in fake.calls or "dataframe" in fake.calls


@pytest.mark.parametrize("page", PAGES)
def test_page_runs_narrow_filters(page):
    fake = _run(page, {"Field": ["F02"], "Asset": ["A03"], "Date range": (dt.date(2026, 3, 1), dt.date(2026, 8, 15))})
    assert "plotly_chart" in fake.calls or "dataframe" in fake.calls


def test_filter_logic_and_prorated_targets():
    import data_layer as DL
    d = DL.load_everything()
    full = DL.apply(d, DL.Filters(pd.Timestamp("2025-01-01"), pd.Timestamp("2025-01-31"), [], [], []))
    half = DL.apply(d, DL.Filters(pd.Timestamp("2025-01-01"), pd.Timestamp("2025-01-15"), [], [], []))
    assert half["targets"].target_oil_bbl.sum() == pytest.approx(full["targets"].target_oil_bbl.sum() * 15 / 31)
    f2 = DL.apply(d, DL.Filters(pd.Timestamp("2025-01-01"), pd.Timestamp("2025-12-31"), ["F02"], [], []))
    assert set(f2["prod"].field_id) == {"F02"}
    k = DL.headline_kpis(DL.apply(d, DL.Filters(pd.Timestamp("2024-12-01"), pd.Timestamp("2026-11-30"), [], [], [])),
                         "2024-12-01", "2026-11-30")
    import json
    from src import config as C
    m = json.loads((C.OUTPUTS / "metrics.json").read_text())
    assert k["attainment_pct"] == pytest.approx(m["production"]["attainment_pct"], abs=1e-6)
    assert k["n_failures"] == m["reliability"]["n_failures"]
