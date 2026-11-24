-- net = round(gross x effective-dated WI); terminal eligible production (COMM) = historian net oil; JV monthly allocation = sum of daily.
SELECT 'missing WI' AS issue, asset_id, CAST(prod_date AS VARCHAR) AS key, NULL::DOUBLE AS diff FROM canon.fact_production_daily WHERE wi IS NULL
UNION ALL
SELECT 'net <> gross x WI', asset_id, CAST(prod_date AS VARCHAR), net_oil_bbl - round(gross_oil_bbl * wi) FROM canon.fact_production_daily
WHERE net_oil_bbl <> round(gross_oil_bbl * wi)
UNION ALL
SELECT 'terminal production_in <> net oil', p.asset_id, CAST(p.prod_date AS VARCHAR), i.production_in - p.net_oil_bbl
FROM canon.fact_production_daily p JOIN canon.fact_inventory_daily i ON i.asset_id = p.asset_id AND i.stock_date = p.prod_date AND i.product_id = 'PRD-CRUDE'
WHERE i.production_in <> p.net_oil_bbl
UNION ALL
SELECT 'JV allocation <> sum of daily gross', j.field, a.period_id, a.gross_oil_bbl - sum(p.gross_oil_bbl)
FROM canon.fact_jv_allocation a JOIN canon.dim_jv j ON j.id = a.jv_id JOIN canon.fact_production_daily p ON p.asset_id = j.field AND p.period_id = a.period_id
GROUP BY j.field, a.period_id, a.gross_oil_bbl HAVING a.gross_oil_bbl <> sum(p.gross_oil_bbl)
UNION ALL
SELECT 'well sum <> field gross', w.field, CAST(d.prod_date AS VARCHAR), sum(d.oil_bbl) - max(p.gross_oil_bbl)
FROM canon.fact_well_production_daily d JOIN canon.dim_well w ON w.id = d.well_id JOIN canon.fact_production_daily p ON p.asset_id = w.field AND p.prod_date = d.prod_date
GROUP BY w.field, d.prod_date HAVING sum(d.oil_bbl) <> max(p.gross_oil_bbl);
