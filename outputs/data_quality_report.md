# Data Quality Report

_Independent portfolio project. All data is synthetic and generated programmatically (seed 42). Results do not represent any real company._

## 1. Scope

13 raw tables were profiled, validated and cleaned. Row counts before and after cleaning:

| Table | Raw rows | Processed rows |
|---|---:|---:|
| fields | 4 | 4 |
| assets | 6 | 6 |
| wells | 24 | 24 |
| equipment | 98 | 98 |
| downtime_events | 684 | 675 |
| operational_events | 190 | 190 |
| daily_production | 17,560 | 17,520 |
| production_targets | 576 | 576 |
| production_losses | 3,784 | 3,784 |
| fluid_measurements | 806 | 806 |
| equipment_parameters | 71,540 | 71,540 |
| work_orders | 1,742 | 1,738 |
| maintenance_costs | 3,540 | 3,528 |

## 2. Checks performed and actions

| Table | Check | Rows affected | Action | Severity |
|---|---|---:|---|---|
| fields | Primary key uniqueness (field_id) | 0 | Unique | High |
| assets | Primary key uniqueness (asset_id) | 0 | Unique | High |
| wells | Primary key uniqueness (well_id) | 0 | Unique | High |
| equipment | Primary key uniqueness (equipment_id) | 0 | Unique | High |
| assets | FK field_id -> fields | 0 | Valid | High |
| wells | FK asset_id -> assets | 0 | Valid | High |
| equipment | FK asset_id -> assets | 0 | Valid | High |
| equipment | FK well_id -> wells (where populated) | 0 | Valid | High |
| daily_production | Well ID formatting (whitespace / case) | 60 | Trimmed and upper-cased | Low |
| daily_production | Non-ISO date format (dd/mm/yyyy) | 175 | Parsed explicitly and converted to ISO | Medium |
| daily_production | Unparseable dates | 0 | None found | High |
| daily_production | Exact duplicate rows | 40 | Removed | High |
| daily_production | Duplicate primary key (date, well_id) after de-dup | 0 | None remaining | High |
| daily_production | Gas reported in MMscf instead of Mscf | 719 | Converted x1000 to Mscf | High |
| daily_production | Negative water volumes | 15 | Sign corrected (magnitude consistent with neighbours) | Medium |
| daily_production | Oil outliers (>6x 9-day rolling median and >3x well median) | 12 | 11 identified as 10x keying errors and divided by 10; rest set missing | High |
| daily_production | Negative oil_bbl after fixes | 0 | None remaining | High |
| daily_production | Negative gas_mscf after fixes | 0 | None remaining | High |
| daily_production | Negative water_bbl after fixes | 0 | None remaining | High |
| daily_production | hours_on outside 0-24 | 0 | None found | Medium |
| daily_production | Missing oil volumes | 106 | Imputed: 0 if fully shut in, else linear interpolation within well (flagged) | Medium |
| daily_production | Orphan well_id (not in well master) | 0 | None found | High |
| downtime_events | Exact duplicate events | 6 | Removed | High |
| downtime_events | End timestamp before start | 8 | Start/end swapped (verified against work-order finish) | High |
| downtime_events | Missing end timestamp | 5 | Back-filled from linked work-order actual finish | High |
| downtime_events | Orphan equipment_id | 3 | Quarantined (excluded from analysis) | High |
| downtime_events | Event start outside study window | 0 | None found | Medium |
| downtime_events | Non-positive duration after fixes | 0 | None remaining | High |
| work_orders | Orphan equipment_id | 4 | Quarantined | High |
| work_orders | Finish before creation | 0 | None found | Medium |
| work_orders | Completed WO without finish date | 0 | None found | Medium |
| work_orders | FK event_id -> downtime_events | 0 | None found | Medium |
| maintenance_costs | Exact duplicate cost lines | 12 | Removed (would double-count spend) | High |
| maintenance_costs | FK wo_id -> work_orders | 0 | Valid | High |
| maintenance_costs | Non-USD currency | 0 | All USD | Low |
| maintenance_costs | Negative amounts | 0 | None found | Medium |
| production_losses | FK event_id -> downtime/operational events | 0 | Valid | High |
| production_losses | Negative lost volumes | 0 | None found | High |
| operational_events | End before start | 0 | None found | High |
| fluid_measurements | Water cut recorded as fraction instead of % | 18 | Multiplied by 100 | Medium |
| fluid_measurements | Water cut inconsistent with test rates (>5 pts) | 0 | None after fix | Medium |
| equipment_parameters | Sensor fault sentinel values (9999) | 40 | Set to missing | Medium |
| equipment_parameters | Temperature reported in Fahrenheit | 1,037 | Converted to Celsius | High |
| equipment_parameters | Missing sensor readings (temperature / vibration) | 1,430 | Left missing; models use rolling statistics with min_periods | Low |
| equipment_parameters | Duplicate (equipment_id, date) | 0 | None found | Medium |
| equipment_parameters | Orphan equipment_id | 0 | None found | High |
| production_targets | Duplicate (well_id, month) | 0 | Unique | High |
| reconciliation | Well-months reconciled (target vs actual vs logged loss) | 576 | Logged losses explain 84.4% of the gap to target | Info |

## 3. Missing values in the raw layer

| Table | Column | Missing | % |
|---|---|---:|---:|
| equipment | well_id | 54 | 55.102 |
| equipment | pm_interval_days | 7 | 7.143 |
| downtime_events | well_id | 459 | 67.105 |
| downtime_events | end_ts | 5 | 0.731 |
| downtime_events | failure_mode | 449 | 65.643 |
| operational_events | well_id | 101 | 53.158 |
| daily_production | oil_bbl | 105 | 0.598 |
| equipment_parameters | vibration_mm_s | 5,726 | 8.004 |
| equipment_parameters | temperature_c | 1,430 | 1.999 |
| equipment_parameters | pressure_bar | 13,140 | 18.367 |
| equipment_parameters | load_pct | 37,230 | 52.041 |
| work_orders | event_id | 1,066 | 61.194 |
| work_orders | actual_start_ts | 100 | 5.741 |
| work_orders | actual_finish_ts | 100 | 5.741 |
| work_orders | failure_mode | 471 | 27.038 |
| work_orders | cancelled_ts | 1,717 | 98.565 |

Structural nulls (e.g. `well_id` on facility equipment, `failure_mode` on preventive work, `actual_finish_ts` on open work orders) are expected by design and are not defects.

## 4. Detection recall against injected defects

The generator deliberately injects defects into the raw layer and records them in `data/raw/_injected_defects.json`. This lets us test that the cleaning step finds them all.

| Injected defect | Injected | Detected |
|---|---:|---:|
| production_alt_date_format | 175 | 175 |
| production_wellid_format | 60 | 60 |
| production_duplicates | 40 | 40 |
| production_gas_in_mmscf | 719 | 719 |
| production_negative_water | 15 | 15 |
| production_oil_10x_spike | 12 | 12 |
| downtime_start_end_swapped | 8 | 8 |
| downtime_missing_end | 5 | 5 |
| downtime_orphan_equipment | 3 | 3 |
| downtime_duplicates | 6 | 6 |
| cost_duplicates | 12 | 12 |
| workorder_orphan_equipment | 4 | 4 |
| params_sentinel_9999 | 40 | 40 |
| params_temp_in_fahrenheit | 1,037 | 1,037 |
| fluid_watercut_as_fraction | 18 | 18 |

## 5. Production reconciliation

Each well-month is reconciled as: `gap to target = target - actual`, `unexplained gap = gap to target - logged losses`. A positive unexplained gap is shortfall that no loss record accounts for (unlogged trips, plan optimism, allocation error). See `outputs/tables/production_reconciliation_well_month.csv`.
