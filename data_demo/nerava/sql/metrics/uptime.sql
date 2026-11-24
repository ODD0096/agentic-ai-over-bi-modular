SELECT asset_id, period_id, round(avg(availability), 4) AS uptime FROM canon.fact_production_daily WHERE period_id = $period GROUP BY ALL ORDER BY 1;
