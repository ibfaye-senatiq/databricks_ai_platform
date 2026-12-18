-- Lakeflow Spark Declarative Pipeline (SDP): Medallion Churn Features
-- SQL-first declarative alternative to dbt and imperative notebooks.
-- Enforces data quality via native Expectations and enables Delta CDF on Gold.

CREATE OR REFRESH MATERIALIZED VIEW bronze_customer_events_sdp
COMMENT 'Raw Bronze customer churn events ingested for the reference SDP pipeline.'
AS
SELECT * FROM VALUES
  ('c-001', 24, 120.0, 1, 0),
  ('c-002',  3,  45.0, 5, 1),
  ('c-003', 18,  95.0, 0, 0),
  ('c-004',  2,  30.0, 4, 1)
AS t(customer_id, tenure_months, monthly_spend, support_tickets_90d, churned);

CREATE OR REFRESH MATERIALIZED VIEW silver_customer_events_sdp (
  CONSTRAINT valid_customer_id EXPECT (customer_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT valid_tenure EXPECT (tenure_months >= 0 AND tenure_months <= 600) ON VIOLATION DROP ROW,
  CONSTRAINT valid_monthly_spend EXPECT (monthly_spend >= 0.0 AND monthly_spend <= 100000.0) ON VIOLATION DROP ROW
)
COMMENT 'Validated Silver customer events with native SDP data quality expectations.'
AS
SELECT
  customer_id,
  CAST(tenure_months AS INT)         AS tenure_months,
  CAST(monthly_spend AS DOUBLE)      AS monthly_spend,
  CAST(support_tickets_90d AS INT)   AS support_tickets_90d,
  CAST(churned AS INT)               AS churned
FROM bronze_customer_events_sdp;

CREATE OR REFRESH MATERIALIZED VIEW customer_churn_features_sdp
COMMENT 'Gold ML feature table produced by Lakeflow SDP with Delta CDF enabled.'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')
AS
SELECT
  customer_id,
  tenure_months,
  monthly_spend,
  support_tickets_90d,
  ROUND(monthly_spend / GREATEST(tenure_months, 1), 4) AS spend_per_month_ratio,
  churned
FROM silver_customer_events_sdp;
