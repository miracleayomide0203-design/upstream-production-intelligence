-- Maintenance cost by month, work-order type and cost type, and cost per boe
WITH c AS (
    SELECT strftime('%Y-%m', c.cost_date) AS month, w.wo_type, c.cost_type, SUM(c.amount_usd) AS usd
    FROM maintenance_costs c JOIN work_orders w ON w.wo_id = c.wo_id
    GROUP BY 1, 2, 3
), boe AS (
    SELECT month, SUM(boe) AS boe FROM daily_production GROUP BY month
)
SELECT c.month, c.wo_type, c.cost_type, ROUND(c.usd, 0) AS cost_usd,
       ROUND(SUM(c.usd) OVER (PARTITION BY c.month) / b.boe, 3) AS month_cost_per_boe
FROM c LEFT JOIN boe b ON b.month = c.month  -- left join: repairs finishing after the window keep their cost
ORDER BY c.month, c.wo_type, c.cost_type;
