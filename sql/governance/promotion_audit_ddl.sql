-- Immutable Model Promotion Audit Log (storage-enforced append-only Delta table)
-- Run per environment catalog (e.g., ai_staging, ai_prod).

CREATE TABLE IF NOT EXISTS ${catalog}.governance.model_promotions (
  audit_id                  STRING        NOT NULL,
  source_model_uri          STRING        NOT NULL,
  target_model_name         STRING        NOT NULL,
  target_model_version      STRING        NOT NULL,
  previous_champion_version STRING,
  prompt_registry_uri       STRING,
  delta_table               STRING        NOT NULL,
  delta_snapshot_version    BIGINT        NOT NULL,
  git_commit_sha            STRING        NOT NULL,
  evaluation_report_uri     STRING        NOT NULL,
  evaluation_metrics_json   STRING        NOT NULL,
  approver                  STRING        NOT NULL,
  outcome                   STRING        NOT NULL,
  rollback_reason           STRING,
  recorded_at_utc           TIMESTAMP     NOT NULL
)
USING DELTA
COMMENT 'Storage-enforced append-only audit trail for cross-catalog model promotions and rollbacks.'
TBLPROPERTIES (
  'delta.appendOnly' = 'true',
  'delta.enableChangeDataFeed' = 'true'
);
