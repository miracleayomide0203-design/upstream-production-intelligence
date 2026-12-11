# Methodology

_Independent portfolio project. All data is synthetic and generated programmatically (seed 42). Results do not represent any real company._

## 1. Synthetic data generation (`src/generate_data.py`)

| Component | Mechanism |
|---|---|
| Window | 2024-12-01 to 2026-11-30 (730 days, 24 months); seed 42; 17,520 daily well records |
| Masters | 4 fields, 6 assets, 24 wells (ESP, gas lift, rod pump, natural flow), 98 equipment items in 10 classes |
| Reservoir | Arps hyperbolic decline q(t) = qi / (1 + b·Di·t)^(1/b) with AR(1) noise; water cut rises toward a well ceiling; GOR drifts up |
| Failures | Daily Weibull hazard h(a) = (β/η)(a/η)^(β−1) on age since renewal; class-specific β, η; 10% bad actors with η/2 |
| Maintenance | PM at fixed intervals resets age by 60%; late-PM probability 12% (Y1) → 24% (Y2); overdue PM × 1.5 hazard for wear-out classes |
| Sensors | Daily vibration, temperature, pressure, load. A class-dependent share of failures (15–75%) shows drift 5–21 days before failure |
| Deferment | Lost oil = potential × impact × hours affected; overlapping events combine multiplicatively and are allocated pro rata |
| Unlogged | 1–8 h trips about every 18 days per well cut production but are not recorded (the source of the 'unexplained' gap) |
| Targets | Plan built at 1.02 × qi, 0.75 × true decline, 94% uptime, so it is optimistic in year 2 |
| Costs | Labour USD 95/h; parts lognormal by class; ESP workover rig USD 9k/day; logistics 4–9% |
| Defects | 17 defect types injected into the raw layer only (see `data/raw/_injected_defects.json`) |

Correlations are not hand-drawn. Relationships come from the mechanisms above. The generator's true parameters are saved to `models/ground_truth.json` and are used only by QA to test whether the methods recover them.

## 2. Cleaning and validation (`src/clean.py`, `sql/06_integrity_checks.sql`)

Checks: primary-key uniqueness, foreign keys across all 13 tables, mixed date formats, ID formatting, exact and key duplicates, unit consistency (MMscf→Mscf, °F→°C, water cut fraction→%), sign errors, robust outliers (> 6× the 9-day rolling median and > 3× the well median), sensor sentinels, start/end inversions, missing end times (back-filled from work orders), orphans (quarantined), study-window bounds, and production reconciliation (target vs actual vs logged loss per well-month). Every check is logged with the rows affected and the action taken (`outputs/tables/dq_log.csv`). Detection recall against the injected defects is reported in `outputs/data_quality_report.md`.

## 3. KPI definitions

| KPI | Formula | Business definition | Unit |
|---|---|---|---|
| Actual production | `SUM(oil_bbl)` | Allocated oil volume produced in the period. | bbl |
| Production target | `SUM(target_oil_bbl)` | Business-plan volume (BP2025 v1) for the period. | bbl |
| Production attainment | `actual / target x 100` | Share of the plan delivered. <100% = shortfall. | % |
| Gap to target | `target - actual` | Volume shortfall versus plan. | bbl |
| Production loss (deferment) | `SUM(lost_oil_bbl)` | Logged volume not produced because of a recorded event. | bbl |
| Technical potential | `actual + logged losses` | Volume the wells would have produced with no logged events. | bbl |
| Production efficiency | `actual / (actual + logged losses) x 100` | Share of technical potential converted into production. | % |
| Unexplained gap | `(target - actual) - logged losses` | Shortfall not accounted for by any loss record (unlogged trips, plan optimism, allocation error). | bbl |
| Unplanned downtime | `SUM(duration_hrs) WHERE downtime_type = 'Unplanned'` | Equipment hours lost to failures. | h |
| Equipment availability | `(period_hours - downtime_hours) / period_hours x 100` | Share of calendar time equipment was able to run (planned + unplanned downtime excluded). | % |
| MTBF | `operating_hours / n_failures` | Mean operating time between failures (higher is better). | h / days |
| MTTR | `SUM(repair_hours) / n_failures` | Mean time to restore after a failure (lower is better). | h |
| Failure frequency | `n_failures / equipment_years` | Failures per equipment-year (annualised failure rate). | 1/yr |
| Repeat-failure rate | `failures within N days of previous failure on same equipment / all failures` | Share of failures that recur quickly (signals poor repair quality / root cause not removed). N = 90 days. | % |
| Maintenance cost per boe | `SUM(amount_usd) / SUM(boe)` | Maintenance spend per barrel of oil equivalent (gas at 6 Mscf/boe). | USD/boe |
| Well productivity | `SUM(oil_bbl) / SUM(hours_on/24)` | Average oil rate while on stream. | bopd |
| Water cut | `water / (oil + water) x 100` | Water share of produced liquid. | % |
| Maintenance backlog | `COUNT(WO) created <= t AND (finish > t OR finish IS NULL)` | Open work orders at time t (count and labour-hours). | WOs / h |
| Backlog (crew-weeks) | `backlog_labour_hours / weekly_crew_capacity_hours` | Weeks of work queued for the available crews. | weeks |
| PM compliance | `PM completed within 7 days of due / PM due x 100` | Share of preventive maintenance done on time. | % |

Implementation: `src/kpis.py` (unit-tested in `tests/test_kpis.py`). Downtime is clipped to the analysis period. Availability uses calendar time minus planned and unplanned downtime. MTBF uses operating hours divided by failures. A repeat failure starts within 90 days of the previous repair on the same unit.

## 4. Diagnostics

**Gap bridge.** target − actual = (target − well-test potential) + Σ logged loss by category + (well-test potential − actual − logged loss). Well-test potential is each well's test oil rate, linearly interpolated daily. The first term isolates plan optimism or reservoir variance. The last term isolates unlogged loss and allocation error.

**Reliability.** Kaplan-Meier with Greenwood intervals runs on renewal intervals (repair end → next failure start; the last interval is right-censored at study end). A censored Weibull MLE (Nelder-Mead on log-parameters) uses 300-sample bootstrap 90% intervals. A class is fitted only with ≥ 8 observed failures. β > 1 with the interval above 1 indicates wear-out. Year-on-year failure frequency is tested with an exact conditional binomial test of the Poisson rate ratio.

**Overdue PM association.** This compares failures per equipment-day while a PM is > 7 days overdue with all other days (rate ratio 1.64, 95% CI 0.90–2.77, p = 0.07). It is observational, confounded by age, and not significant at 95%.

**Root-cause regression.** The well-month panel (n = 576) uses response = shortfall % vs target and standardised OLS coefficients with 95% cluster-bootstrap intervals (500 resamples, clusters = wells), plus drop-column R² importance. R² = 0.75. Predictors are operational exposures (failure hours, interventions, export restriction and weather hours, planned maintenance, water cut, sand, lift type, time trend). **This shows association, not causation.** The positive time-trend coefficient is consistent with the plan-decline finding.

## 5. Predictive maintenance (`src/predictive_maintenance.py`)

- **Target:** unplanned failure starting in (t, t + 14] days, per equipment-day. Days already in failure are excluded.
- **Features (≤ t only):** 7-day means; ratios to a 90-day baseline lagged 14 days; 14-day slopes and 7-day max ratios for vibration, temperature, pressure and load; runtime; days since failure; failures in the last 180 days; days since PM; PM-overdue flag; age; equipment class.
- **Splits:** train ['2024-12-01', '2026-02-28'], validation ['2026-03-15', '2026-05-17'] (threshold selection), test ['2026-06-01', '2026-11-16']. There is a 14-day embargo between sets, and the final model is refit on train + validation. The test set has 16,412 rows with a base rate of 5.3%.
- **Baselines:** (A) a sensor alarm rule (7-day vibration ≥ 115% or temperature ≥ 105% of baseline); (B) logistic regression on reliability history only. **Model:** HistGradientBoosting with class weighting.

| Model | Precision | Recall | F1 | ROC-AUC | PR-AUC | Failures warned |
|---|---:|---:|---:|---:|---:|---:|
| Baseline A: sensor alarm rule | 0.47 | 0.23 | 0.31 | 0.68 | 0.24 | 41/71 |
| Baseline B: history-only logistic | 0.10 | 0.04 | 0.06 | 0.64 | 0.08 | 4/71 |
| Gradient boosting (sensors + history) | 0.62 | 0.31 | 0.41 | 0.68 | 0.38 | 41/71 |

PR-AUC is the primary metric because positives are rare. ROC-AUC is similar across models. The model's gain is in precision and ranking (PR-AUC, decile lift), not in the number of distinct failures warned. That number is capped because about half of the simulated failures have no sensor precursor.

## 6. Forecasting (`src/forecasting.py`)

Decline × uptime: an exponential decline is fitted to the rolling-7-day 85th percentile of the trailing 120 days, then multiplied by the median ratio of actual to fitted potential over the trailing 90 days. The baselines are last value and the 7-day mean. A rolling-origin backtest uses 27 weekly origins (May–Nov 2026) with a 28-day horizon. MAPE is reported only when no actual is below 10% of the median, so it is not shown for Dunmore, which has zero-production days.

| Series | Model | MAE | RMSE | MAPE | MAE skill vs 7-day naive |
|---|---|---:|---:|---:|---:|
| Company | Decline x uptime | 1,409 | 1,948 | 6.9% | +9.3% |
| Company | Naive (7-day mean) | 1,554 | 2,104 | 7.5% | +0.0% |
| Company | Naive (last value) | 1,708 | 2,295 | 8.2% | -9.9% |
| F01 | Decline x uptime | 914 | 1,315 | 15.3% | +17.8% |
| F01 | Naive (7-day mean) | 1,112 | 1,540 | 17.3% | +0.0% |
| F01 | Naive (last value) | 1,114 | 1,579 | 17.5% | -0.2% |
| F02 | Decline x uptime | 747 | 1,266 | 14.5% | +14.0% |
| F02 | Naive (7-day mean) | 868 | 1,315 | 15.2% | +0.0% |
| F02 | Naive (last value) | 1,027 | 1,510 | 17.6% | -18.3% |
| F03 | Decline x uptime | 288 | 483 | 6.9% | +1.6% |
| F03 | Naive (7-day mean) | 293 | 468 | 6.9% | +0.0% |
| F03 | Naive (last value) | 361 | 551 | 8.2% | -23.2% |
| F04 | Decline x uptime | 260 | 502 | n/a | +20.9% |
| F04 | Naive (7-day mean) | 329 | 593 | n/a | +0.0% |
| F04 | Naive (last value) | 332 | 635 | n/a | -0.9% |

The P10–P90 band is the empirical 10th/90th percentile of actual ÷ forecast by horizon in the backtest (smoothed).

## 7. Scenarios

Recovered oil = trailing-12-month logged loss in a category × reduction (5/10/15/20%). Recovered bopd = bbl / 365. Attainment uplift = recovered ÷ trailing-12-month target. Illustrative value = recovered bbl × USD 65/bbl. The model is linear with no category interactions. It excludes the cost of achieving the reduction, opex, royalty, tax and working interest. It is not a savings estimate.

## 8. Correlation vs causation

Every relationship in this project is estimated from observational, simulated data. Regression coefficients, rate ratios and feature importances describe association and predictive value only. Causal claims would need interventions, for example a controlled PM-compliance pilot, or a causal design.

## 9. Limitations

- Synthetic data: the findings reflect the generator's mechanisms. The value of the project is the method, which transfers to real data.
- The PdM performance depends on the simulated sensor-drift assumption and must be re-validated on real condition-monitoring data.
- Weibull fits on renewal intervals ignore partial age resets from PM. Small classes are not fitted.
- Allocation is assumed correct apart from injected defects and ±1.2% noise. There is no separate meter-to-allocation reconciliation because no fiscal meter table is simulated.
