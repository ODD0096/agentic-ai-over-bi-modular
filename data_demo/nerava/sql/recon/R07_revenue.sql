-- Revenue = invoiced sold volume x realised unit price per invoice; crude price = benchmark + differential + premium;
-- every sales invoice is in the GL revenue at the same USD amount; crude invoice volume = lifting B/L volume.
SELECT 'amount <> qty x unit price' AS issue, invoice_id AS key, amount - round(qty * realised_unit_price, 2) AS diff FROM canon.fact_sale
WHERE abs(amount - round(qty * realised_unit_price, 2)) > 0.01
UNION ALL
SELECT 'crude price <> benchmark + differential + premium', invoice_id, realised_unit_price - (benchmark_price + differential + premium)
FROM canon.fact_sale WHERE product_id = 'PRD-CRUDE' AND kind = 'crude' AND abs(realised_unit_price - round(benchmark_price + differential + premium, 4)) > 0.00005
UNION ALL
SELECT 'invoice qty <> B/L qty', s.invoice_id, s.qty - l.bl_qty FROM canon.fact_sale s JOIN canon.fact_lifting l USING (lifting_id) WHERE s.qty <> l.bl_qty
UNION ALL
SELECT 'invoice not in GL revenue', s.invoice_id, s.amount - coalesce(-sum(g.amount_usd), 0)
FROM canon.fact_sale s LEFT JOIN canon.fact_gl_line g ON g.doc_ref = s.invoice_id AND g.entity_id = s.entity_id AND g.mgmt_line LIKE 'REV_%'
GROUP BY s.invoice_id, s.amount HAVING abs(s.amount - coalesce(-sum(g.amount_usd), 0)) > 0.005;
