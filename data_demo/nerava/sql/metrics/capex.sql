SELECT period_id, entity_id, round(sum(amount_usd), 2) AS capex_usd
FROM canon.fact_gl_line WHERE account_native = '150200' AND doc_type <> 'OB' AND period_id = $period GROUP BY ALL ORDER BY 2;
