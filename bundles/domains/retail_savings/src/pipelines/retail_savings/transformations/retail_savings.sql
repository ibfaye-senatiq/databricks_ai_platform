-- Domain Lakeflow SDP Pipeline: Retail Savings & Advisory (Particuliers)
-- Demonstrates STRICT legal-entity isolation between:
--   1. Labour-Sponsored Fund (REER+ Class A Shares — 30% extra tax credits: 15% fed + 15% QC)
--   2. FlexiFonds de solidarité FTQ inc. (mutual funds & capital-protected notes — NO 30% credit)
-- Note: Sample Bronze VALUES replace Auto Loader / Lakeflow Connect sources in MVP.
-- In prod, qualify target schemas separately (reer_plus.* vs flexifonds.*) for entity RBAC.

-- =============================================================================
-- 1. REER+ (Labour-Sponsored Fund — Class A Shares)
-- =============================================================================

CREATE OR REFRESH MATERIALIZED VIEW reer_plus_contributions_bronze
COMMENT 'Raw REER+ Class A share contributions (sample Bronze data).'
AS
SELECT * FROM VALUES
  ('m-1001', '2026-12-01', 5000.0, 'PAYROLL',  true,  'locked_retirement'),
  ('m-1002', '2026-12-05', 2500.0, 'LUMP_SUM', true,  'locked_retirement'),
  ('m-1003', '2026-12-10', -100.0, 'PAYROLL',  true,  'locked_retirement'),
  ('m-1004', '2026-12-12', 4000.0, 'PAYROLL',  true,  'locked_retirement')
AS t(member_id, contribution_date, amount_cad, channel, tax_credit_eligible, liquidity_rule);

CREATE OR REFRESH MATERIALIZED VIEW reer_plus_contributions_silver (
  CONSTRAINT valid_member_id EXPECT (member_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT positive_contribution EXPECT (amount_cad > 0.0) ON VIOLATION DROP ROW,
  CONSTRAINT locked_reer_plus EXPECT (liquidity_rule = 'locked_retirement') ON VIOLATION DROP ROW
)
COMMENT 'Validated REER+ contributions enforcing Law 25 minimization & positive amounts.'
AS
SELECT
  member_id,
  CAST(contribution_date AS DATE) AS contribution_date,
  CAST(amount_cad AS DOUBLE)      AS amount_cad,
  channel,
  tax_credit_eligible,
  liquidity_rule
FROM reer_plus_contributions_bronze;

CREATE OR REFRESH MATERIALIZED VIEW reer_plus_summary_gold
COMMENT 'REER+ member summary with 15% federal + 15% Quebec labour-fund tax credits (CDF enabled).'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')
AS
SELECT
  member_id,
  COUNT(*)                          AS contribution_count,
  ROUND(SUM(amount_cad), 2)         AS total_contributed_cad,
  ROUND(SUM(amount_cad) * 0.15, 2)  AS est_federal_credit_cad,
  ROUND(SUM(amount_cad) * 0.15, 2)  AS est_quebec_credit_cad,
  ROUND(SUM(amount_cad) * 0.30, 2)  AS est_total_extra_credit_cad
FROM reer_plus_contributions_silver
WHERE tax_credit_eligible = true
GROUP BY member_id;

-- =============================================================================
-- 2. FlexiFonds de solidarité FTQ inc. (Separate Legal Entity — NO 30% Credit)
-- =============================================================================

CREATE OR REFRESH MATERIALIZED VIEW flexifonds_positions_bronze
COMMENT 'Raw FlexiFonds retail mutual fund & capital-protected note positions.'
AS
SELECT * FROM VALUES
  ('f-2001', 'FlexiFonds Prudent',    'TFSA',  12000.0, false, 'standard'),
  ('f-2002', 'FlexiFonds Equilibre',  'RRSP',  28500.0, false, 'standard'),
  ('f-2003', 'FlexiFonds Croissance', 'RRIF',  19000.0, false, 'standard'),
  ('f-2004', 'Placement securitaire', 'LIRA',  15000.0, false, 'standard')
AS t(account_id, product_name, registered_type, market_value_cad, labour_tax_credit_eligible, liquidity_rule);

CREATE OR REFRESH MATERIALIZED VIEW flexifonds_positions_silver (
  CONSTRAINT valid_account_id EXPECT (account_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT no_labour_credit_on_flexifonds EXPECT (labour_tax_credit_eligible = false) ON VIOLATION FAIL UPDATE,
  CONSTRAINT valid_registered_type EXPECT (registered_type IN ('RRSP', 'TFSA', 'RRIF', 'LIRA', 'LIF')) ON VIOLATION DROP ROW,
  CONSTRAINT positive_market_value EXPECT (market_value_cad >= 0.0) ON VIOLATION DROP ROW
)
COMMENT 'Validated FlexiFonds positions enforcing strict separation from REER+ 30% tax credit.'
AS
SELECT
  account_id,
  product_name,
  registered_type,
  CAST(market_value_cad AS DOUBLE) AS market_value_cad,
  labour_tax_credit_eligible,
  liquidity_rule
FROM flexifonds_positions_bronze;

CREATE OR REFRESH MATERIALIZED VIEW flexifonds_summary_gold
COMMENT 'FlexiFonds AUM summary by product and registered account type (CDF enabled).'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')
AS
SELECT
  product_name,
  registered_type,
  COUNT(DISTINCT account_id)      AS account_count,
  ROUND(SUM(market_value_cad), 2) AS total_aum_cad
FROM flexifonds_positions_silver
GROUP BY product_name, registered_type;
