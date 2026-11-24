-- Official (locked) plan versions and closed-period actuals are immutable: recomputed content checksum = registered checksum.
SELECT 'plan version changed' AS issue, version_id AS key, status FROM canon.reg_dataset_version WHERE locked AND NOT content_matches_register
UNION ALL
SELECT 'close version changed', close_version, period_id FROM canon.reg_close_version WHERE NOT immutable_ok
UNION ALL
SELECT 'working version labelled official', version_id, status FROM canon.reg_dataset_version WHERE NOT locked AND status IN ('approved');
