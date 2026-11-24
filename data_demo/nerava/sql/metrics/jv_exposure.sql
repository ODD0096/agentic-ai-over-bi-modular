WITH j AS (SELECT jib.jv_id, jib.period_id, jib.entity_id, sum(jib.billed_share_usd) AS billed,
                  sum(CASE WHEN jib.capital OR jib.wi_applied = wi.share THEN jib.billed_share_usd ELSE round(jib.gross_usd * wi.share, 2) END) AS expected
           FROM canon.fact_jv_jib jib JOIN canon.dim_jv jv ON jv.id = jib.jv_id
           JOIN canon.dim_asset_interest wi ON wi.asset = jv.field AND wi.holder = jib.entity_id
                AND last_day(CAST(jib.period_id || '-01' AS DATE)) BETWEEN CAST(wi."from" AS DATE) AND coalesce(CAST(wi."to" AS DATE), DATE '9999-12-31')
           WHERE jib.period_id <= $period GROUP BY ALL),
     d AS (SELECT jv_id, sum(amount_usd) AS open_disputes FROM canon.fact_jv_dispute WHERE status = 'open' GROUP BY ALL),
     c AS (SELECT cc.jv_id, sum(cc.called_usd) AS called FROM canon.fact_jv_cash_call cc WHERE cc.period_id <= $period GROUP BY ALL)
SELECT j.jv_id, round(sum(j.billed), 2) AS billed_usd, round(sum(j.expected), 2) AS expected_at_effective_wi_usd,
       round(sum(j.expected - j.billed), 2) AS wi_difference_usd, coalesce(max(d.open_disputes), 0) AS open_disputes_usd,
       round(max(c.called) - sum(j.billed), 2) AS cash_call_balance_usd
FROM j LEFT JOIN d USING (jv_id) LEFT JOIN c USING (jv_id) GROUP BY j.jv_id ORDER BY 1;
