-- HR actual payroll (latest drop per period) = GL staff cost per entity, cost centre and period, in the functional currency.
WITH hr AS (SELECT entity_id, cost_centre_id, period_id, sum(total_cost) AS hr_cost FROM canon.fact_payroll WHERE kind = 'actual' GROUP BY ALL),
     gl AS (SELECT entity_id, cost_centre_id, period_id, sum(amount_func) AS gl_cost FROM canon.fact_gl_line WHERE mgmt_line = 'STAFF' GROUP BY ALL)
SELECT coalesce(hr.entity_id, gl.entity_id) AS entity_id, coalesce(hr.cost_centre_id, gl.cost_centre_id) AS cost_centre_id,
       coalesce(hr.period_id, gl.period_id) AS period_id, hr.hr_cost, gl.gl_cost
FROM hr FULL OUTER JOIN gl ON hr.entity_id = gl.entity_id AND hr.cost_centre_id = gl.cost_centre_id AND hr.period_id = gl.period_id
WHERE coalesce(hr.period_id, gl.period_id) IN (SELECT DISTINCT period_id FROM hr)
  AND abs(coalesce(hr.hr_cost, 0) - coalesce(gl.gl_cost, 0)) > 0.005;
