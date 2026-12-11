# Executive findings register

_Independent portfolio project. All data is synthetic and generated programmatically (seed 42). Results do not represent any real company._

## Five major operational findings

1. Attainment fell from 94.7% (Y1) to 89.3% (Y2); average oil rate fell from 28,418 to 23,152 bopd.  
   _Source: outputs/metrics.json → production_
2. In Y2 the business plan exceeded well-test potential by 249k bbl (25% of the Y2 gap); in Y1 potential beat plan by 247k bbl.  
   _Source: outputs/tables/gap_decomposition_monthly.csv_
3. 15% of the 24-month gap (246k bbl) is not explained by any loss record.  
   _Source: outputs/tables/gap_decomposition_waterfall.csv_
4. Non-equipment events (export restrictions, interventions, weather) account for 48% of logged loss; unplanned equipment failure 27%.  
   _Source: outputs/tables/loss_by_category.csv_
5. Water cut rose from 44% to 55%; failure frequency did not rise significantly (Y2/Y1 rate ratio 1.06, 95% CI 0.81–1.39).  
   _Source: outputs/metrics.json → production, reliability.failure_trend_

## Five production-loss contributors

1. Third-Party Export Restriction: 335k bbl (24.9% of logged loss)  
   _Source: outputs/tables/loss_pareto_by_driver.csv_
2. Well / Reservoir Intervention: 236k bbl (17.6% of logged loss)  
   _Source: outputs/tables/loss_pareto_by_driver.csv_
3. ESP failure: 130k bbl (9.6% of logged loss)  
   _Source: outputs/tables/loss_pareto_by_driver.csv_
4. Planned turnaround: 116k bbl (8.6% of logged loss)  
   _Source: outputs/tables/loss_pareto_by_driver.csv_
5. Gas Compressor failure: 102k bbl (7.6% of logged loss)  
   _Source: outputs/tables/loss_pareto_by_driver.csv_

## Three asset reliability concerns

1. Gas compressors: 41 failures, MTBF 104 days, 46% repeat within 90 days (Weibull β > 1: wear-out).  
   _Source: outputs/tables/reliability_by_class.csv; weibull_by_class.csv_
2. ESPs: MTTR 153 h (rig-dependent); ESP loss up 39% in Y2; 40% of maintenance spend.  
   _Source: reliability_by_class.csv; loss_yoy_by_driver.csv; metrics.json_
3. 7 bad-actor units (7% of fleet) caused 12% of failures; worst: Aurora-08-RPU (7 failures).  
   _Source: outputs/tables/bad_actor_equipment.csv_

## Three maintenance improvement opportunities

1. PM compliance fell from 85% to 74%; backlog grew from 17 to 79 WOs (21 crew-weeks; 45 older than 30 days).  
   _Source: outputs/metrics.json → pm, maintenance; backlog_weekly.csv_
2. 76% of spend is corrective and only 8% preventive; wear-out classes where time-based PM is justified: Crude Export Pump, ESP, Gas Compressor, Water Injection Pump.  
   _Source: outputs/metrics.json → maintenance; weibull_by_class.csv_
3. A 14-day risk model ranks inspections: alerts 62% precise (rule 47%), PR-AUC 0.38 vs 0.24; top decile 3.9× base failure rate.  
   _Source: outputs/pdm_metrics.json; pdm_decile_lift.csv_

## Three management recommendations

### 1. Re-base the plan and close the loss-accounting gap

- **Problem:** Targets are not credible in Y2 and part of the shortfall is invisible.
- **Evidence:** Y2 plan exceeded well-test potential by 249k bbl; 15% of the gap has no loss record.
- **Action:** Re-forecast targets from well-test decline; capture all trips automatically from SCADA; reconcile monthly.
- **Impact:** More credible targets and a measurable loss base; unlogged share driven below 5% of the gap.
- **Kpi:** Unexplained-gap share; plan vs test-potential variance.
- **Limits:** Well-test rates carry ±4% noise in this simulation; SCADA auto-capture is assumed feasible.

### 2. Targeted reliability programme for gas compressors, ESPs and bad actors

- **Problem:** Frequent compressor repeats and long ESP outages drive equipment-related loss.
- **Evidence:** Compressor MTBF 104 d, 46% repeat; ESP MTTR 153 h; 7 bad actors = 12% of failures.
- **Action:** Formal RCA on repeat failures; ESP spares and rig call-off contract; fix-or-replace review of bad actors.
- **Impact:** A 20% reduction in equipment-failure loss ≈ 100 bopd (linear scenario).
- **Kpi:** Compressor MTBF; ESP MTTR; repeat-failure rate.
- **Limits:** Scenario is linear and excludes programme cost; reliability parameters come from simulated data.

### 3. Restore maintenance discipline with risk-based scheduling

- **Problem:** Maintenance is mostly reactive; PM slips and backlog is growing.
- **Evidence:** PM compliance 85% → 74%; backlog 17 → 79 WOs; 76% corrective spend.
- **Action:** Protect PM on wear-out classes; use the risk register to rank weekly inspections; clear WOs older than 30 days.
- **Impact:** Fewer failures on wear-out equipment and earlier intervention on degrading units.
- **Kpi:** PM compliance; backlog crew-weeks; corrective cost share.
- **Limits:** Overdue-PM vs failure association is positive but not significant (RR 1.64, p = 0.07); model event recall equals a simple rule (41/71).

## Quantified scenario outcomes (trailing 12 months)

| Scenario | −5% | −10% | −15% | −20% |
|---|---:|---:|---:|---:|
| ESP failures | 10 bopd | 21 bopd | 31 bopd | 41 bopd |
| Gas compressor failures | 6 bopd | 12 bopd | 18 bopd | 25 bopd |
| All unplanned equipment failures | 25 bopd | 50 bopd | 75 bopd | 100 bopd |
| Third-party export restrictions | 21 bopd | 43 bopd | 64 bopd | 85 bopd |
| Planned maintenance deferment | 27 bopd | 54 bopd | 80 bopd | 107 bopd |
| Well / reservoir interventions | 14 bopd | 29 bopd | 43 bopd | 58 bopd |

Illustrative value uses a flat USD 65/bbl: value = recovered bbl × price. No opex, royalty, tax, working interest or cost of achieving the reduction is included.