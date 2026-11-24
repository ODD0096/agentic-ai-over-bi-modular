-- Management group view for $period: entity EBITDA, IC revenue/cost eliminated by matched pair, group EBITDA after eliminations.
-- Policy (company.yaml management_policy): only matched IC pairs are eliminated; unmatched differences stay visible.
WITH ic AS (SELECT period_id, sum(CASE WHEN partner_entity_id IS NOT NULL AND mgmt_line LIKE 'REV_%' THEN -amount_usd ELSE 0 END) AS ic_revenue,
                   sum(CASE WHEN partner_entity_id IS NOT NULL AND in_ebitda AND mgmt_line NOT LIKE 'REV_%' THEN amount_usd ELSE 0 END) AS ic_cost,
                   -sum(CASE WHEN in_ebitda THEN amount_usd ELSE 0 END) AS sum_entity_ebitda
            FROM canon.fact_gl_line WHERE period_id = $period GROUP BY ALL)
SELECT period_id, round(sum_entity_ebitda, 2) AS sum_entity_ebitda, round(ic_revenue, 2) AS ic_revenue_eliminated, round(ic_cost, 2) AS ic_cost_eliminated,
       round(sum_entity_ebitda - ic_revenue + ic_cost, 2) AS group_ebitda_after_eliminations, round(ic_revenue - ic_cost, 2) AS unmatched_ic_margin
FROM ic;
