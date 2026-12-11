# Power BI build guide

**Author:** Olumuyiwa Ayomide Olorunfemi

This guide rebuilds the Upstream Production & Asset Reliability dashboard in **Power BI Desktop**, using the project's cleaned data. Expect about 3 to 5 hours. The web dashboard (`web/index.html`) is the visual reference for every page.

## 1. Load the data (Home > Get data > Text/CSV)
Load these files from `data/processed/`: `fields`, `assets`, `wells`, `equipment`, `daily_production`, `production_targets`, `production_losses`, `downtime_events`, `operational_events`, `work_orders`, `maintenance_costs`, `fluid_measurements`.
Load these from `outputs/tables/` as static model results: `pdm_risk_register`, `pdm_model_comparison`, `pdm_decile_lift`, `forecast_history`, `forecast_forward_28d`, `forecast_backtest_metrics`, `kaplan_meier_by_class`, `weibull_by_class`, `gap_decomposition_waterfall`, `scenario_downtime_reduction`.

In Power Query, set the date and timestamp columns to Date/Time. In `production_targets`, add a column: `MonthStart = Date.FromText([month] & "-01")`.

## 2. Model (star schema, Model view)
| From (many) | To (one) | Key |
|---|---|---|
| wells | assets | asset_id |
| assets | fields | field_id |
| daily_production | wells | well_id |
| production_targets | wells | well_id |
| production_losses | wells | well_id |
| equipment | assets | asset_id |
| downtime_events | equipment | equipment_id |
| work_orders | equipment | equipment_id |
| maintenance_costs | work_orders | wo_id |
| daily_production[date], production_losses[date], production_targets[MonthStart], downtime_events[start_ts] (date part), maintenance_costs[cost_date] | DimDate | Date |

Create `DimDate` and all measures from `measures.dax`. Mark DimDate as the date table.

## 3. Theme and canvas
Import the theme (View > Themes > Browse) from `Upstream_Theme.json`. Set the canvas to 1440 × 900 (custom) and the wallpaper to `#0E0E0F`. Add a dark rectangle for the left navigation pane, with buttons that use page navigation. Put a white rounded rectangle (radius 24) behind the visuals. KPI cards use `#F6F6F7` with 16-px rounded corners; the first card on each page uses `#151515` with white text.

## 4. Pages (mirror the web dashboard)
| Page | Visuals |
|---|---|
| Executive Overview | 4 KPI cards (Attainment %, Avg Oil Rate, Logged Loss, Water Cut %) with sparklines, line + area of Avg Oil Rate vs Target Rate by month, donut of Logged Loss by loss_category, bar chart of top drivers, table of weakest wells with conditional icons, bar chart of attainment by field |
| Production Performance | stacked column of oil by field and month, scatter (Water Cut % vs bopd per well), matrix heatmap (well × month, Attainment % with background colour scale), well scorecard table |
| Loss Intelligence | Pareto bar chart (loss_subcategory), waterfall from `gap_decomposition_waterfall`, stacked column of loss by category and month, decomposition tree (field → asset → well → category) |
| Asset Reliability | KPI cards (Failures, MTBF, MTTR, Availability), bar chart of failures by equipment_class, line chart of Kaplan-Meier survival (t, survival, legend = class), Weibull table, bad-actor table |
| Predictive Maintenance | risk-register table (conditional formatting on failure_risk_14d), clustered column chart of model comparison, column chart of decile lift |
| Maintenance Cost | stacked column of cost by month and wo_type, bar chart of cost by class, line chart of Open Work Orders by week, PM Compliance % card |
| Forecasting | line chart of history + forecast with error bars or an area band (p10/p90), backtest metrics table |
| Scenario Modelling | What-if parameters *Reduction %* and *Oil Price*, cards for Recovered (bopd) and Illustrative Value, bar chart of recovered oil by category |

Slicers (synced across pages): Field, Asset, Well, Date (between).

## 5. Publish
Use File > Publish to Power BI Service. To share it publicly, use **Publish to web**, which needs a Power BI account; your tenant admin must allow it. That gives you a public `app.powerbi.com` link to put in your portfolio. Commit the `.pbix` to your GitHub repository.
