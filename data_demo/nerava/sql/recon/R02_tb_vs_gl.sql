-- ERP trial balance vs aggregated GL lines per company code, period and account (no balancing entries invented).
SELECT entity_id, period_id, account_native, gl_net_usd, tb_net_usd, gl_net_func, tb_net_func, gl_lines, tb_lines
FROM canon.fact_period_balance
WHERE gl_net_usd <> tb_net_usd OR gl_net_func <> tb_net_func OR gl_lines <> coalesce(tb_lines, -1);
