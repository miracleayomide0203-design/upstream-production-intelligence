"""End-to-end pipeline: data -> cleaning -> SQL -> analytics -> models -> charts
-> data dictionary -> presentation -> executive summary PDF.

Usage:  python run_pipeline.py            (full run, ~1 minute)
        python run_pipeline.py --no-docs  (skip PowerPoint / PDF / methodology / notebooks)
Then:   python -m pytest -q  and  python -m src.qa
"""
import sys
import time

from src import (analytics, build_data_dictionary, build_methodology, charts, clean, forecasting, generate_data,
                 make_notebooks, predictive_maintenance, sql_analysis)

STEPS = [
    ("1. Generate synthetic raw data", generate_data.main),
    ("2. Clean, validate, reconcile", clean.main),
    ("3. SQL analysis + cross-check", lambda: sql_analysis.cross_check(sql_analysis.run_all())),
    ("4. KPIs, loss diagnosis, reliability, RCA, scenarios", analytics.main),
    ("5. Predictive maintenance model", predictive_maintenance.main),
    ("6. Production forecasting backtest", forecasting.main),
    ("7. Static charts", charts.main),
    ("8. Data dictionary", build_data_dictionary.main),
]


def main():
    steps = list(STEPS)
    if "--no-docs" not in sys.argv:
        import importlib

        def lazy(mod):  # these modules read pipeline outputs at import time
            return lambda: importlib.import_module(f"src.{mod}").main()
        steps += [("9. Executive PowerPoint", lazy("build_pptx")), ("10. Executive summary PDF + findings", lazy("build_pdf")),
                  ("11. Methodology document", build_methodology.main), ("12. Executed notebooks", make_notebooks.main),
                  ("13. Web dashboard data", lazy("export_web_data")),
                  ("14. Power BI project", lazy("build_pbip")), ("15. Power BI report pages", lazy("build_pbip_report"))]
    t0 = time.time()
    for name, fn in steps:
        t = time.time()
        print(f"\n=== {name} ===", flush=True)
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fn()
        print(f"    done in {time.time() - t:.1f}s")
    print(f"\nPipeline complete in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
