# Quality Assurance Report

_Generated 2026-12-11 15:34 by `python -m src.qa`. Independent portfolio project. All data is synthetic and generated programmatically (seed 42). Results do not represent any real company._

**Result: 64 checks passed, 0 failed.**

## Checks

| Area | Check | Result | Detail |
|---|---|---|---|
| Deliverables | exists: data/raw | PASS |  |
| Deliverables | exists: data/processed | PASS |  |
| Deliverables | exists: notebooks | PASS |  |
| Deliverables | exists: src | PASS |  |
| Deliverables | exists: sql | PASS |  |
| Deliverables | exists: dashboard | PASS |  |
| Deliverables | exists: models | PASS |  |
| Deliverables | exists: outputs | PASS |  |
| Deliverables | exists: presentation | PASS |  |
| Deliverables | exists: README.md | PASS |  |
| Deliverables | exists: requirements.txt | PASS |  |
| Deliverables | exists: data_dictionary.xlsx | PASS |  |
| Deliverables | exists: methodology.md | PASS |  |
| Deliverables | exists: executive_summary.pdf | PASS |  |
| Deliverables | exists: presentation/Upstream_Production_Asset_Reliability_Intelligence.pptx | PASS |  |
| Deliverables | exists: dashboard/app.py | PASS |  |
| Deliverables | exists: dashboard/data_layer.py | PASS |  |
| Deliverables | exists: models/pdm_gbm.joblib | PASS |  |
| Deliverables | exists: models/pdm_baseline_logistic.joblib | PASS |  |
| Deliverables | exists: outputs/data_quality_report.md | PASS |  |
| Deliverables | exists: outputs/metrics.json | PASS |  |
| Deliverables | exists: outputs/executive_findings.md | PASS |  |
| Deliverables | exists: notebooks/01_data_quality_and_eda.ipynb | PASS |  |
| Deliverables | exists: notebooks/02_production_loss_and_reliability.ipynb | PASS |  |
| Deliverables | exists: notebooks/03_predictive_maintenance_and_forecasting.ipynb | PASS |  |
| Deliverables | exists: src/generate_data.py | PASS |  |
| Deliverables | exists: run_pipeline.py | PASS |  |
| Deliverables | raw + processed CSV: fields | PASS |  |
| Deliverables | raw + processed CSV: assets | PASS |  |
| Deliverables | raw + processed CSV: wells | PASS |  |
| Deliverables | raw + processed CSV: equipment | PASS |  |
| Deliverables | raw + processed CSV: downtime_events | PASS |  |
| Deliverables | raw + processed CSV: operational_events | PASS |  |
| Deliverables | raw + processed CSV: daily_production | PASS |  |
| Deliverables | raw + processed CSV: production_targets | PASS |  |
| Deliverables | raw + processed CSV: production_losses | PASS |  |
| Deliverables | raw + processed CSV: fluid_measurements | PASS |  |
| Deliverables | raw + processed CSV: equipment_parameters | PASS |  |
| Deliverables | raw + processed CSV: work_orders | PASS |  |
| Deliverables | raw + processed CSV: maintenance_costs | PASS |  |
| Tests | pytest suite | PASS | 40 passed in 10.61s |
| Calculations | attainment recomputed from CSV | PASS | 92.1944% |
| Calculations | logged loss recomputed | PASS | 1,345,741.5 bbl |
| Calculations | failure count recomputed | PASS | 233 |
| Calculations | ESP MTTR recomputed (in-window events) | PASS | 153.3 h vs 153.3 h (table clips events at window edge) |
| Calculations | waterfall closes (target - deltas = actual) | PASS | residual 0.000 bbl |
| Calculations | SQL vs pandas cross-check | PASS | 4 comparisons |
| Calculations | maintenance cost total | PASS | $12,891,821 |
| PowerPoint | slide count 18-22 | PASS | 22 slides |
| PowerPoint | speaker notes on every slide | PASS | 22/22 |
| PowerPoint | no shape outside slide bounds | PASS |  |
| PowerPoint | native (editable) charts present | PASS | 9 native charts |
| Chart data | slide 8 actual bopd = monthly_company_performance | PASS |  |
| Chart data | slide 12 failures = reliability_by_class | PASS |  |
| Chart data | slide 14 GBM metrics = pdm_metrics.json | PASS |  |
| Chart data | slide 17 -20% series = scenario table | PASS |  |
| Chart data | slide 10 waterfall deltas = gap_decomposition_waterfall | PASS |  |
| PowerPoint | no placeholder / NaN text | PASS |  |
| PowerPoint | disclosure present | PASS |  |
| Models | PdM time-ordered splits with >= horizon embargo | PASS |  |
| Models | PdM beats random ranking (PR-AUC > base rate) | PASS | 0.382 vs 0.053 |
| Models | PdM compared to two baselines | PASS |  |
| Models | forecast beats naive baselines (company MAE) | PASS |  |
| Models | ground-truth parameters inside estimated intervals | PASS | 7/8 covered (informational) |

## Ground-truth recovery (simulation only)

Because the data is simulated, estimates can be compared with the generator's true parameters. Mismatches are expected where the estimator's assumptions differ from the generator (e.g. PM partially resets equipment age, so renewal-interval Weibull fits are not pure lifetime estimates).

| Item | True | Estimated | Interval | Note |
|---|---:|---:|---|---|
| Weibull beta - Crude Export Pump | 1.5 | 1.46 | [1.06, 2.05] | Renewal fit; PM age resets mean estimate is not a pure lifetime beta |
| Weibull beta - ESP | 1.6 | 2.23 | [1.50, 4.33] | Renewal fit; PM age resets mean estimate is not a pure lifetime beta |
| Weibull beta - Gas Compressor | 1.3 | 1.22 | [1.01, 1.51] | Renewal fit; PM age resets mean estimate is not a pure lifetime beta |
| Weibull beta - Power Generator | 1.2 | 1.08 | [0.91, 1.37] | Renewal fit; PM age resets mean estimate is not a pure lifetime beta |
| Weibull beta - Rod Pump Unit | 1.4 | 0.69 | [0.50, 1.22] | Renewal fit; PM age resets mean estimate is not a pure lifetime beta |
| Weibull beta - Water Injection Pump | 1.4 | 1.4 | [1.02, 2.39] | Renewal fit; PM age resets mean estimate is not a pure lifetime beta |
| Weibull beta - Wellhead & Choke | 1.0 | 0.89 | [0.61, 1.53] | Renewal fit; PM age resets mean estimate is not a pure lifetime beta |
| Overdue-PM hazard multiplier (wear-out classes) | 1.5 | 1.64 | [0.90, 2.77] | Pooled across all PM classes incl. random-failure classes (dilutes effect) |

## Visual QA performed

- PowerPoint converted to PDF with LibreOffice and every slide rendered to an image and inspected for overflow, clipping, overlap and consistency; issues found in the first render (table overflow on slide 7, overlapping timeline on slide 15, waterfall label legibility, roadmap footer collision, Weibull/bad-actor table overlap) were fixed and re-checked.
- Static charts inspected as a contact sheet; KM label collisions, scenario legend overlap and a noisy forecast band were fixed.
- Executive summary PDF rendered and inspected (4 pages; images inserted at native aspect ratio).
- `validate.py` structural check of the .pptx passed.

## Unresolved limitations

1. **Dashboard not rendered in a browser during QA.** Streamlit and Plotly could not be installed in the build environment (no network). All eight pages were executed end-to-end by `tests/test_dashboard_smoke.py` with stand-in modules (default and narrowed filters), and all data/KPI logic is unit-tested, but visual layout must be checked by running `streamlit run dashboard/app.py` locally.
2. **Synthetic data.** Every finding reflects mechanisms built into the generator. Model performance (especially PdM) depends on the simulated sensor-drift assumption and will differ on real data.
3. **Associations, not causation.** The root-cause regression and the overdue-PM comparison are observational; the overdue-PM rate ratio is not significant at 95% (p ≈ 0.07).
4. **Scenarios are linear** and exclude the cost of achieving reductions; financial values are illustrative at a flat USD 65/bbl.
5. **Weibull fits** use renewal intervals (repair → next failure); classes with < 8 observed failures are not fitted.
6. **Fonts.** The deck uses Calibri; the dashboard loads Inter from Google Fonts (falls back to system sans-serif offline).
