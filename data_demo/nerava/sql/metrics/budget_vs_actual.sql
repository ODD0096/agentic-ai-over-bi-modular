WITH a AS (SELECT entity_id, mgmt_line, -sum(amount_usd) AS actual FROM canon.fact_gl_line WHERE in_ebitda AND period_id = $period GROUP BY ALL),
     b AS (SELECT entity_id, mgmt_line, -sum(amount_usd) AS plan FROM canon.fact_plan WHERE in_ebitda AND period_id = $period AND version_id = $version GROUP BY ALL)
SELECT coalesce(a.entity_id, b.entity_id) AS entity_id, coalesce(a.mgmt_line, b.mgmt_line) AS mgmt_line,
       round(coalesce(a.actual, 0), 2) AS actual_usd, round(coalesce(b.plan, 0), 2) AS plan_usd,
       round(coalesce(a.actual, 0) - coalesce(b.plan, 0), 2) AS variance_usd
FROM a FULL OUTER JOIN b ON a.entity_id = b.entity_id AND a.mgmt_line = b.mgmt_line ORDER BY 1, 2;
