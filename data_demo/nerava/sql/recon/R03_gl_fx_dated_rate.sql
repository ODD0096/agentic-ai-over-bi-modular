-- Non-USD GL lines are translated at the market's dated rate (same day, else the latest rate up to 3 days before);
-- the stored rate equals the market rate and amount_usd = amount_txn x rate (tolerance 0.05 for the balancing line).
WITH l AS (SELECT entity_id, doc_no, fiscal_year, line_no, posting_date, txn_ccy, amount_txn, amount_usd, fx_rate_usd
           FROM canon.fact_gl_line WHERE txn_ccy <> 'USD'),
     f AS (SELECT ccy, rate_date, usd_per_unit FROM canon.fact_fx_rate WHERE rate_type = 'M'),
     r AS (SELECT l.*, f.rate_date AS mkt_date, f.usd_per_unit AS mkt_rate FROM l ASOF LEFT JOIN f ON f.ccy = l.txn_ccy AND l.posting_date >= f.rate_date)
SELECT * FROM r
WHERE mkt_rate IS NULL OR posting_date - mkt_date > 3 OR abs(mkt_rate - fx_rate_usd) > 1e-9 OR abs(amount_usd - amount_txn * mkt_rate) > 0.05;
