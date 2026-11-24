-- Every money value carries a currency and every volume a unit (canonical facts).
SELECT 'fact_gl_line' AS tbl, count(*) AS n FROM canon.fact_gl_line WHERE txn_ccy IS NULL OR func_ccy IS NULL OR (qty IS NOT NULL AND unit_id IS NULL) HAVING count(*) > 0
UNION ALL SELECT 'fact_plan', count(*) FROM canon.fact_plan WHERE plan_ccy IS NULL OR func_ccy IS NULL OR (qty IS NOT NULL AND unit_id IS NULL) HAVING count(*) > 0
UNION ALL SELECT 'fact_sale', count(*) FROM canon.fact_sale WHERE invoice_ccy IS NULL OR unit_id IS NULL HAVING count(*) > 0
UNION ALL SELECT 'fact_po_line', count(*) FROM canon.fact_po_line WHERE ccy IS NULL HAVING count(*) > 0
UNION ALL SELECT 'fact_vendor_invoice', count(*) FROM canon.fact_vendor_invoice WHERE ccy IS NULL HAVING count(*) > 0
UNION ALL SELECT 'fact_payroll', count(*) FROM canon.fact_payroll WHERE ccy IS NULL HAVING count(*) > 0
UNION ALL SELECT 'fact_inventory_daily', count(*) FROM canon.fact_inventory_daily WHERE unit_id IS NULL HAVING count(*) > 0
UNION ALL SELECT 'fact_lifting', count(*) FROM canon.fact_lifting WHERE unit_id IS NULL HAVING count(*) > 0
UNION ALL SELECT 'fact_market_price', count(*) FROM canon.fact_market_price WHERE unit IS NULL HAVING count(*) > 0
UNION ALL SELECT 'fact_price_deck_point', count(*) FROM canon.fact_price_deck_point WHERE unit IS NULL HAVING count(*) > 0
UNION ALL SELECT 'fact_target', count(*) FROM canon.fact_target WHERE unit IS NULL HAVING count(*) > 0;
