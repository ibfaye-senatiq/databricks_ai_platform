-- Native FinOps Cost Attribution Query using Databricks System Tables
-- Aggregates DBU consumption and estimated USD cost by mandatory Cluster Policy tags.

SELECT
  DATE_TRUNC('day', u.usage_date)                          AS usage_day,
  COALESCE(u.custom_tags['environment'], 'UNTAGGED')       AS environment,
  COALESCE(u.custom_tags['domain'], 'platform')            AS domain,
  COALESCE(u.custom_tags['cost_center'], 'UNTAGGED')       AS cost_center,
  COALESCE(u.custom_tags['workload'], 'UNTAGGED')          AS workload,
  COALESCE(u.custom_tags['owner'], 'UNTAGGED')             AS owner,
  u.sku_name,
  ROUND(SUM(u.usage_quantity), 2)                          AS total_dbus,
  ROUND(SUM(u.usage_quantity * lp.pricing.default), 2)     AS estimated_cost_usd
FROM system.billing.usage AS u
LEFT JOIN system.billing.list_prices AS lp
  ON u.sku_name = lp.sku_name
  AND u.cloud = lp.cloud
  AND u.usage_end_time >= lp.price_start_time
  AND (lp.price_end_time IS NULL OR u.usage_end_time < lp.price_end_time)
WHERE u.usage_date >= CURRENT_DATE() - INTERVAL 30 DAYS
GROUP BY ALL
ORDER BY usage_day DESC, estimated_cost_usd DESC;
