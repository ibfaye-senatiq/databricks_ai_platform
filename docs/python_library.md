# Python Platform Library (`src/ai_platform/`)

The `ai_platform` package (`databricks-ai-platform`, Python `>=3.10`) provides strongly typed configuration, lightweight CLI validation, reusable DataOps/MLOps/GenAIOps primitives, and immutable promotion governance. It is packaged as a wheel (`python -m uv build --wheel`) and attached to serverless DAB job environments via `dependencies: [../../../dist/*.whl]`.

---

## Module Overview

| Module | Purpose | Key Exports |
| :--- | :--- | :--- |
| `ai_platform.config` | Environment, UC namespace, SPN naming, and FinOps tag models | `Environment`, `REQUIRED_FINOPS_TAGS`, `UnityCatalogNamespace`, `IdentityConfig`, `PlatformConfig` |
| `ai_platform.cli.main` | `ai-platform` CLI (`validate` and `doctor` only) | `ValidationFinding`, `run_platform_validation`, `cli` |
| `ai_platform.data.delta_ops` | Delta table writes, CDF enablement, snapshot lineage capture | `DeltaSnapshotRef`, `get_delta_snapshot_version`, `write_medallion_table` |
| `ai_platform.data.quality` | Declarative record-level data quality gate | `QualityCheckResult`, `QualityReport`, `validate_records` |
| `ai_platform.ml.features` | Deterministic churn feature engineering | `FEATURE_COLUMNS`, `build_feature_row`, `build_feature_dataset` |
| `ai_platform.ml.train` | Metric computation & UC `@candidate` registration | `TrainingResult`, `evaluate_binary_predictions`, `register_candidate_model` |
| `ai_platform.genai.pii` | Upstream regex PII detection & redaction | `PII_PATTERNS`, `PIIRedactionResult`, `redact_pii`, `contains_pii` |
| `ai_platform.genai.chunking` | Deterministic overlapping chunking with SHA-256 IDs | `DocumentChunk`, `chunk_document` |
| `ai_platform.genai.rag_model` | Thin RAG chain with MLflow Tracing & Prompt Registry | `RAGResponse`, `EnterpriseRAGChain` |
| `ai_platform.genai.evaluation` | 4-dimension RAG evaluation gate | `RetrievalMetrics`, `GenerationMetrics`, `SafetyMetrics`, `LatencyCostMetrics`, `RAGEvaluationThresholds`, `RAGEvaluationReport`, `evaluate_rag_gate` |
| `ai_platform.governance.audit` | Append-only promotion audit record & Delta writer | `PromotionAuditRecord`, `append_audit_record` |
| `ai_platform.governance.promotion` | Cross-catalog promotion, health check & auto-rollback | `PromotionRequest`, `HealthCheckResult`, `PromotionResult`, `promote_model_cross_catalog` |

---

## 1. Configuration (`src/ai_platform/config.py`)

- **`Environment(str, Enum)`**: `DEV = "dev"`, `STAGING = "staging"`, `PROD = "prod"`.
- **`REQUIRED_FINOPS_TAGS`**: `("cost_center", "environment", "workload", "owner", "project")`.
- **`UnityCatalogNamespace`**: Resolves environment-isolated 3-part names across the 6 standard schemas (`bronze`, `silver`, `gold`, `models`, `genai`, `governance`):
  - `.table(schema, name)` → `{catalog}.{schema}.{name}`
  - `.model(name)` → `{catalog}.models.{name}`
  - `.promotion_audit_table` → `{catalog}.governance.model_promotions`
- **`IdentityConfig`**: Generates environment-scoped SPN names (`spn-{role}-{env}`) for `infra-deploy`, `app-deploy`, `training-runtime`, and `serving-runtime`.
- **`PlatformConfig(BaseSettings)`**:
  - Reads `.env` and environment variables prefixed with `AI_PLATFORM_` (plus `DATABRICKS_HOST` alias).
  - Sets `populate_by_name=True` so both `PlatformConfig(databricks_host=...)` and `DATABRICKS_HOST` are validated.
  - Rejects non-`https://` hosts via `validate_host`.
  - Exposes `.catalog_name` (`ai_{env}`), `.uc`, `.identity`, `.ai_search_endpoint`, and `.finops_tags(workload)`.

---

## 2. CLI (`src/ai_platform/cli/main.py`)

Intentionally limited to two commands (`ai-platform validate` and `ai-platform doctor`)—scaffolding is delegated to native `databricks bundle init`.

- **`ai-platform validate --root <path>`**: Calls `run_platform_validation(root)` and exits non-zero if any check fails:
  1. `single_owner_no_git_in_terraform`: Scans `infra/terraform/**/*.tf` and fails if `databricks_repo` or `databricks_git_credential` appears.
  2. `terraform_isolated_remote_state`: Verifies `backend "azurerm"` in `providers.tf` and the presence of `backend-{dev,staging,prod}.hcl`.
  3. `delta_append_only_audit_table`: Verifies `'delta.appendOnly' = 'true'` in `sql/governance/promotion_audit_ddl.sql`.
  4. `dab_yaml_and_finops_tags`: Parses every `bundles/**/*.yml` and ensures all `resources.jobs.*` define every key in `REQUIRED_FINOPS_TAGS`.
- **`ai-platform doctor --env {dev|staging|prod}`**: Prints resolved catalog, AI Search endpoint, 4 SPN names, and checks `PATH` for `python`, `ruff`, `pytest`, `terraform`, and `databricks`.

---

## 3. DataOps (`src/ai_platform/data/`)

### `delta_ops.py`
- **`DeltaSnapshotRef(table_name, version)`**: Frozen dataclass recording an immutable Delta commit version for MLflow and audit lineage.
- **`get_delta_snapshot_version(spark, table_name)`**: Queries `DESCRIBE HISTORY {table_name} LIMIT 1` and returns the latest committed `DeltaSnapshotRef`.
- **`write_medallion_table(df, table_name, *, mode="overwrite", enable_cdf=False, merge_schema=False)`**: Writes a Spark DataFrame as Delta via `saveAsTable()`, optionally enabling Change Data Feed (`delta.enableChangeDataFeed = "true"`) and schema evolution (`mergeSchema = "true"`).

### `quality.py`
- **`validate_records(records, *, dataset_name, required_columns, unique_key=None, numeric_bounds=None, min_rows=1)`**: Evaluates minimum row count, non-null required columns (including empty strings), uniqueness on `unique_key`, and inclusive numeric bounds `[low, high]`.
- Returns a **`QualityReport`** whose `.raise_for_failures()` raises a `ValueError` summarizing all failed checks.

---

## 4. MLOps (`src/ai_platform/ml/`)

### `features.py`
- **`FEATURE_COLUMNS`**: `("tenure_months", "monthly_spend", "support_tickets_90d", "spend_per_month_ratio")`.
- **`build_feature_row(raw_record)` / `build_feature_dataset(raw_records)`**: Clamps `tenure_months >= 1` to avoid division-by-zero and computes `spend_per_month_ratio = round(monthly_spend / tenure, 4)`.

### `train.py`
- **`evaluate_binary_predictions(y_true, y_pred)`**: Pure-Python computation of `accuracy`, `precision`, `recall`, and `f1` (rounded to 4 decimals).
- **`register_candidate_model(mlflow_client, *, model_uri, uc_model_name, run_id, metrics, delta_snapshot, git_commit_sha, min_f1=0.70)`**:
  1. Gates registration on `metrics["f1"] >= min_f1`.
  2. Idempotently calls `create_registered_model(uc_model_name)` if supported (ignoring `RESOURCE_ALREADY_EXISTS`), preventing first-run `RESOURCE_DOES_NOT_EXIST` errors in Unity Catalog.
  3. Calls `create_model_version(...)` tagged with `git_commit_sha`, `delta_table`, and `delta_snapshot_version`.
  4. Sets the `@candidate` alias on the new version and returns `TrainingResult`.

---

## 5. GenAIOps (`src/ai_platform/genai/`)

### `pii.py`
- Regex-based upstream detector/redactor covering `EMAIL`, `SSN`, `PHONE`, and `CREDIT_CARD`.
- **`redact_pii(text)`**: Replaces matches with `[REDACTED_<ENTITY>]` and returns `PIIRedactionResult(redacted_text, entity_counts)`.
- **`contains_pii(text)`**: Fast boolean check used in safety evaluation.

*(Note: For production unstructured enterprise documents containing names/addresses, plan to augment with Databricks native `ai_mask()` or Microsoft Presidio.)*

### `chunking.py`
- **`chunk_document(*, doc_id, text, source_uri, chunk_size=800, chunk_overlap=120, enforce_pii_redaction=True)`**:
  1. Validates `chunk_size > 0` and `0 <= chunk_overlap < chunk_size`.
  2. Runs `redact_pii(text)` **before** chunking when `enforce_pii_redaction=True`.
  3. Normalizes whitespace and splits into overlapping windows (`step = chunk_size - chunk_overlap`).
  4. Produces deterministic `chunk_id` values formatted as `{doc_id}-{idx}-{sha256[:16]}` so re-ingestion stays idempotent.

### `rag_model.py`
- **`EnterpriseRAGChain`**: Thin orchestrator delegating safety guardrails, rate limits, fallback routing, and payload logging to **Databricks AI Gateway**.
  - Instruments `retrieve` (`RETRIEVER`), `render_prompt` (`CHAIN`), `generate` (`LLM`), and `invoke` (`CHAIN`) with native `@mlflow.trace` spans (with a no-op fallback for minimal local unit tests).
  - Loads prompt templates from **MLflow Prompt Registry** via `mlflow.genai.load_prompt(prompt_uri)`.

### `evaluation.py`
- **`evaluate_rag_gate(*, retrieval, generation, safety, latency_cost, thresholds=None)`**: Evaluates 4 independent dimensions against `RAGEvaluationThresholds`:
  - **Retrieval:** `context_precision >= 0.75`, `context_recall >= 0.75`
  - **Generation:** `faithfulness >= 0.85`, `answer_relevance >= 0.80`
  - **Safety:** `pii_leakage_rate <= 0.0`, `toxicity_rate <= 0.01`
  - **Latency / Cost:** `p95_latency_ms <= 3500.0`, `avg_tokens_per_query <= 2500.0`
- Returns `RAGEvaluationReport` with `.passed`, `.dimension_pass`, `.failures`, and `.to_flat_metrics()` for direct MLflow logging.

---

## 6. Governance (`src/ai_platform/governance/`)

### `audit.py`
- **`PromotionAuditRecord`**: Immutable dataclass capturing `audit_id`, `source_model_uri`, `target_model_name`, `target_model_version`, `previous_champion_version`, `prompt_registry_uri`, `delta_table`, `delta_snapshot_version`, `git_commit_sha`, `evaluation_report_uri`, `evaluation_metrics`, `approver`, `outcome` (`"PROMOTED"` | `"ROLLED_BACK"`), `rollback_reason`, and UTC timestamp.
- **`append_audit_record(spark, audit_table, record)`**: Appends a single row to the storage-enforced append-only Delta table (`delta.appendOnly = true`).

### `promotion.py`
- **`_validate_target_catalog_isolation`**: Blocks direct `ai_dev` → `ai_prod` promotion (must pass through `ai_staging`).
- **`promote_model_cross_catalog(mlflow_client, *, request, update_serving_endpoint, health_check, audit_writer=None)`**:
  1. Validates catalog isolation.
  2. Copies the immutable artifact via `mlflow_client.copy_model_version()`.
  3. Saves any existing `@champion` in the target catalog as `@previous-champion`.
  4. Points `@champion` in the target catalog to the newly copied version.
  5. Calls `update_serving_endpoint(ep, target_model, target_version)`.
  6. Runs `health_check(ep)`.
     - On **success**: emits `PromotionAuditRecord(outcome="PROMOTED")`.
     - On **failure**: restores `@champion` and the serving endpoint to `@previous-champion` (or deletes `@champion` if none existed), and emits `PromotionAuditRecord(outcome="ROLLED_BACK", rollback_reason=...)`.
