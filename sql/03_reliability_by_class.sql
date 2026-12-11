-- Failure count, MTTR and unplanned downtime by equipment class (unplanned failures only)
-- MTTR = total repair hours / failures
SELECT e.equipment_class,
       COUNT(DISTINCT e.equipment_id) AS n_equipment,
       COUNT(d.event_id) AS n_failures,
       ROUND(SUM(d.duration_hrs), 1) AS unplanned_downtime_hrs,
       ROUND(SUM(d.duration_hrs) / NULLIF(COUNT(d.event_id), 0), 1) AS mttr_hrs,
       ROUND(COUNT(d.event_id) / (COUNT(DISTINCT e.equipment_id) * 2.0), 3) AS failures_per_eq_year
FROM equipment e
LEFT JOIN downtime_events d ON d.equipment_id = e.equipment_id AND d.downtime_type = 'Unplanned'
GROUP BY e.equipment_class
ORDER BY n_failures DESC;
