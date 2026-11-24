-- MAPE of entity EBITDA per latest-estimate version over its forecast months that are now closed actuals.
WITH v AS (SELECT version_id, cutover_period FROM canon.reg_dataset_version WHERE kind = 'latest_estimate'),
     f AS (SELECT p.version_id, p.entity_id, p.period_id, -sum(p.amount_usd) AS fc FROM canon.fact_plan p JOIN v USING (version_id)
           WHERE p.in_ebitda AND p.period_id > v.cutover_period GROUP BY ALL),
     a AS (SELECT entity_id, period_id, -sum(amount_usd) AS act FROM canon.fact_gl_line WHERE in_ebitda GROUP BY ALL),
     closed AS (SELECT period_id FROM canon.dim_fiscal_period WHERE status = 'closed')
SELECT f.version_id, count(*) AS points, round(avg(abs(f.fc - a.act) / nullif(abs(a.act), 0)), 4) AS mape
FROM f JOIN a USING (entity_id, period_id) JOIN closed USING (period_id) WHERE abs(a.act) > 1000000
GROUP BY ALL ORDER BY 1;
