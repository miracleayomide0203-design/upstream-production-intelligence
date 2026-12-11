-- Open work-order backlog at each month end (count and labour hours)
WITH RECURSIVE m(month_end) AS (
    SELECT date('2024-12-31')
    UNION ALL
    SELECT date(month_end, '+1 day', '+1 month', '-1 day') FROM m WHERE month_end < '2026-11-30'
)
SELECT m.month_end,
       COUNT(w.wo_id) AS open_wos,
       ROUND(SUM(w.labour_hours), 1) AS open_labour_hrs,
       SUM(CASE WHEN julianday(m.month_end) - julianday(w.created_ts) > 30 THEN 1 ELSE 0 END) AS open_over_30d
FROM m
LEFT JOIN work_orders w
  ON w.created_ts <= m.month_end || ' 23:59:59'
 AND w.status <> 'Cancelled'
 AND (w.actual_finish_ts IS NULL OR w.actual_finish_ts > m.month_end || ' 23:59:59')
GROUP BY m.month_end ORDER BY m.month_end;
