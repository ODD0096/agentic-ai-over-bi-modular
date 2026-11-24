-- closing = opening + eligible production + receipts - liftings - losses, and opening(d) = closing(d-1), per location and product.
SELECT 'equation' AS issue, location, product_id, stock_date, closing - (opening + production_in + receipts - liftings - losses) AS diff
FROM canon.fact_inventory_daily WHERE closing <> opening + production_in + receipts - liftings - losses
UNION ALL
SELECT 'continuity', location, product_id, stock_date, opening - prev_closing FROM (
    SELECT *, lag(closing) OVER (PARTITION BY location, product_id ORDER BY stock_date) AS prev_closing FROM canon.fact_inventory_daily)
WHERE prev_closing IS NOT NULL AND opening <> prev_closing
UNION ALL
SELECT 'negative stock', location, product_id, stock_date, closing FROM canon.fact_inventory_daily WHERE closing < 0
UNION ALL
SELECT 'liftings <> lifting records', i.location, i.product_id, i.stock_date, i.liftings - coalesce(sum(l.bl_qty), 0)
FROM canon.fact_inventory_daily i LEFT JOIN canon.fact_lifting l ON l.terminal_code = i.location AND l.bl_date = i.stock_date
WHERE i.location LIKE 'TERM-%' GROUP BY i.location, i.product_id, i.stock_date, i.liftings HAVING i.liftings <> coalesce(sum(l.bl_qty), 0);
