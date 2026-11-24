-- approved AFE = baseline + approved changes; CAPEX actuals = GL by WBS (incl. opening); CAPEX commitments = PROC open commitments by WBS
-- (EUR contracts at the AFE planning rate 1.12 USD/EUR); remaining = approved - actual - open commitments.
WITH gl AS (SELECT wbs_id, sum(amount_usd) AS gl_usd FROM canon.fact_gl_line WHERE wbs_id IS NOT NULL GROUP BY ALL),
     ca AS (SELECT wbs_id, sum(amount_usd) AS capex_usd FROM canon.fact_afe_actual GROUP BY ALL),
     pc AS (SELECT wbs_id, sum(CASE WHEN ccy = 'USD' THEN open_commitment ELSE round(open_commitment * 1.12, 2) END) AS proc_open FROM canon.fact_commitment
            WHERE wbs_id IS NOT NULL GROUP BY ALL),
     cc AS (SELECT a.wbs_id, c.open_commitment_usd FROM canon.fact_afe_commitment c JOIN canon.dim_afe a USING (afe_id)
            QUALIFY row_number() OVER (PARTITION BY c.afe_id ORDER BY c.as_of DESC) = 1)
SELECT 'CAPEX actual <> GL by WBS' AS issue, coalesce(gl.wbs_id, ca.wbs_id) AS key, coalesce(ca.capex_usd, 0) - coalesce(gl.gl_usd, 0) AS diff
FROM gl FULL OUTER JOIN ca USING (wbs_id)
WHERE coalesce(gl.wbs_id, ca.wbs_id) IN (SELECT wbs_id FROM canon.dim_afe) AND abs(coalesce(ca.capex_usd, 0) - coalesce(gl.gl_usd, 0)) > 0.02
UNION ALL
SELECT 'CAPEX commitment <> PROC open commitment', coalesce(pc.wbs_id, cc.wbs_id), coalesce(cc.open_commitment_usd, 0) - coalesce(pc.proc_open, 0)
FROM pc FULL OUTER JOIN cc USING (wbs_id) WHERE abs(coalesce(cc.open_commitment_usd, 0) - coalesce(pc.proc_open, 0)) > 0.02;
