-- Data-quality findings from the most recent successful ETL run.
SELECT q.severity,
       q.source_table,
       q.check_name,
       q.rows_affected,
       q.action_taken,
       q.sample_ids,
       r.run_id,
       r.finished_at                                                      AS run_finished_at
FROM data_quality_issues q
JOIN etl_run_log r ON r.run_id = q.run_id
WHERE r.run_id = (SELECT MAX(run_id) FROM etl_run_log WHERE status = 'SUCCESS')
ORDER BY FIELD(q.severity, 'ERROR', 'WARNING', 'INFO'), q.rows_affected DESC;
