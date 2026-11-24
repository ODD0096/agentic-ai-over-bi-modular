WITH c AS (SELECT asset_id, sum(amount_usd) AS cost FROM canon.fact_gl_line
           WHERE mgmt_line IN ('OPEX_LIFTING', 'OPEX_INTERVENTION', 'OPEX_MAINTENANCE', 'OPEX_JV') AND period_id = $period AND asset_id IS NOT NULL GROUP BY ALL),
     p AS (SELECT asset_id, sum(net_boe) AS boe FROM canon.fact_production_daily WHERE period_id = $period GROUP BY ALL)
SELECT p.asset_id, round(coalesce(c.cost, 0), 2) AS cost_usd, round(p.boe) AS net_boe, round(coalesce(c.cost, 0) / nullif(p.boe, 0), 4) AS usd_per_boe
FROM p LEFT JOIN c USING (asset_id) ORDER BY 1;
