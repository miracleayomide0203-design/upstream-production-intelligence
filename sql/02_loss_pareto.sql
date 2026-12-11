-- Pareto of logged production losses by category / sub-category with cumulative share
WITH s AS (
    SELECT loss_category, loss_subcategory, SUM(lost_oil_bbl) AS lost_oil_bbl
    FROM production_losses GROUP BY loss_category, loss_subcategory
)
SELECT loss_category, loss_subcategory, ROUND(lost_oil_bbl, 0) AS lost_oil_bbl,
       ROUND(100.0 * lost_oil_bbl / SUM(lost_oil_bbl) OVER (), 2) AS share_pct,
       ROUND(100.0 * SUM(lost_oil_bbl) OVER (ORDER BY lost_oil_bbl DESC ROWS UNBOUNDED PRECEDING)
             / SUM(lost_oil_bbl) OVER (), 2) AS cumulative_pct
FROM s ORDER BY lost_oil_bbl DESC;
