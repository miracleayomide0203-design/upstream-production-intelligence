"""Central configuration: paths, simulation window, palette.

All data in this project is SYNTHETIC. The operator "Kestrel Upstream" and all
fields, assets, wells and equipment are fictional.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
OUTPUTS = ROOT / "outputs"
TABLES = OUTPUTS / "tables"
CHARTS = OUTPUTS / "charts"
MODELS = ROOT / "models"
SQL_DIR = ROOT / "sql"
PRESENTATION = ROOT / "presentation"

for _p in (RAW, PROCESSED, TABLES, CHARTS, MODELS, PRESENTATION):
    _p.mkdir(parents=True, exist_ok=True)

SEED = 42
START_DATE = "2024-12-01"
END_DATE = "2026-11-30"          # inclusive -> 730 days / 24 months
COMPANY = "Kestrel Upstream (fictional)"
DISCLAIMER = ("Independent portfolio project. All data is synthetic and generated "
              "programmatically (seed 42). Results do not represent any real company.")

# Illustrative economic assumption, used ONLY where explicitly labelled.
ASSUMED_OIL_PRICE_USD = 65.0     # USD/bbl, illustrative flat realised price
BOE_PER_MSCF = 1 / 6.0           # 6 Mscf gas = 1 boe (industry convention)

# Prediction / forecasting settings
PDM_HORIZON_DAYS = 14
FORECAST_HORIZON_DAYS = 28

# ---------------------------------------------------------------- palette
# Validated categorical order (dataviz reference instance), UI chrome in navy.
NAVY = "#0B1F3A"
NAVY_2 = "#13294B"
INK = "#191919"
INK_2 = "#5F6B7A"
GRID = "#E6EAF0"
SURFACE = "#FFFFFF"
CANVAS = "#F4F6FA"
TEAL = "#0E8F9B"        # single-series accent (brand)
CATEGORICAL = ["#257de0", "#f47230", "#00b894", "#f2a600",
               "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SEQ_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
STATUS = {"good": "#0aac23", "warning": "#fbb315", "serious": "#f18a59", "critical": "#dc3c3d"}
NEUTRAL = "#9AA5B4"
