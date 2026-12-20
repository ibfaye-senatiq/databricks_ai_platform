# AGENTS.md — Databricks AI Engineering Platform (`databricks_ai_platform`)

This file provides persistent architectural context and engineering rules for AI assistants working in this repository. For the full blueprint, see `docs/implementation_plan.md`.

## Project Overview

**Databricks AI Engineering Platform** (`databricks_ai_platform`) is an enterprise DataOps, MLOps, and GenAIOps platform built for **Azure Databricks**. Phases 1–5 are implemented and locally verified (`ruff`, `pytest`, `ai-platform validate`, `ai-platform doctor`); Phase 6 (LLM fine-tuning & multi-agent orchestration) is deferred post-MVP.

## Non-Negotiable Architectural Rules

1. **Terminology**
   - Platform name: **Databricks AI Engineering Platform** (`databricks_ai_platform`, package `ai_platform`, CLI `ai-platform`).
   - Use **Declarative Automation Bundles (DABs)** (not "Asset Bundles") and **AI Search** (not "Vector Search").

2. **Strict Single-Owner Boundary (Terraform vs. DABs)**
   - **Terraform (`infra/terraform/`)** owns: Azure networking (VNet injection, Private Link, egress Firewall/UDR), separate workspaces (`dev`, `staging`, `prod`), shared UC metastore assignment, isolated catalogs (`ai_dev`, `ai_staging`, `ai_prod`), storage credentials/external locations, environment-scoped Entra ID SPNs (OIDC), Key Vault secret scopes, and Cluster Policies.
   - **DABs (`bundles/`)** own: jobs, pipelines, notebooks, AI Search indexes, Model Serving endpoints, AI Gateway config, and promotion/rollback workflows.
   - **Never** add Databricks Git Folders (`databricks_repo`) or Git credentials (`databricks_git_credential`) to Terraform.
   - Keep `infra/terraform/` and `bundles/` on independent CI/CD cadences.

3. **Multi-Workspace, Identity & Remote State**
   - Separate workspaces per environment (`dev`, `staging`, `prod`) sharing one UC metastore.
   - **Environment-scoped Service Principals (12 SPNs total):** `spn-{infra-deploy|app-deploy|training-runtime|serving-runtime}-{dev|staging|prod}` using GitHub Actions OIDC (no static secrets).
   - **Isolated Terraform remote state** via `azurerm` backend (`infra/terraform/environments/backend-{dev,staging,prod}.hcl` → `dev.tfstate`, `staging.tfstate`, `prod.tfstate`).

4. **Immutable Cross-Catalog Model Promotion & Auditability**
   - Train once; never retrain per environment.
   - Promote across catalogs via `MlflowClient.copy_model_version()` (`ai_staging` → `ai_prod`). Direct `ai_dev` → `ai_prod` promotion is forbidden, and `prod` serving endpoints must **only** read `@champion` from `ai_prod`.
   - Promotion workflow must update `@champion`, update serving, run health checks, and **automatically roll back** to `@previous-champion` on failure.
   - Audit log table (`${catalog}.governance.model_promotions`) must enforce storage-level immutability with `TBLPROPERTIES ('delta.appendOnly' = 'true')`.

5. **Native Platform Capabilities First (No Custom Wrappers)**
   - **GenAIOps:** Upstream PII redaction prior to chunking/AI Search indexing; native **MLflow Tracing** and **MLflow Prompt Registry**; 4-dimension RAG evaluation (retrieval, generation, safety, latency/cost); centralized **Databricks AI Gateway** guardrails, rate limits, fallback routing, and payload logging.
   - **FinOps:** Mandatory tags (`cost_center`, `environment`, `workload`, `owner`, `project`) enforced via Terraform Cluster Policies + native SQL queries over `system.billing.usage` and `system.billing.list_prices`.
   - **Developer Experience:** Native DAB templates (`templates/` via `databricks bundle init`). Keep `ai-platform` CLI strictly limited to `validate` and `doctor`.

6. **Trunk-Based Branching (Never Work Directly on `main`)**
   - Always create a short-lived branch (`feat/*`, `fix/*`, or `docs/*`) off `main` **before** editing files, per `docs/branching_strategy.md`.
   - Never make edits or commits directly on `main`. Leave `main` clean and merge changes via Pull Request with required CI checks.

## Local Verification Commands

```bash
ruff check src tests bundles
pytest tests/unit -v
ai-platform validate --root .
ai-platform doctor --env dev
```

## Planned Next Steps

- **Databricks Free Edition Testing:** Add a lightweight `free` target to `bundles/*/databricks.yml` targeting the user's Databricks Free Edition workspace and default catalog (e.g., `workspace`) without SPN `run_as`, so the ML and RAG pipelines can be tested without an Azure subscription.
- **Azure Live Provisioning (when ready):** Configure Entra ID OIDC secrets in GitHub Environments and run `infra-terraform.yml` followed by `cd-staging.yml` and `cd-prod-promote.yml`.
