-- Days where |Brent - deck Brent| > threshold; longest consecutive run per deck (O&G pack reforecast trigger).
WITH d AS (SELECT deck_id, value AS deck_brent FROM canon.fact_price_deck_point WHERE series_id = 'BRENT' AND deck_id = $deck
           QUALIFY row_number() OVER (PARTITION BY deck_id ORDER BY version DESC) = 1),
     b AS (SELECT price_date, value FROM canon.fact_market_price WHERE series_id = 'BRENT' AND price_date >= $since),
     x AS (SELECT b.price_date, abs(b.value - d.deck_brent) > $threshold AS breach FROM b CROSS JOIN d),
     g AS (SELECT *, row_number() OVER (ORDER BY price_date) - row_number() OVER (PARTITION BY breach ORDER BY price_date) AS grp FROM x)
SELECT min(price_date) AS run_start, max(price_date) AS run_end, count(*) AS trading_days FROM g WHERE breach GROUP BY grp ORDER BY 3 DESC LIMIT 1;
