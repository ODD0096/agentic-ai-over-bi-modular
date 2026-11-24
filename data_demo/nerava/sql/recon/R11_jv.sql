-- JV: billed share = gross x WI applied by the operator; differences to the effective-dated WI must be covered by an open dispute;
-- NEG's GL JIB postings per JV-period = the operator's billed share.
WITH j AS (SELECT jib.jv_id, jib.period_id, jib.billed_share_usd, jib.gross_usd, jib.wi_applied, jib.capital, wi.share AS wi_effective
           FROM canon.fact_jv_jib jib JOIN canon.dim_jv jv ON jv.id = jib.jv_id
           JOIN canon.dim_asset_interest wi ON wi.asset = jv.field AND wi.holder = jib.entity_id
                AND last_day(CAST(jib.period_id || '-01' AS DATE)) BETWEEN CAST(wi."from" AS DATE) AND coalesce(CAST(wi."to" AS DATE), DATE '9999-12-31')),
     wd AS (SELECT jv_id, sum(round(gross_usd * wi_effective, 2) - billed_share_usd) AS diff FROM j WHERE NOT capital AND wi_applied <> wi_effective GROUP BY ALL),
     dsp AS (SELECT jv_id, sum(amount_usd) AS amt FROM canon.fact_jv_dispute WHERE kind = 'WI_MISMATCH' AND status = 'open' GROUP BY ALL),
     gl AS (SELECT split_part(doc_ref, '-', 2) || '-' || split_part(doc_ref, '-', 3) AS operator, substr(split_part(doc_ref, '-', 4), 1, 4) || '-' ||
                   substr(split_part(doc_ref, '-', 4), 5, 2) AS period_id, sum(amount_usd) AS gl_usd
            FROM canon.fact_gl_line WHERE doc_type = 'JB' AND account_native IN ('510400', '150200') GROUP BY ALL),
     op AS (SELECT id AS jv_id, operator FROM canon.dim_jv)
SELECT 'billed share <> gross x WI applied' AS issue, jv_id || '/' || period_id AS key, billed_share_usd - round(gross_usd * wi_applied, 2) AS diff
FROM j WHERE abs(billed_share_usd - round(gross_usd * wi_applied, 2)) > 0.011  -- 1 cent: rounding of the operator's share
UNION ALL
SELECT 'WI difference not covered by an open dispute', wd.jv_id, wd.diff - coalesce(dsp.amt, 0) FROM wd LEFT JOIN dsp USING (jv_id)
WHERE abs(wd.diff - coalesce(dsp.amt, 0)) > 0.25  -- per-line cent rounding
UNION ALL
SELECT 'GL JIB <> operator billing', b.jv_id || '/' || b.period_id, coalesce(gl.gl_usd, 0) - b.billed
FROM (SELECT jv_id, period_id, sum(billed_share_usd) AS billed FROM j GROUP BY ALL) b JOIN op USING (jv_id)
LEFT JOIN gl ON gl.operator = op.operator AND gl.period_id = b.period_id
WHERE b.period_id >= (SELECT min(period_id) FROM canon.fact_gl_line) AND abs(coalesce(gl.gl_usd, 0) - b.billed) > 0.005;
