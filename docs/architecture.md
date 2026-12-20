# Platform Architecture — Databricks AI Engineering Platform (`databricks_ai_platform`)

This document describes the end-to-end architecture, ownership boundaries, security model, data/ML/GenAI flows, and CI/CD pipelines of `databricks_ai_platform`.

---

## 1. High-Level Topology

```mermaid
flowchart TB
    subgraph GH["GitHub Actions (OIDC — Zero Static Secrets)"]
        TF_WF["infra-terraform.yml\n(dev: ubuntu-latest | staging/prod: self-hosted)"]
        CI_WF["ci-bundles.yml\n(ruff, pytest, ai-platform validate, live validate)"]
        CD_STG["cd-staging.yml\n(staging deploy + smoke)"]
        CD_PRD["cd-prod-promote.yml\n(manual approval + prod promote)"]
    end

    subgraph TF["Terraform (infra/terraform/) — Isolated Remote State per Env"]
        NET["Networking\nVNet Injection + NSG + Egress UDR"]
        WS["Workspaces\ndev / staging / prod"]
        ID["Identity & Security\n12 Entra ID SPNs + Key Vault"]
        UC["Unity Catalog\nShared Metastore + ai_dev / ai_staging / ai_prod"]
        POL["Cluster Policies\nFinOps Tags + Autoscaling Guardrails"]
    end

    subgraph DAB["Declarative Automation Bundles (bundles/)"]
        SMOKE["foundation_smoke\nUC & Runtime Smoke Check"]
        ML["ml_reference\nLakeflow SDP + Train + Batch Inference"]
        RAG["genai_rag_reference\nPII Redact + Chunk/CDF + AI Search + 4D Eval"]
        PROMO["promotion_and_serving\nCross-Catalog Promotion + Rollback + AI Gateway"]
    end

    TF_WF --> TF
    CI_WF --> DAB
    CD_STG --> DAB
    CD_PRD --> PROMO
    TF --> DAB
```

---

## 2. Non-Negotiable Architectural Boundaries

### Single-Owner Rule (Terraform vs. DABs)
| Concern | Owner | Path | Notes |
| :--- | :--- | :--- | :--- |
| Azure VNet, Private Link, NSGs, egress UDR | Terraform | `infra/terraform/modules/networking/` | Controlled egress via Azure Firewall IP |
| Workspaces (`dev`, `staging`, `prod`) | Terraform | `infra/terraform/modules/workspace/` | Separate workspaces per environment |
| Entra ID SPNs (12 total), OIDC, Key Vault & Secret Scopes | Terraform | `infra/terraform/modules/identity_security/` | Zero static client secrets |
| Shared UC Metastore assignment, isolated catalogs, RBAC | Terraform | `infra/terraform/modules/unity_catalog/` | `ai_dev`, `ai_staging`, `ai_prod` |
| Classic compute Cluster Policies & FinOps tags | Terraform | `infra/terraform/modules/cluster_policies/` | Enforced on classic fallback compute |
| Jobs, Lakeflow SDP pipelines, notebooks, wheels | DABs | `bundles/` | Deployed via `databricks bundle deploy` |
| AI Search index sync, Model Serving, AI Gateway config | DABs | `bundles/genai_rag_reference/`, `bundles/promotion_and_serving/` | Declarative endpoint & guardrail config |
| Cross-catalog promotion & emergency rollback | DABs | `bundles/promotion_and_serving/` | Automated health check + rollback |
| Git Folders (`databricks_repo`) & Git credentials | **Excluded** | — | Explicitly blocked by `ai-platform validate` |

### Isolated Terraform Remote State
Each environment uses its own `azurerm` backend config (`infra/terraform/environments/backend-{dev,staging,prod}.hcl`) mapping to strictly separate state files (`dev.tfstate`, `staging.tfstate`, `prod.tfstate`).

---

## 3. Identity, Networking & Isolation Model

### 12 Environment-Scoped Service Principals
Four role-scoped SPNs are provisioned per environment (`dev`, `staging`, `prod`):

| Role | Naming Convention | Auth Method | Purpose |
| :--- | :--- | :--- | :--- |
| `infra-deploy` | `spn-infra-deploy-{env}` | GitHub Actions OIDC | Runs `infra-terraform.yml` |
| `app-deploy` | `spn-app-deploy-{env}` | GitHub Actions OIDC | Runs DAB deploys & cross-catalog promotion |
| `training-runtime` | `spn-training-runtime-{env}` | Workspace SPN `run_as` | Runs DataOps, ML training, and GenAI jobs |
| `serving-runtime` | `spn-serving-runtime-{env}` | Workspace SPN `run_as` | Runs batch/online inference (`SELECT`, `EXECUTE`) |

### Hybrid Private Link Networking (Option A)
- **`dev`:** `public_network_access_enabled = true` so GitHub-hosted `ubuntu-latest` runners can iterate quickly.
- **`staging` & `prod`:** `public_network_access_enabled = false` (Private Link enforced). Workflows route to self-hosted VNet runners via repository variables `vars.STAGING_RUNNER_LABEL` and `vars.PROD_RUNNER_LABEL` (fallback `self-hosted`).
- **Secure Cluster Connectivity:** All workspaces enforce `no_public_ip = true` and route outbound traffic through an Azure Firewall UDR (`0.0.0.0/0` → `VirtualAppliance`).

### Cross-Catalog Read Grants for Promotion
Each catalog (`ai_dev`, `ai_staging`, `ai_prod`) is created with `isolation_mode = "ISOLATED"`. To allow `spn-app-deploy-prod` to call `MlflowClient.copy_model_version()` from `ai_staging` → `ai_prod` without granting write access upstream, `module.unity_catalog` accepts `downstream_promoter_spn_app_id`:
- Grants `USE_CATALOG` on the source catalog.
- Grants `USE_SCHEMA` and `EXECUTE` on the source `models` schema only.

---

## 4. DataOps Strategy: Lakeflow SDP

The platform standardizes on **Lakeflow Spark Declarative Pipelines (SDP)** (SQL-first, Serverless, Photon) rather than dbt for its greenfield MVP:
- Unifies batch/streaming Medallion ETL, data quality **Expectations** (`EXPECT ... ON VIOLATION DROP ROW` / `FAIL UPDATE`), and Delta Change Data Feed (`delta.enableChangeDataFeed = 'true'`) inside DABs (`resources.pipelines`).
- Keeps `ai_platform.data` helpers for unit testing and imperative notebook compatibility.
- If BI/analytics engineering later requires dbt, a Lakeflow `dbt_task` can be added downstream of Silver tables without modifying infrastructure.

---

## 5. CI/CD Workflows (`.github/workflows/`)

| Workflow | Trigger | Runner | Responsibility |
| :--- | :--- | :--- | :--- |
| [infra-terraform.yml](../.github/workflows/infra-terraform.yml) | PR / push to `main` on `infra/terraform/**`, manual dispatch | `validate`: `ubuntu-latest`<br>`plan-and-apply`: `ubuntu-latest` (`dev`), self-hosted (`staging`/`prod`) | `terraform fmt -check`, `validate`, **Trivy** IaC config scan (`HIGH`/`CRITICAL`), **Conftest** (`policies/terraform.rego`), isolated-state `plan` & `apply` via OIDC |
| [ci-bundles.yml](../.github/workflows/ci-bundles.yml) | PR on `src/**`, `bundles/**`, `sql/**`, `tests/**`; push to `main` | `ubuntu-latest` | `ruff check`, `pytest tests/unit`, **`pip-audit`**, `ai-platform validate` (incl. ODCS v3 contracts), **Conftest** (`policies/dab.rego` incl. `bundles/domains/`), and live `databricks bundle validate --strict -t dev` (when `secrets.DATABRICKS_DEV_HOST` is set) |
| [cd-staging.yml](../.github/workflows/cd-staging.yml) | Push to `main` or manual dispatch | `vars.STAGING_RUNNER_LABEL \|\| 'self-hosted'` | Sets up `uv`, deploys all 4 bundles to `staging`, runs `foundation_smoke_job` |
| [cd-prod-promote.yml](../.github/workflows/cd-prod-promote.yml) | Manual dispatch (`model_short_name`, `source_version`) | `vars.PROD_RUNNER_LABEL \|\| 'self-hosted'` | Manual GitHub Environment approval, sets up `uv`, deploys `promotion_and_serving` to `prod`, executes `model_promotion_job` |
