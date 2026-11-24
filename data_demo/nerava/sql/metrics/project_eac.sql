WITH ch AS (SELECT afe_id, sum(amount_usd) AS approved_changes FROM canon.fact_afe_change WHERE status = 'approved' GROUP BY ALL),
     act AS (SELECT afe_id, sum(amount_usd) AS actual FROM canon.fact_afe_actual GROUP BY ALL),
     cm AS (SELECT afe_id, open_commitment_usd FROM canon.fact_afe_commitment QUALIFY row_number() OVER (PARTITION BY afe_id ORDER BY as_of DESC) = 1),
     e AS (SELECT afe_id, eac_usd, version FROM canon.fact_afe_eac QUALIFY row_number() OVER (PARTITION BY afe_id ORDER BY version DESC) = 1)
SELECT a.afe_id, a.afe_native, a.entity_id, a.afe_type, a.expensed, a.status, a.baseline_amount AS baseline_usd,
       coalesce(ch.approved_changes, 0) AS approved_changes_usd, a.baseline_amount + coalesce(ch.approved_changes, 0) AS approved_usd,
       coalesce(act.actual, 0) AS actual_usd, coalesce(cm.open_commitment_usd, 0) AS open_commitment_usd,
       a.baseline_amount + coalesce(ch.approved_changes, 0) - coalesce(act.actual, 0) - coalesce(cm.open_commitment_usd, 0) AS remaining_usd,
       e.eac_usd, e.version AS eac_version,
       round((coalesce(act.actual, 0) + coalesce(cm.open_commitment_usd, 0)) / nullif(a.baseline_amount + coalesce(ch.approved_changes, 0), 0), 4) AS consumption,
       (coalesce(act.actual, 0) + coalesce(cm.open_commitment_usd, 0)) >= 0.9 * (a.baseline_amount + coalesce(ch.approved_changes, 0)) AS flag_90pct,
       e.eac_usd > a.baseline_amount + coalesce(ch.approved_changes, 0) AS overrun_risk
FROM canon.dim_afe a LEFT JOIN ch USING (afe_id) LEFT JOIN act USING (afe_id) LEFT JOIN cm USING (afe_id) LEFT JOIN e USING (afe_id)
ORDER BY a.afe_native;
