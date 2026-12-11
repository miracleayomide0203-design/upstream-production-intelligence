-- Production attainment by field and month (actual vs business-plan target)
-- attainment_pct = actual / target * 100
WITH actual AS (
    SELECT w.field_id, p.month, SUM(p.oil_bbl) AS actual_oil_bbl, SUM(p.gas_mscf) AS gas_mscf,
           SUM(p.water_bbl) AS water_bbl
    FROM daily_production p JOIN wells w ON w.well_id = p.well_id
    GROUP BY w.field_id, p.month
), target AS (
    SELECT w.field_id, t.month, SUM(t.target_oil_bbl) AS target_oil_bbl
    FROM production_targets t JOIN wells w ON w.well_id = t.well_id
    GROUP BY w.field_id, t.month
), loss AS (
    SELECT field_id, month, SUM(lost_oil_bbl) AS logged_loss_bbl
    FROM production_losses GROUP BY field_id, month
)
SELECT a.field_id, f.field_name, a.month,
       ROUND(a.actual_oil_bbl, 0) AS actual_oil_bbl,
       ROUND(t.target_oil_bbl, 0) AS target_oil_bbl,
       ROUND(100.0 * a.actual_oil_bbl / t.target_oil_bbl, 2) AS attainment_pct,
       ROUND(COALESCE(l.logged_loss_bbl, 0), 0) AS logged_loss_bbl,
       ROUND(100.0 * a.water_bbl / (a.water_bbl + a.actual_oil_bbl), 2) AS water_cut_pct
FROM actual a
JOIN target t ON t.field_id = a.field_id AND t.month = a.month
JOIN fields f ON f.field_id = a.field_id
LEFT JOIN loss l ON l.field_id = a.field_id AND l.month = a.month
ORDER BY a.field_id, a.month;
