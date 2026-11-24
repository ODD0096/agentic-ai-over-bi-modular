-- Commitment consumption: GL actual is recognised once, at goods receipt (doc type WE, assignment = PO line);
-- open commitment = PO value - GR value unless final delivery; the PROC snapshot agrees; invoices clear GR/IR only.
SELECT 'GR not in GL (or amount differs)' AS issue, r.gr_id AS key, r.amount - coalesce(sum(g.amount_txn), 0) AS diff
FROM canon.fact_goods_receipt r LEFT JOIN canon.fact_gl_line g ON g.doc_ref = r.gr_id AND g.doc_type = 'WE' AND g.amount_txn > 0
WHERE r.gr_date >= (SELECT min(posting_date) FROM canon.fact_gl_line)
GROUP BY r.gr_id, r.amount HAVING abs(r.amount - coalesce(sum(g.amount_txn), 0)) > 0.005
UNION ALL
SELECT 'PO invoice posted to P&L (double count)', g.doc_ref, g.amount_txn FROM canon.fact_gl_line g
JOIN canon.fact_vendor_invoice v ON v.invoice_id = g.doc_ref WHERE v.gr_id IS NOT NULL AND g.account_native NOT IN ('200100', '200110', '200300', '200310')
UNION ALL
SELECT 'snapshot <> computed open commitment', c.po_line_id, c.open_commitment - coalesce(s.open_value, 0)
FROM canon.fact_commitment c LEFT JOIN (SELECT * FROM canon.fact_commitment_snapshot
                                        QUALIFY as_of = max(as_of) OVER ()) s USING (po_line_id)
WHERE abs(c.open_commitment - coalesce(s.open_value, 0)) > 0.005
UNION ALL
SELECT 'received exceeds PO value', po_line_id, received - net_value FROM canon.fact_commitment WHERE received > net_value + 0.005;
