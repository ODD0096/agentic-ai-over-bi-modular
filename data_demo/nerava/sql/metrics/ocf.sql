-- Indirect OCF: EBITDA - increase in operating assets + increase in operating liabilities (signed GL: assets +, liabilities -).
SELECT period_id, entity_id,
       round(-sum(CASE WHEN in_ebitda THEN amount_usd ELSE 0 END), 2) AS ebitda_usd,
       round(-sum(CASE WHEN account_native IN ('110100', '110200', '130100', '200100', '200200', '200300', '200400') AND doc_type <> 'OB'
                       THEN amount_usd ELSE 0 END), 2) AS working_capital_change_usd,
       round(-sum(CASE WHEN in_ebitda OR (account_native IN ('110100', '110200', '130100', '200100', '200200', '200300', '200400') AND doc_type <> 'OB')
                       THEN amount_usd ELSE 0 END), 2) AS ocf_usd
FROM canon.fact_gl_line WHERE period_id = $period GROUP BY ALL ORDER BY 2;
