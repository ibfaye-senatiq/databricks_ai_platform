-- Domain Lakeflow SDP Pipeline: Corporate Financing & Private Equity (Entreprises)
-- Schema-qualified layers: bronze.* -> silver.* -> gold.*
-- Covers direct corporate investments, regional funds, real estate, and Quebec sector verticals.

CREATE OR REFRESH MATERIALIZED VIEW bronze.corporate_investments
COMMENT 'Raw corporate financing & private equity commitments (sample Bronze data).'
AS
SELECT * FROM VALUES
  ('d-3001', 'DIRECT',     'EQUITY',          'aerospace',        'Montreal',   15000000.0, '2026-10-01'),
  ('d-3002', 'DIRECT',     'UNSECURED_LOAN',  'agri_food',        'Monteregie',  4500000.0, '2026-10-15'),
  ('d-3003', 'REGIONAL',   'VENTURE_CAPITAL', 'it_telecom',       'Capitale-N',  1200000.0, '2026-11-01'),
  ('d-3004', 'REAL_ESTATE','EQUITY',          'construction',     'Laval',      22000000.0, '2026-11-10'),
  ('d-3005', 'DIRECT',     'SUCCESSION',      'manufacturing',    'Estrie',      8000000.0, '2026-11-20'),
  ('d-3006', 'DIRECT',     'EQUITY',          'life_sciences',    'Montreal',    -500000.0, '2026-12-01'),
  ('d-3007', 'DIRECT',     'EQUITY',          'energy_env',       'Saguenay',   11000000.0, '2026-12-05')
AS t(deal_id, fund_vehicle, instrument_type, sector_vertical, region, committed_cad, commitment_date);

CREATE OR REFRESH MATERIALIZED VIEW silver.corporate_investments (
  CONSTRAINT valid_deal_id EXPECT (deal_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT positive_commitment EXPECT (committed_cad > 0.0) ON VIOLATION DROP ROW,
  CONSTRAINT valid_vehicle EXPECT (fund_vehicle IN ('DIRECT', 'REGIONAL', 'REAL_ESTATE')) ON VIOLATION DROP ROW,
  CONSTRAINT valid_sector EXPECT (
    sector_vertical IN (
      'aerospace', 'agri_food', 'life_sciences', 'it_telecom',
      'energy_env', 'construction', 'manufacturing', 'mining',
      'transportation', 'social_economy'
    )
  ) ON VIOLATION DROP ROW
)
COMMENT 'Validated corporate investments enforcing positive commitments and approved sector taxonomy.'
AS
SELECT
  deal_id,
  fund_vehicle,
  instrument_type,
  sector_vertical,
  region,
  CAST(committed_cad AS DOUBLE)   AS committed_cad,
  CAST(commitment_date AS DATE)   AS commitment_date
FROM bronze.corporate_investments;

CREATE OR REFRESH MATERIALIZED VIEW gold.corporate_exposure_by_sector
COMMENT 'Gold corporate exposure aggregated by Quebec sector vertical (CDF enabled).'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')
AS
SELECT
  sector_vertical,
  COUNT(DISTINCT deal_id)      AS deal_count,
  ROUND(SUM(committed_cad), 2) AS total_committed_cad
FROM silver.corporate_investments
GROUP BY sector_vertical;

CREATE OR REFRESH MATERIALIZED VIEW gold.corporate_exposure_by_vehicle
COMMENT 'Gold corporate exposure aggregated by investment vehicle and instrument (CDF enabled).'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')
AS
SELECT
  fund_vehicle,
  instrument_type,
  COUNT(DISTINCT deal_id)      AS deal_count,
  ROUND(SUM(committed_cad), 2) AS total_committed_cad
FROM silver.corporate_investments
GROUP BY fund_vehicle, instrument_type;
