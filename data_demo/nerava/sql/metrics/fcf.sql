WITH x AS (
  SELECT period_id, entity_id,
         -sum(CASE WHEN in_ebitda OR (account_native IN ('110100', '110200', '130100', '200100', '200200', '200300', '200400') AND doc_type <> 'OB')
                   THEN amount_usd ELSE 0 END) AS ocf,
         sum(CASE WHEN account_native = '150200' AND doc_type <> 'OB' THEN amount_usd ELSE 0 END)
           + sum(CASE WHEN account_native IN ('200110', '200310') AND doc_type <> 'OB' THEN amount_usd ELSE 0 END) AS capex_paid
  FROM canon.fact_gl_line WHERE period_id = $period GROUP BY ALL)
SELECT period_id, entity_id, round(ocf, 2) AS ocf_usd, round(capex_paid, 2) AS capex_paid_usd, round(ocf - capex_paid, 2) AS fcf_usd FROM x ORDER BY 2;
