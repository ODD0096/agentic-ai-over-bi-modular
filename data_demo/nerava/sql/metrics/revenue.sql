SELECT g.period_id, g.entity_id, g.mgmt_line, round(-sum(g.amount_usd), 2) AS revenue_usd
FROM canon.fact_gl_line g WHERE g.mgmt_line LIKE 'REV_%' AND g.period_id = $period GROUP BY ALL ORDER BY 2, 3;
