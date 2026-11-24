-- Every GL document balances in transaction, functional and group (USD) currency.
SELECT bukrs, belnr, gjahr,
       round(sum(CASE shkzg WHEN 'S' THEN wrbtr ELSE -wrbtr END), 2) AS diff_txn,
       round(sum(CASE shkzg WHEN 'S' THEN dmbtr ELSE -dmbtr END), 2) AS diff_func,
       round(sum(CASE shkzg WHEN 'S' THEN dmbe2 ELSE -dmbe2 END), 2) AS diff_usd
FROM canon.stg_gl GROUP BY ALL
HAVING abs(diff_txn) > 0.001 OR abs(diff_func) > 0.001 OR abs(diff_usd) > 0.001;
