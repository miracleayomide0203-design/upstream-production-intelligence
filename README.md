# Upstream Production & Asset Reliability Intelligence Platform

**Author: Olumuyiwa Ayomide Olorunfemi**

End-to-end analytics project for a simulated upstream oil & gas operator, built with **SQL, Python and Power BI**.

**[▶ Open the live interactive dashboard](https://miracleayomide0203-design.github.io/upstream-production-intelligence/)** · [Power BI project](powerbi/) · [Executive deck](presentation/) · [Executive summary (PDF)](executive_summary.pdf) · [Methodology](methodology.md)

![Executive overview](assets/screenshots/overview.png)

| | |
|---|---|
| ![Loss intelligence](assets/screenshots/losses.png) | ![Asset reliability](assets/screenshots/reliability.png) |
| ![Predictive maintenance](assets/screenshots/pdm.png) | ![Scenario modelling](assets/screenshots/scenario.png) |

### Tools used
| Tool | Where it is used |
|---|---|
| **SQL** (SQLite) | `sql/`: attainment, loss Pareto with window functions, reliability, cost, backlog (recursive CTE), integrity checks |
| **Python** | `src/`: data generation, cleaning and validation, KPIs, survival analysis, gradient-boosting failure model, forecasting, 40 automated tests |
| **Power BI** | `powerbi/`: star-schema semantic model, 30 DAX measures, 8-page report (open `UpstreamIQ.pbip` or `UpstreamIQ.pbix`) |
| **Web dashboard** | `docs/index.html`: interactive 8-page dashboard published with GitHub Pages |
| **Streamlit / Plotly** | `dashboard/`: local analytical app |

> **Disclosure:** all data is synthetic, generated with a fixed seed (42). The company, fields and equipment are fictional, and results are not actual company results.

## The business problem

A simulated operator (4 fields · 6 facilities · 24 wells · 98 equipment items · 24 months) faces production below target, unexplained losses, repeat equipment failures, rising maintenance cost and weak visibility into root causes. This project builds the full analytics chain to diagnose those problems and recommend actions: data engineering → cleaning and SQL → KPIs → diagnostics → machine learning → dashboard → executive deck.

## Headline results (from `outputs/metrics.json`)

| Question | Answer |
|---|---|
| Are we hitting the plan? | **92.2%** attainment over 24 months. It fell from **94.7%** in year 1 to **89.3%** in year 2. |
| How big is the gap? | **1.59M bbl** below plan. Logged losses explain **85%**. The other **15%** has no loss record. |
| Where does the oil go? | Export restrictions **25%** of logged loss, well interventions **18%**, ESP failures **10%**, turnaround **9%**, gas-compressor failures **8%**. |
| Is the plan itself realistic? | In year 2 the plan exceeded well-test potential by **249k bbl**, about 25% of the year-2 gap. |
| Which equipment is the problem? | Gas compressors: MTBF **104 days**, **46%** repeat failures. ESPs: MTTR **153 h**. **7** bad actors cause **12%** of failures. |
| Is maintenance under control? | PM compliance fell from **85% to 74%**. Backlog grew from **17 to 79** WOs. **76%** of spend is corrective. |
| Can we predict failures (14 days)? | PR-AUC **0.38**, against 0.24 for a sensor rule and 0.08 for a history-only model (base rate 5.3%). Alerts are **62%** precise. The top risk decile has **3.9×** the base failure rate. |
| Can we forecast production (28 days)? | Decline × uptime model: company MAPE **6.9%**, with **9%** lower MAE than a naive baseline over a 27-origin backtest. |
| What is the prize? | A 20% cut in the four main downtime categories recovers about **350 bopd** (+1.4 attainment points). |

## Repository structure

```
project_01/
├── data/
│   ├── raw/                 13 raw CSVs with injected, documented defects (+ _injected_defects.json)
│   └── processed/           cleaned CSVs, quarantine files, upstream.db (SQLite)
├── notebooks/               3 executed notebooks (DQ & EDA · loss & reliability · models)
├── src/
│   ├── config.py            paths, seed, palette, assumptions
│   ├── generate_data.py     reproducible synthetic data generator
│   ├── clean.py             validation, cleaning, reconciliation, DQ report
│   ├── sql_analysis.py      runs /sql against SQLite, cross-checks with pandas
│   ├── kpis.py              KPI library with formulas (unit-tested)
│   ├── analytics.py         loss diagnosis, gap bridge, reliability, KM/Weibull, RCA, scenarios
│   ├── predictive_maintenance.py   14-day failure-risk model + baselines
│   ├── forecasting.py       28-day forecast + rolling-origin backtest
│   ├── charts.py            static charts for PDF / notebooks
│   ├── build_pptx.py        executive deck (python-pptx, native charts)
│   ├── build_pdf.py         executive summary PDF + findings register
│   ├── build_data_dictionary.py
│   ├── make_notebooks.py    builds executed notebooks
│   └── qa.py                final QA → quality_assurance_report.md
├── sql/                     6 SQL files (attainment, Pareto, reliability, cost, backlog, integrity)
├── dashboard/               Streamlit app (8 pages) + testable data layer
├── web/index.html           self-contained interactive web dashboard (open in any browser, or host on GitHub Pages)
├── powerbi/                 Power BI build kit: theme JSON, DAX measures, page-by-page build guide
├── models/                  trained models (joblib) + generator ground truth (QA only)
├── outputs/                 metrics JSON, 50+ analytical tables, charts, DQ report, findings
├── presentation/            Upstream_Production_Asset_Reliability_Intelligence.pptx (22 slides)
├── tests/                   40 automated tests
├── run_pipeline.py          one command, end to end
├── data_dictionary.xlsx     tables, columns, keys, KPI definitions, assumptions
├── methodology.md           methods, formulas, validation design, limitations
├── executive_summary.pdf    4-page executive summary
└── quality_assurance_report.md
```

## How to run

```bash
# 1. environment (Python 3.10+)
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. full pipeline: data -> cleaning -> SQL -> analytics -> models -> charts -> deck -> PDF (~1 min)
python run_pipeline.py
python -m src.make_notebooks         # optional: rebuild executed notebooks

# 3. tests and QA
python -m pytest -q
python -m src.qa                     # writes quality_assurance_report.md

# 4. dashboard
streamlit run dashboard/app.py       # opens http://localhost:8501
```

Run every command from the `project_01/` folder. The processed data and outputs are already included, so the dashboard runs without re-running the pipeline.

## Dashboard (Streamlit + Plotly)

| Page | Business question |
|---|---|
| Executive Overview | Are we delivering the plan, and what is holding production back? |
| Production Performance | Which fields and wells deliver, and how is the reservoir behaving? (trend, well scorecard, attainment heatmap, well drill-down, water cut) |
| Production Loss Intelligence | Which fields, wells, equipment and events cost the most oil? (Pareto, treemap drill-down, target→actual bridge, year-on-year change) |
| Asset Reliability | Which equipment fails most, takes longest to fix and keeps coming back? (MTBF/MTTR map, KM survival, Weibull, bad actors) |
| Predictive Maintenance | Which equipment is most likely to fail in the next 14 days? (risk register, PR curve, lift, drivers) |
| Maintenance Cost Analysis | Where does maintenance money go, and is the backlog under control? |
| Production Forecasting | What should we expect over the next 28 days, and how far can we trust it? |
| Scenario Modelling | How much oil could we recover by reducing selected downtime? (interactive sliders and price input) |

The sidebar holds global **date, field, asset and well** filters (cascading). Every KPI card shows its change against the equal-length prior period. Every key table has a **CSV download** button. The design takes cues from modern analytics UI: navy sidebar, white cards, one dark hero KPI and restrained colour.

### Recreating in Power BI

The model is already a star schema. Dimensions are `fields`, `assets`, `wells`, `equipment` and a date table. Facts are `daily_production`, `production_targets`, `production_losses`, `downtime_events`, `work_orders`, `maintenance_costs` and `equipment_parameters`. Example measures:

```DAX
Oil Actual      = SUM(daily_production[oil_bbl])
Oil Target      = SUM(production_targets[target_oil_bbl])
Attainment %    = DIVIDE([Oil Actual], [Oil Target])
Logged Loss     = SUM(production_losses[lost_oil_bbl])
Efficiency %    = DIVIDE([Oil Actual], [Oil Actual] + [Logged Loss])
Failures        = CALCULATE(COUNTROWS(downtime_events), downtime_events[downtime_type] = "Unplanned")
MTTR h          = DIVIDE(CALCULATE(SUM(downtime_events[duration_hrs]), downtime_events[downtime_type] = "Unplanned"), [Failures])
Cost per boe    = DIVIDE(SUM(maintenance_costs[amount_usd]), SUM(daily_production[boe]))
```

`dashboard/data_layer.py` documents the filter and KPI logic that each visual relies on.

## Methods at a glance

- **Data engineering:** a seeded generator with physical mechanisms (Arps decline, rising water cut, Weibull hazard, imperfect PM, sensor drift before failure, unlogged trips, an optimistic plan). The raw layer has 17 injected defect types. Cleaning detects 100% of them.
- **Analysis:** deferment accounting; a target→actual bridge that uses well tests to separate plan variance from unlogged loss; MTBF, MTTR, availability and repeat failures; Kaplan-Meier and censored Weibull fits; a Poisson rate-ratio test; and a well-month regression with cluster-bootstrap intervals.
- **Machine learning:** gradient boosting for 14-day failure risk on a time-based split with an embargo, compared with two baselines. A decline × uptime forecast is backtested against naive models.
- **Scenarios:** 5, 10, 15 and 20% downtime reductions by category, with any financial value shown by formula.

See [`methodology.md`](methodology.md) for formulas, validation design and limitations.

## Skills demonstrated

Python (pandas, NumPy, SciPy, scikit-learn) · SQL (CTEs, window functions, recursive CTE) · data modelling · data-quality engineering · reliability engineering (MTBF, MTTR, survival analysis) · time-series forecasting and backtesting · ML validation without leakage · BI dashboard design (Streamlit/Plotly, Power BI-ready) · executive storytelling (python-pptx) · automated testing (pytest).
