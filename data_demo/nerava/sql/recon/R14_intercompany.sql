-- IC receivable (seller) vs IC payable (buyer) per pair and period; every difference must be an explained close reconciliation item.
WITH ic AS (SELECT CASE WHEN account_native = '110200' THEN entity_id ELSE partner_entity_id END AS seller,
                   CASE WHEN account_native = '110200' THEN partner_entity_id ELSE entity_id END AS buyer, period_id, sum(amount_usd) AS diff
            FROM canon.fact_gl_line WHERE account_native IN ('110200', '200200') AND doc_type <> 'OB' GROUP BY ALL HAVING abs(sum(amount_usd)) > 0.005)
SELECT ic.* FROM ic LEFT JOIN canon.fact_close_reconciliation r ON r.kind = 'IC_MATCH' AND r.entity_id = ic.seller AND r.partner_entity_id = ic.buyer
       AND r.period_id = ic.period_id AND abs(r.difference_usd - ic.diff) < 0.005
WHERE r.recon_id IS NULL AND ic.period_id IN (SELECT period_id FROM canon.dim_fiscal_period WHERE status = 'closed');
