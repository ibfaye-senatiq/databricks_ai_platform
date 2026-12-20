# Infrastructure, Bundles, SQL & Templates Reference

This document details every Terraform module, Declarative Automation Bundle (DAB), SQL governance/FinOps asset, and starter template in `databricks_ai_platform`.

---

## 1. Terraform Infrastructure (`infra/terraform/`)

**Root files:** `providers.tf`, `variables.tf`, `main.tf`, `outputs.tf`, `.terraform.lock.hcl`.
- Requires Terraform `>= 1.7.0`, `azurerm ~> 4.0`, `azuread ~> 3.0`, and `databricks/databricks ~> 1.58`.
- Variable validations reject placeholder UUIDs (`00000000-...`) on `databricks_account_id` and `uc_metastore_id`, and placeholder `github_org_repo` values at `plan` time.
- Environment configs live in `infra/terraform/environments/`:
  - `backend-{dev,staging,prod}.hcl` — isolated `azurerm` remote state (`dev.tfstate`, `staging.tfstate`, `prod.tfstate`).
  - `{dev,staging,prod}.tfvars` — non-overlapping CIDRs (`10.10.0.0/16`, `10.20.0.0/16`, `10.30.0.0/16`) and Option A networking flag (`public_network_access_enabled = true` in `dev`, `false` in `staging`/`prod`).

| Module | Resources Provisioned | Key Outputs |
| :--- | :--- | :--- |
| `modules/networking` | VNet, Databricks NSG, egress Route Table (`0.0.0.0/0` → Azure Firewall UDR), delegated host/container subnets, Private Link subnet, NSG & route table associations | `vnet_id`, subnet names/IDs, NSG association IDs |
| `modules/workspace` | Premium Azure Databricks workspace (`no_public_ip = true`, configurable `public_network_access_enabled`), Private Link endpoint (`databricks_ui_api`), Unity Catalog Access Connector (SystemAssigned MI) | `workspace_id`, `workspace_numeric_id`, `workspace_url`, `access_connector_id` |
| `modules/identity_security` | 4 role-scoped Entra ID apps/SPNs per env, GitHub Actions OIDC federated credentials (`infra-deploy`, `app-deploy`), workspace SPN registration, Azure Key Vault (`rbac_authorization_enabled = true`, purge protection + 90-day soft delete in `prod`; disabled + 7-day in non-prod), Databricks secret scope | `spn_application_ids`, `key_vault_id` |
| `modules/unity_catalog` | UC metastore assignment, storage credential, external location (`abfss://{catalog}@{storage}.dfs.core.windows.net/`), `ISOLATED` catalog (`ai_{env}`), 6 schemas (`bronze`, `silver`, `gold`, `models`, `genai`, `governance`), least-privilege grants, optional read-only cross-catalog grant for `downstream_promoter_spn_app_id` | `catalog_name` |
| `modules/cluster_policies` | FinOps-enforcing `databricks_cluster_policy` (`aiplat-job-compute-{env}`): fixes `environment` & `project`, enforces **regex** format on `cost_center` (`^cc-[a-z0-9-]+$`) and `owner` (`^[a-z0-9-]+$`) with workspace defaults for multi-domain support, allowlists `workload`, enforces `PHOTON`, `SINGLE_USER`, auto-termination, Spot (non-prod) / On-Demand (prod), and max workers (`4` non-prod / `16` prod) | `policy_ids` |

> **Pre-Provisioning Note:** The ADLS Gen2 storage account and container referenced by `var.storage_account_name` must exist with `Storage Blob Data Contributor` granted to the Access Connector principal before applying `module.unity_catalog`.

---

## 2. Declarative Automation Bundles (`bundles/`)

Every bundle supports 4 targets:
- **`free`** (`catalog: workspace`, no SPN `run_as`) — for Databricks Free Edition testing.
- **`dev`** (`catalog: ai_dev`, `mode: development`, default target).
- **`staging`** (`catalog: ai_staging`, `mode: production`, SPN `run_as`).
- **`prod`** (`catalog: ai_prod`, `mode: production`, SPN `run_as`).

Host URLs are always supplied via `DATABRICKS_HOST` (or CLI `--profile`), never interpolated into `workspace.host`. All serverless job tasks use `environment_version: "4"`.

### `bundles/foundation_smoke/`
- **`foundation_smoke_job`** (`resources/smoke_job.yml`): Runs `notebooks/smoke_check.py` to verify Unity Catalog access (`USE CATALOG` + `SHOW SCHEMAS`) and runtime connectivity.

### `bundles/ml_reference/`
Builds and uploads the `ai_platform` wheel artifact (`artifacts.ai_platform`).
- **`ml_medallion_pipeline`** (`resources/ml_medallion_pipeline.pipeline.yml`): Native **Lakeflow SDP** pipeline (Serverless + Photon + triggered) executing `src/pipelines/churn_medallion/transformations/churn_medallion.sql`:
  - `bronze_customer_events_sdp` → `silver_customer_events_sdp` (Expectations: `FAIL UPDATE` on null `customer_id`, `DROP ROW` on out-of-range tenure/spend) → `customer_churn_features_sdp` (with `delta.enableChangeDataFeed = 'true'`).
- **`ml_training_job`** (`resources/ml_training_job.yml`): Two-task workflow:
  1. `medallion_etl` (`notebooks/01_medallion_etl.py`): Runs `validate_records`, computes features, writes `{catalog}.gold.customer_churn_features`.
  2. `train_and_register` (`notebooks/02_train_and_register.py`): Trains `LogisticRegression`, logs metrics and Delta/Git lineage to MLflow, registers `{catalog}.models.customer_churn_classifier` `@candidate`.
- **`ml_batch_inference_job`** (`resources/ml_batch_inference_job.yml`): Paused daily cron (`0 0 2 * * ?`) running `notebooks/03_batch_inference.py` strictly against `models:/{catalog}.models.customer_churn_classifier@champion`.

### `bundles/genai_rag_reference/`
Builds and uploads the `ai_platform` wheel artifact (`artifacts.ai_platform`).
- **`genai_rag_ingestion_job`** (`resources/rag_ingestion_job.yml`):
  1. `pii_redact_and_chunk` (`notebooks/01_pii_redact_and_chunk.py`): Redacts PII upstream, chunks deterministically, writes `{catalog}.genai.knowledge_chunks` with Delta CDF enabled.
  2. `sync_ai_search_index` (`notebooks/02_ai_search_sync.py`): Creates or syncs the **Databricks AI Search** Delta Sync Index (`{catalog}.genai.knowledge_chunks_ai_search_idx`) using `databricks-gte-large-en`.
- **`genai_rag_eval_job`** (`resources/rag_eval_and_register_job.yml`): Installs `mlflow>=3.1.0` alongside the wheel, runs `notebooks/03_rag_trace_and_eval.py` to register `{catalog}.genai.enterprise_rag_prompt` in MLflow Prompt Registry, evaluate the 4-dimension RAG gate, and log lineage tags.

### `bundles/promotion_and_serving/`
Builds and uploads the `ai_platform` wheel artifact (`artifacts.ai_platform`).
- **`model_promotion_job`** (`resources/model_promotion_job.yml`): Runs `notebooks/01_promote_and_verify.py`:
  1. Idempotently creates `{target_catalog}.governance.model_promotions` (`delta.appendOnly = true`).
  2. Resolves `delta_table`, `delta_snapshot_version`, `git_commit_sha`, and MLflow metrics dynamically from the source UC model version.
  3. Promotes via `promote_model_cross_catalog()`, updates serving, checks `READY`, sends a live scoring probe via `w.serving_endpoints.query()`, and automatically rolls back on failure.
- **`model_rollback_job`** (`resources/model_promotion_job.yml`): Emergency manual rollback (`notebooks/02_rollback_champion.py`) restoring `@champion` and the serving endpoint to `@previous-champion`.
- **`genai_rag_gateway_endpoint`** (`resources/serving_endpoints.yml`): Configures **Databricks AI Gateway** with:
  - Primary external entity: Azure OpenAI `gpt-4o` (secrets from Key Vault scope `kv-aiplat-{env}`).
  - Secondary fallback entity: `databricks-meta-llama-3-3-70b-instruct` (`0%` traffic, enabling real failover with `fallback_config.enabled: true`).
  - Guardrails: input safety + PII `BLOCK`, output safety + PII `MASK`.
  - Rate limit: `120` calls/minute per endpoint.
  - Usage tracking & inference payload table in `{catalog}.governance.ai_gateway_payloads`.

### `bundles/domains/` & `contracts/`
- Domain bundles (`retail_savings`, `corporate_financing`, `asset_management`, `governance_compliance`) follow the same trunk-based PR model with ownership gated by `.github/CODEOWNERS`.
- All `contracts/*.odcs.yaml` files are validated for ODCS v3 completeness (owner, `costCenter`, `servers`, `schema`, `slaProperties`, `tags`) by `ai-platform validate`.

---

## 3. Native SQL Assets (`sql/`)

| File | Purpose |
| :--- | :--- |
| [sql/governance/promotion_audit_ddl.sql](../sql/governance/promotion_audit_ddl.sql) | DDL for `${catalog}.governance.model_promotions` with `'delta.appendOnly' = 'true'` and `'delta.enableChangeDataFeed' = 'true'` |
| [sql/finops/cost_by_workload_and_tag.sql](../sql/finops/cost_by_workload_and_tag.sql) | Aggregates 30-day DBU consumption and estimated USD cost over `system.billing.usage` joined to `system.billing.list_prices` by mandatory FinOps tags and optional `domain` tag |
| [sql/finops/untagged_compute_audit.sql](../sql/finops/untagged_compute_audit.sql) | Flags any 7-day compute usage missing `cost_center`, `environment`, `workload`, `owner`, or `project` |

---

## 4. Native DAB Starter Templates (`templates/`)

Developers scaffold new workloads using native `databricks bundle init` (no custom CLI scaffolder):

```bash
databricks bundle init ./templates/ml-workload
databricks bundle init ./templates/genai-rag-workload
```

- `templates/ml-workload/` — Prompted `databricks_template_schema.json` + `databricks.yml.tmpl` for new classical ML bundles.
- `templates/genai-rag-workload/` — Prompted `databricks_template_schema.json` + `databricks.yml.tmpl` for new GenAI/RAG bundles.

---

## 5. Free Edition Testing Notes

When running against Databricks Free Edition (`-t free --profile <profile>`):
- Use the managed catalog `workspace` with schemas `bronze`, `silver`, `gold`, `models`, `genai`, and `governance`.
- Verified passing end-to-end: `foundation_smoke_job`, `ml_medallion_pipeline` (Lakeflow SDP), `ml_training_job`, `pii_redact_and_chunk`, and `genai_rag_eval_job`.
- `sync_ai_search_index` requires a provisioned AI Search endpoint (not available in Free Edition by default).
