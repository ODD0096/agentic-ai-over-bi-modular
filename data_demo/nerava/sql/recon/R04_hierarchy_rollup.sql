-- Entity -> segment -> group roll-up of $period EBITDA: every posting entity sits in the hierarchy and the levels add up.
WITH e AS (SELECT g.entity_id, -sum(g.amount_usd) AS v FROM canon.fact_gl_line g WHERE g.in_ebitda AND g.period_id = $period GROUP BY ALL),
     h AS (SELECT e.entity_id, e.v, d.segment FROM e LEFT JOIN canon.dim_entity d USING (entity_id)),
     s AS (SELECT segment, sum(v) AS v FROM h GROUP BY ALL)
SELECT 'entity without segment' AS issue, entity_id AS key, v FROM h WHERE segment IS NULL
UNION ALL
SELECT 'group <> sum of segments', 'NEG', (SELECT sum(v) FROM s) - (SELECT sum(v) FROM e) WHERE abs((SELECT sum(v) FROM s) - (SELECT sum(v) FROM e)) > 0.001
UNION ALL
SELECT 'hierarchy edge missing', d.entity_id, NULL FROM canon.dim_entity d WHERE NOT EXISTS (SELECT 1 FROM canon.dim_hierarchy x WHERE x.node = d.entity_id);
