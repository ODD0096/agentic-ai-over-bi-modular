SELECT asset_id, period_id, count(*) AS days, round(sum(gross_boe) / count(*), 1) AS gross_boed, round(sum(net_boe) / count(*), 1) AS net_boed,
       round(sum(net_oil_bbl) / count(*), 1) AS net_oil_bpd
FROM canon.fact_production_daily WHERE period_id = $period GROUP BY ALL ORDER BY 1;
