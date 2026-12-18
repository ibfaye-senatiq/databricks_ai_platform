-- FinOps Governance Check: Identifies compute usage missing mandatory Cluster Policy tags.

SELECT
  u.workspace_id,
  u.sku_name,
  u.usage_metadata.job_id                                  AS job_id,
  u.usage_metadata.cluster_id                              AS cluster_id,
  u.custom_tags,
  ROUND(SUM(u.usage_quantity), 2)                          AS untagged_dbus
FROM system.billing.usage AS u
WHERE u.usage_date >= CURRENT_DATE() - INTERVAL 7 DAYS
  AND (
    u.custom_tags['cost_center'] IS NULL
    OR u.custom_tags['environment'] IS NULL
    OR u.custom_tags['workload'] IS NULL
    OR u.custom_tags['owner'] IS NULL
    OR u.custom_tags['project'] IS NULL
  )
GROUP BY ALL
ORDER BY untagged_dbus DESC;
