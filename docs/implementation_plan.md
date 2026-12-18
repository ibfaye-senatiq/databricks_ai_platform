# Databricks AI Engineering Platform (`databricks_ai_platform`) — Implementation Plan

## Goal Description

Design and build a lean, production-focused **Databricks AI Engineering Platform** on **Azure Databricks** unifying **DataOps, MLOps, and GenAIOps** with enterprise security, governance, and strict separation of infrastructure and workload lifecycles.

### Core Architectural Principles
1. **Strict Single-Owner Boundary**:
   - **Terraform (`infra/terraform/`)** owns Azure infrastructure, networking (VNet injection, Private Link, egress), separate workspaces (`dev`, `staging`, `prod`), Unity Catalog metastore/catalogs/storage credentials, role-separated Entra ID Service Principals, Key Vault secret scopes, and Cluster Policies.
   - **Declarative Automation Bundles (`bundles/`)** own workload jobs, pipelines, ML/GenAI models, AI Search indexes, Model Serving endpoints, and promotion workflows.
   - *No Databricks Git Folders or Git credentials in Terraform.*
   - `infra/terraform/` and `bundles/` evolve on independent release cadences and CI/CD pipelines.
2. **Multi-Workspace Isolation with Shared Unity Catalog & Cross-Catalog Promotion**:
   - Separate Azure Databricks workspaces for `dev`, `staging`, and `prod` attached to a shared Unity Catalog metastore, each bound to its own catalog (`ai_dev`, `ai_staging`, `ai_prod`).
   - Immutable model artifacts are trained once in `dev`/`staging` and **promoted across catalogs** via `MlflowClient.copy_model_version()` (`ai_staging` → `ai_prod`). Production serving endpoints **only** read `@champion` from `ai_prod`—never directly from `ai_dev` or `ai_staging`.
3. **Native Platform Capabilities First**:
   - Use native **MLflow Tracing**, **MLflow Prompt Registry**, **Databricks AI Search**, **Databricks AI Gateway**, **Databricks System Tables** (`system.billing.usage`), and **DAB Templates** (`databricks bundle init`) rather than custom Python wrappers.
4. **Enterprise Security & Auditability**:
   - VNet injection, Azure Private Link, controlled egress, role-separated OIDC Service Principals, centralized AI Gateway guardrails, upstream PII redaction prior to indexing, and an immutable promotion audit log.

---

## High-Level Architecture

```mermaid
flowchart LR
    subgraph Identity["Entra ID & OIDC (Scoped per {env}: dev | staging | prod)"]
        SPN_INFRA["spn-infra-deploy-{env}"]
        SPN_APP["spn-app-deploy-{env}"]
        SPN_TRAIN["spn-training-runtime-{env}"]
        SPN_SERVE["spn-serving-runtime-{env}"]
    end

    subgraph Infra["Terraform (infra/terraform) — Independent Cadence"]
        NET["VNet Injection + Private Link + Egress Control"]
        WS["Workspaces: dev | staging | prod"]
        UC["Shared UC Metastore, Catalogs & Storage Creds"]
        POL["Cluster Policies (Mandatory FinOps Tags)"]
    end

    subgraph Bundles["Declarative Automation Bundles (bundles/) — Independent Cadence"]
        ML_B["MLOps Bundle (DataOps -> Train -> Eval)"]
        GENAI_B["GenAIOps Bundle (PII Redact -> Chunk -> AI Search -> RAG)"]
        PROMO_B["Promotion Bundle (@champion -> Serving -> Health -> Rollback)"]
    end

    subgraph Platform["Native Databricks Capabilities"]
        MLF["MLflow Tracking, Tracing, Prompt & UC Model Registry"]
        AIGW["Databricks AI Gateway (Guardrails, Rate Limits, Fallback, Logging)"]
        FIN["System Tables (system.billing.usage)"]
        AUD["Immutable Promotion Audit Table (Delta)"]
    end

    SPN_INFRA --> Infra
    SPN_APP --> Bundles
    SPN_TRAIN --> ML_B & GENAI_B
    SPN_SERVE --> PROMO_B
    ML_B & GENAI_B --> MLF
    PROMO_B --> AIGW & AUD
    POL --> FIN
```

---

## Ownership Matrix (Single-Owner Rule)

| Layer / Resource | Owner | Cadence |
| :--- | :--- | :--- |
| Azure VNet, Subnets, NSGs, Private Link, Egress (Firewall/UDR) | **Terraform** (`infra/terraform/`) | Platform / Infra |
| Azure Databricks Workspaces (`dev`, `staging`, `prod`) | **Terraform** | Platform / Infra |
| UC Metastore, Catalogs, Schemas, External Locations, Storage Credentials | **Terraform** | Platform / Infra |
| Entra ID Service Principals (role assignments) & Key Vault Secret Scopes | **Terraform** | Platform / Infra |
| Cluster Policies (security guardrails + mandatory FinOps cost tags) | **Terraform** | Platform / Infra |
| ML & GenAI Jobs, Pipelines, Notebooks, Wheels | **DABs** (`bundles/`) | Workload / App |
| AI Search Indexes & Model Serving Endpoints | **DABs** | Workload / App |
| Promotion, Health Check, and Rollback Workflows | **DABs** | Workload / App |
| Git Integration / Repos | **Developer / GitHub Actions** | Out of Terraform |

---

## Role- and Environment-Scoped Identity Model (Entra ID + OIDC)

Terraform provisions **environment-scoped** Service Principals for each `{env}` ∈ `{dev, staging, prod}` (12 SPNs total) so a compromised `dev` job or pipeline cannot pivot into `staging` or `prod`:

| Service Principal Pattern | Scope (`{env}` = `dev` \| `staging` \| `prod`) | Used By |
| :--- | :--- | :--- |
| `spn-infra-deploy-{env}` | Single-env Azure RG/VNet + `{env}` Databricks workspace admin | GitHub Actions (`infra-terraform.yml`) via OIDC |
| `spn-app-deploy-{env}` | DAB deploy permissions strictly in `{env}` workspace (for `prod`, also holds read-only source access on `ai_staging` to execute `copy_model_version()` into `ai_prod`) | GitHub Actions (`cd-staging.yml`, `cd-prod-promote.yml`) via OIDC |
| `spn-training-runtime-{env}` | Read `{env}` Bronze/Silver/Gold; write MLflow runs, traces & candidate models in `ai_{env}` | DAB Training & Evaluation Jobs (`run_as`) |
| `spn-serving-runtime-{env}` | Read-only `@champion` model artifacts strictly in `ai_{env}` & `{env}` AI Search; write `{env}` inference logs | Model Serving & AI Gateway in `{env}` |

---

## Proposed Repository Structure (`databricks_ai_platform/`)

> Note: We will build inside `databricks_ai_platform/` (and remove/replace the empty `databricks_aiops/` folder).

```text
databricks_ai_platform/
├── pyproject.toml                       # Shared Python library + lightweight `ai-platform` CLI
├── README.md                            # Architecture, OIDC setup, Terraform & DAB runbooks
├── Makefile                             # lint, test, tf-validate, dab-validate, doctor
├── .env.example
├── .gitignore
│
├── infra/                               # OWNED BY TERRAFORM (independent release cadence)
│   └── terraform/
│       ├── main.tf
│       ├── variables.tf
│       ├── outputs.tf
│       ├── providers.tf                 # azurerm + databricks providers & azurerm remote state backend
│       ├── modules/
│       │   ├── networking/              # VNet injection, subnets, Private Link, egress UDR/FW
│       │   ├── workspace/               # Azure Databricks workspace (No Public IP / SCC)
│       │   ├── unity_catalog/           # Shared metastore assignment, catalogs, storage creds, grants
│       │   ├── identity_security/       # Env-scoped Entra ID SPNs (4 roles x env) & Key Vault secret scopes
│       │   └── cluster_policies/        # Security + mandatory FinOps tags (cost_center, env, owner, workload)
│       └── environments/
│           ├── backend-dev.hcl          # Remote state key: dev.tfstate
│           ├── backend-staging.hcl      # Remote state key: staging.tfstate
│           ├── backend-prod.hcl         # Remote state key: prod.tfstate
│           ├── dev.tfvars
│           ├── staging.tfvars
│           └── prod.tfvars
│
├── bundles/                             # OWNED BY DABs (independent release cadence)
│   ├── foundation_smoke/                # Phase 1: Minimal working DAB smoke job
│   │   ├── databricks.yml
│   │   └── resources/smoke_job.yml
│   ├── ml_reference/                    # Phase 2: DataOps + Classical ML MVP
│   │   ├── databricks.yml
│   │   ├── resources/
│   │   │   ├── ml_training_job.yml
│   │   │   └── ml_batch_inference_job.yml
│   │   └── notebooks/
│   │       ├── 01_medallion_etl.py
│   │       ├── 02_train_and_register.py
│   │       └── 03_batch_inference.py
│   ├── genai_rag_reference/             # Phase 3: GenAIOps RAG MVP (AI Search + MLflow Tracing/Prompts)
│   │   ├── databricks.yml
│   │   ├── resources/
│   │   │   ├── rag_ingestion_job.yml
│   │   │   └── rag_eval_and_register_job.yml
│   │   └── notebooks/
│   │       ├── 01_pii_redact_and_chunk.py
│   │       ├── 02_ai_search_sync.py
│   │       └── 03_rag_trace_and_eval.py
│   └── promotion_and_serving/           # Phase 4: Immutable Promotion, Serving, Health Check & Rollback
│       ├── databricks.yml
│       ├── resources/
│       │   ├── model_promotion_job.yml
│       │   └── serving_endpoints.yml    # Includes AI Gateway route & guardrail config
│       └── notebooks/
│           ├── 01_promote_and_verify.py
│           └── 02_rollback_champion.py
│
├── src/
│   └── ai_platform/                     # Lean, tested Python package (no redundant platform wrappers)
│       ├── __init__.py
│       ├── config.py                    # Workspace/env/UC/SPN settings (Pydantic)
│       ├── data/
│       │   ├── delta_ops.py             # Medallion Delta ops, CDF, snapshot version capture
│       │   └── quality.py               # Declarative data quality assertions
│       ├── ml/
│       │   ├── features.py              # Feature engineering helpers
│       │   └── train.py                 # Training + MLflow UC signature/artifact logging
│       ├── genai/
│       │   ├── pii.py                   # Upstream PII detection & redaction prior to chunking
│       │   ├── chunking.py              # Deterministic document chunking for AI Search
│       │   ├── rag_model.py             # MLflow PyFunc RAG using native MLflow Tracing & Prompt Registry
│       │   └── evaluation.py            # 4-dimension RAG eval (retrieval, faithfulness/relevance, safety, latency/cost)
│       ├── governance/
│       │   ├── promotion.py             # Immutable artifact promotion (@champion), health check & rollback
│       │   └── audit.py                 # Immutable Delta audit trail (Delta version, Git SHA, prompt/model, eval, approval)
│       └── cli/                         # Phase 5: Lightweight `ai-platform` CLI
│           └── main.py                  # Strictly `validate` and `doctor` (policy/readiness checks)
│
├── sql/                                 # Native Databricks SQL assets (no Python wrappers)
│   ├── finops/
│   │   ├── cost_by_workload_and_tag.sql # Queries system.billing.usage & list_prices
│   │   └── untagged_compute_audit.sql   # Detects policy/tag compliance gaps
│   └── governance/
│       └── promotion_audit_ddl.sql      # Append-only Delta audit DDL (`delta.appendOnly` = 'true')
│
├── templates/                           # Phase 5: Native DAB Templates (`databricks bundle init`)
│   ├── ml-workload/
│   └── genai-rag-workload/
│
├── .github/
│   └── workflows/
│       ├── infra-terraform.yml          # Independent Terraform CI/CD (OIDC: spn-infra-deploy)
│       ├── ci-bundles.yml               # Lint (ruff), pytest, DAB validate, ai-platform validate
│       ├── cd-staging.yml               # Deploy DABs to staging workspace (OIDC: spn-app-deploy)
│       └── cd-prod-promote.yml          # Manual approval -> immutable promotion + health check/rollback
│
└── tests/
    ├── conftest.py
    ├── unit/
    │   ├── test_config.py
    │   ├── test_delta_quality.py
    │   ├── test_ml_train.py
    │   ├── test_pii_and_chunking.py
    │   ├── test_rag_evaluation.py
    │   ├── test_promotion_and_audit.py
    │   └── test_cli_validate_doctor.py
    └── integration/
        └── test_staging_smoke.py
```

---

## Resequenced Implementation Phases

### Phase 1: Foundation (Repo, Config, Identity, Minimal Terraform & First DAB Job)
- Create `databricks_ai_platform/` with `pyproject.toml`, `Makefile`, `src/ai_platform/config.py`, and CI baseline.
- Implement minimal, modular **Terraform** in `infra/terraform/` with:
  - `azurerm` remote state backend in `providers.tf` with isolated state files per environment (`dev.tfstate`, `staging.tfstate`, `prod.tfstate` via `backend-{env}.hcl`).
  - Separate `dev`, `staging`, and `prod` workspaces sharing a UC metastore (`ai_dev`, `ai_staging`, `ai_prod`).
  - Networking module (VNet injection, Private Link, egress controls), **environment-scoped** Entra ID SPNs (`spn-{role}-{env}` via OIDC), Key Vault secret scopes, and baseline cluster policies.
- Implement `bundles/foundation_smoke/` — a minimal, working **Declarative Automation Bundle (DAB)** deploying and validating a single smoke job across `dev`, `staging`, and `prod` targets.
- Set up independent GitHub Actions workflows: `infra-terraform.yml` and `ci-bundles.yml`.

### Phase 2: DataOps & MLOps MVP (Classical ML Reference Workload)
- Implement `src/ai_platform/data/` (`delta_ops.py` with Delta snapshot version capture, `quality.py` assertions).
- Implement `src/ai_platform/ml/` (`features.py`, `train.py` logging immutable model artifacts with signatures to UC Model Registry).
- Implement `bundles/ml_reference/` (`databricks.yml`, jobs, and thin collaborative notebooks for Medallion ETL, training/registration, and batch inference).
- Add unit tests for data quality and ML training/registration logic.

### Phase 3: GenAIOps MVP (RAG Reference Workload with AI Search & Native MLflow)
- Implement `src/ai_platform/genai/`:
  - `pii.py`: Upstream PII detection & redaction (emails, SSNs, phones, credit cards, extensible to Presidio/Azure AI Language) executed **prior to chunking and AI Search indexing**.
  - `chunking.py`: Deterministic chunking with Delta Change Data Feed (CDF) metadata for **Databricks AI Search** Delta Sync Index.
  - `rag_model.py`: RAG model using native **MLflow Prompt Registry** (versioned prompts) and native **MLflow Tracing** (`@mlflow.trace` spans for retrieval, prompt rendering, and generation).
  - `evaluation.py`: Multi-dimensional RAG evaluation gate split into 4 explicit dimensions:
    1. **Retrieval quality** (context precision / recall)
    2. **Generation faithfulness & relevance** (groundedness, answer relevance)
    3. **Safety** (PII leakage check, toxicity / refusal policy)
    4. **Latency & cost** (p95 latency ms, token budget)
- Implement `bundles/genai_rag_reference/` (DAB config + notebooks for PII-redacted ingestion, AI Search sync, and RAG trace/eval).

### Phase 4: Governance, Security, Promotion/Rollback & FinOps
- **Cross-Catalog Immutable Model Promotion & Rollback (`src/ai_platform/governance/promotion.py` + `bundles/promotion_and_serving/`)**:
  - Promotes already-trained immutable UC model versions across catalogs using **`MlflowClient.copy_model_version()`** (`ai_staging.<schema>.<model>` → `ai_prod.<schema>.<model>`). Production serving endpoints **strictly** read `@champion` from `ai_prod` and never directly from `ai_dev` or `ai_staging`.
  - Workflow steps: verify evaluation gate → copy immutable version into `ai_prod` via `copy_model_version()` → record current `ai_prod` `@champion` as `@previous-champion` → assign `@champion` alias to copied version → update Model Serving endpoint → execute live health/latency/schema checks → **automated rollback** to `@previous-champion` if any check fails.
- **Storage-Enforced Immutable Audit Trail (`src/ai_platform/governance/audit.py` + `sql/governance/promotion_audit_ddl.sql`)**:
  - Delta audit table explicitly configured with **`TBLPROPERTIES ('delta.appendOnly' = 'true')`** so immutability is enforced by the Delta storage engine.
  - Records: Delta table snapshot version(s), Git commit SHA, source & target model version URIs, prompt registry version, evaluation report URI & 4D scores, approver identity, timestamp, and outcome (`PROMOTED` / `ROLLED_BACK`).
- **Centralized Databricks AI Gateway (`bundles/promotion_and_serving/resources/serving_endpoints.yml`)**:
  - Configure AI Gateway guardrails (safety/PII filters), rate limits, fallback routing, and inference payload logging centrally at the serving/gateway layer.
- **FinOps (`infra/terraform/modules/cluster_policies/` + `sql/finops/`)**:
  - Enforce mandatory cost-attribution tags (`cost_center`, `environment`, `workload`, `owner`, `project`) in Terraform Cluster Policies.
  - Provide native Databricks SQL queries against `system.billing.usage` and `system.billing.list_prices` (no custom Python cost wrappers).
- Add `cd-staging.yml` and `cd-prod-promote.yml` GitHub Actions workflows.

### Phase 5: Developer Experience (Native DAB Templates & Lightweight CLI)
- Distill the validated Phase 2 & Phase 3 reference workloads into native **DAB Templates** (`templates/ml-workload/` and `templates/genai-rag-workload/`) compatible with `databricks bundle init`.
- Build the lightweight `ai-platform` CLI (`src/ai_platform/cli/main.py`) focused strictly on:
  - `ai-platform validate`: Validates DAB configs, verifies single-owner boundaries (no infra resources in bundles, no Git folders in Terraform), checks required FinOps tags and promotion audit config.
  - `ai-platform doctor`: Checks local/CI readiness (required env vars, OIDC/SPN config, CLI tool availability, UC naming conventions).

### Phase 6: Advanced Capabilities (Deferred — Post-MVP Roadmap)
- Documented architecture extension points (not built in initial MVP to keep delivery lean):
  - GPU-backed LLM fine-tuning (LoRA / Foundation Model Training) with dataset lineage.
  - Multi-agent orchestration and tool-calling evaluation frameworks.
  - Automated drift-triggered retraining pipelines.

---

## Verification Plan

### Automated Local Verification (Executed during implementation)
1. **Package & Lint**: Install `databricks_ai_platform` in editable mode; run `ruff check src bundles tests` with zero errors.
2. **Unit Tests**: Run `pytest tests/unit -v` covering:
   - Multi-workspace & role-separated SPN config validation.
   - Delta quality checks & snapshot version extraction.
   - Upstream PII redaction prior to chunking & deterministic chunk IDs.
   - 4-dimension RAG evaluation gate pass/fail logic.
   - Immutable model promotion flow, health-check failure triggering automated rollback, and immutable audit record generation.
   - `ai-platform validate` and `ai-platform doctor` CLI commands.
3. **Static Config Validation**:
   - Parse and validate all `databricks.yml`, `resources/*.yml`, and `.github/workflows/*.yml`.
   - Validate SQL syntax for `sql/finops/*.sql` and `sql/governance/*.sql`.
   - Run `terraform fmt -check` / `terraform validate` and `databricks bundle validate` if the CLIs are installed locally (and wire them into CI).

### Live Environment Verification (Post-Provisioning)
1. Configure Azure Entra ID OIDC federated credentials for the 4 role-separated Service Principals.
2. Run `terraform plan -var-file=environments/dev.tfvars` via `infra-terraform.yml`.
3. Deploy `bundles/foundation_smoke` → `ml_reference` → `genai_rag_reference` → `promotion_and_serving` into `dev` and `staging` workspaces.
