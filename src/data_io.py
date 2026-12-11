"""Shared loader for processed tables (used by pipeline, tests and dashboard)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from src import config as C

DATE_COLS = {
    "daily_production": ["date"],
    "downtime_events": ["start_ts", "end_ts"],
    "operational_events": ["start_ts", "end_ts"],
    "production_losses": ["date"],
    "fluid_measurements": ["test_date"],
    "equipment_parameters": ["date"],
    "work_orders": ["created_ts", "scheduled_date", "actual_start_ts", "actual_finish_ts", "cancelled_ts"],
    "maintenance_costs": ["cost_date"],
}
TABLES = ["fields", "assets", "wells", "equipment", "downtime_events", "operational_events",
          "daily_production", "production_targets", "production_losses", "fluid_measurements",
          "equipment_parameters", "work_orders", "maintenance_costs"]


def load(names=None, folder: Path | None = None) -> dict[str, pd.DataFrame]:
    folder = folder or C.PROCESSED
    out = {}
    for n in names or TABLES:
        df = pd.read_csv(folder / f"{n}.csv", low_memory=False)
        for c in DATE_COLS.get(n, []):
            df[c] = pd.to_datetime(df[c])
        out[n] = df
    return out
