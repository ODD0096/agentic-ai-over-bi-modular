-- Fixture A driver decomposition, computed from canonical rows (FINANCIAL_LOGIC.md §11).
-- Parameters: $period (YYYY-MM), $version (plan version), $deck (deck holding the version's planning FX), $year, $segment.
WITH rates AS (
    SELECT substr(series_id, 4, 3) AS ccy, value AS br FROM canon.fact_price_deck_point
    WHERE deck_id = $deck AND series_id LIKE 'FX\_%USD' ESCAPE '\' AND period_key = $year
    QUALIFY row_number() OVER (PARTITION BY series_id ORDER BY version DESC) = 1
    UNION ALL SELECT 'USD', 1.0),
ents AS (SELECT entity_id FROM canon.dim_entity WHERE segment = $segment),
a AS (SELECT g.mgmt_line, g.bridge_category, g.profit_centre_id, g.product_id, g.qty,
             -g.amount_usd AS c_usd, -round(g.amount_txn * r.br, 2) AS c_br
      FROM canon.fact_gl_line g JOIN ents USING (entity_id) JOIN rates r ON r.ccy = g.txn_ccy
      WHERE g.period_id = $period AND g.in_ebitda),
b AS (SELECT p.mgmt_line, p.bridge_category, p.profit_centre_id, p.product_id, p.qty, -p.amount_usd AS c
      FROM canon.fact_plan p JOIN ents USING (entity_id) WHERE p.version_id = $version AND p.period_id = $period AND p.in_ebitda),
ra AS (SELECT profit_centre_id, product_id, sum(qty) AS qa, sum(c_br) AS r_a FROM a WHERE bridge_category = 'REVENUE' GROUP BY ALL),
rb AS (SELECT profit_centre_id, product_id, sum(qty) AS qb, sum(c) AS r_b FROM b WHERE bridge_category = 'REVENUE' GROUP BY ALL),
rv AS (SELECT coalesce(ra.qa, 0) AS qa, coalesce(ra.r_a, 0) AS r_a, coalesce(rb.qb, 0) AS qb, coalesce(rb.r_b, 0) AS r_b
       FROM ra FULL OUTER JOIN rb ON ra.profit_centre_id = rb.profit_centre_id AND ra.product_id = rb.product_id)
SELECT
    (SELECT sum(c) FROM b) AS budget_ebitda,
    (SELECT sum(c_usd) FROM a) AS actual_ebitda,
    (SELECT sum(CASE WHEN qb <> 0 THEN r_a - r_b / qb * qa ELSE 0 END) FROM rv) AS price,
    (SELECT sum(CASE WHEN qb <> 0 THEN (qa - qb) * r_b / qb ELSE r_a - r_b END) FROM rv) AS volume,
    (SELECT coalesce(sum(c_br), 0) FROM a WHERE bridge_category = 'LIFT_INTERV') - (SELECT coalesce(sum(c), 0) FROM b WHERE bridge_category = 'LIFT_INTERV') AS lift_interv,
    (SELECT sum(c_usd - c_br) FROM a) AS fx,
    (SELECT coalesce(sum(c_br), 0) FROM a WHERE bridge_category = 'OTHER') - (SELECT coalesce(sum(c), 0) FROM b WHERE bridge_category = 'OTHER') AS other;
