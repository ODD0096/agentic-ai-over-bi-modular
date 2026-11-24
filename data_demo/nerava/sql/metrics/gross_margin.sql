SELECT period_id, entity_id,
       round(-sum(CASE WHEN mgmt_line LIKE 'REV_%' THEN amount_usd ELSE 0 END), 2) AS revenue_usd,
       round(sum(CASE WHEN mgmt_line = 'COGS' THEN amount_usd ELSE 0 END), 2) AS cogs_usd,
       round(-sum(CASE WHEN mgmt_line LIKE 'REV_%' OR mgmt_line = 'COGS' THEN amount_usd ELSE 0 END), 2) AS gross_margin_usd,
       round(-sum(CASE WHEN mgmt_line LIKE 'REV_%' OR mgmt_line = 'COGS' THEN amount_usd ELSE 0 END)
             / nullif(-sum(CASE WHEN mgmt_line LIKE 'REV_%' THEN amount_usd ELSE 0 END), 0), 4) AS gross_margin_pct
FROM canon.fact_gl_line WHERE period_id = $period GROUP BY ALL ORDER BY 2;
