-- EBITDA by entity and segment for $period (USD, income sign).
SELECT g.period_id, g.entity_id, e.segment, round(-sum(g.amount_usd), 2) AS ebitda_usd
FROM canon.fact_gl_line g JOIN canon.dim_entity e ON e.entity_id = g.entity_id
WHERE g.in_ebitda AND g.period_id = $period
GROUP BY ALL ORDER BY g.entity_id;
