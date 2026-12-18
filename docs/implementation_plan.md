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

```text
databricks_ai_platform/
├── AGENTS.md                            # Persistent AI assistant context & architectural rules
├── pyproject.toml                       # Shared Python library + lightweight `ai-platform` CLI
├── README.md                            # Architecture, OIDC setup, Terraform & DAB runbooks
├── Makefile                             # lint, test, tf-validate, dab-validate, doctor
├── .env.example
├── .gitignore
├── docs/
│   └── implementation_plan.md           # Approved platform blueprint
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
│   ├── ml_reference/                    # Phase 2: DataOps + Classical ML MVP
│   ├── genai_rag_reference/             # Phase 3: GenAIOps RAG MVP (AI Search + MLflow Tracing/Prompts)
│   └── promotion_and_serving/           # Phase 4: Immutable Promotion, Serving, Health Check & Rollback
│
├── src/ai_platform/                     # Lean, tested Python package
├── sql/                                 # Native Databricks SQL assets (FinOps & append-only audit DDL)
├── templates/                           # Native DAB Templates (`databricks bundle init`)
├── .github/workflows/                   # Independent Infra & Bundle CI/CD pipelines
└── tests/                               # Unit & integration test suites
```

---

## Resequenced Implementation Phases

### Phase 1: Foundation (Repo, Config, Identity, Minimal Terraform & First DAB Job)
- Create `databricks_ai_platform/` with `pyproject.toml`, `Makefile`, `src/ai_platform/config.py`, and CI baseline.
- Implement minimal, modular **Terraform** in `infra/terraform/` with isolated `azurerm` remote state (`dev.tfstate`, `staging.tfstate`, `prod.tfstate`), separate `dev`/`staging`/`prod` workspaces sharing a UC metastore, networking (VNet injection, Private Link, egress controls), environment-scoped Entra ID SPNs (OIDC), Key Vault secret scopes, and baseline cluster policies.
- Implement `bundles/foundation_smoke/` and independent GitHub Actions workflows (`infra-terraform.yml`, `ci-bundles.yml`).

### Phase 2: DataOps & MLOps MVP (Classical ML Reference Workload)
- Implement `src/ai_platform/data/` (`delta_ops.py` with Delta snapshot version capture, `quality.py` assertions) and `src/ai_platform/ml/` (`features.py`, `train.py`).
- Implement `bundles/ml_reference/` (`databricks.yml`, jobs, and thin collaborative notebooks).

### Phase 3: GenAIOps MVP (RAG Reference Workload with AI Search & Native MLflow)
- Implement `src/ai_platform/genai/` (`pii.py` upstream PII redaction, `chunking.py` deterministic chunking with Delta CDF, `rag_model.py` using native MLflow Prompt Registry & MLflow Tracing, and `evaluation.py` 4-dimension RAG gate).
- Implement `bundles/genai_rag_reference/`.

### Phase 4: Governance, Security, Promotion/Rollback & FinOps
- Cross-catalog immutable promotion via `MlflowClient.copy_model_version()` (`ai_staging` → `ai_prod`) with health checks and automated rollback (`src/ai_platform/governance/promotion.py`, `bundles/promotion_and_serving/`).
- Storage-enforced immutable audit trail with `TBLPROPERTIES ('delta.appendOnly' = 'true')` (`sql/governance/promotion_audit_ddl.sql`).
- Centralized **Databricks AI Gateway** guardrails, rate limits, fallback routing, and payload logging (`bundles/promotion_and_serving/resources/serving_endpoints.yml`).
- Native FinOps SQL over `system.billing.usage` and `system.billing.list_prices` (`sql/finops/`).

### Phase 5: Developer Experience (Native DAB Templates & Lightweight CLI)
- Native DAB templates (`templates/ml-workload/`, `templates/genai-rag-workload/`) compatible with `databricks bundle init`.
- Lightweight `ai-platform` CLI strictly limited to `validate` and `doctor`.

### Phase 6: Advanced Capabilities (Deferred — Post-MVP Roadmap)
- GPU-backed LLM fine-tuning (LoRA / Foundation Model Training) with dataset lineage.
- Multi-agent orchestration and tool-calling evaluation frameworks.
- Automated drift-triggered retraining pipelines.
