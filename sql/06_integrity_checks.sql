-- Referential-integrity and validity checks on the processed layer (all should return 0)
SELECT 'production -> wells' AS check_name, COUNT(*) AS violations
  FROM daily_production p LEFT JOIN wells w ON w.well_id = p.well_id WHERE w.well_id IS NULL
UNION ALL SELECT 'downtime -> equipment', COUNT(*)
  FROM downtime_events d LEFT JOIN equipment e ON e.equipment_id = d.equipment_id WHERE e.equipment_id IS NULL
UNION ALL SELECT 'work_orders -> equipment', COUNT(*)
  FROM work_orders w LEFT JOIN equipment e ON e.equipment_id = w.equipment_id WHERE e.equipment_id IS NULL
UNION ALL SELECT 'costs -> work_orders', COUNT(*)
  FROM maintenance_costs c LEFT JOIN work_orders w ON w.wo_id = c.wo_id WHERE w.wo_id IS NULL
UNION ALL SELECT 'losses -> wells', COUNT(*)
  FROM production_losses l LEFT JOIN wells w ON w.well_id = l.well_id WHERE w.well_id IS NULL
UNION ALL SELECT 'duplicate (well,date)', COUNT(*) FROM (
  SELECT well_id, date FROM daily_production GROUP BY 1, 2 HAVING COUNT(*) > 1)
UNION ALL SELECT 'negative volumes', COUNT(*) FROM daily_production
  WHERE oil_bbl < 0 OR gas_mscf < 0 OR water_bbl < 0
UNION ALL SELECT 'event end before start', COUNT(*) FROM downtime_events WHERE end_ts < start_ts;
