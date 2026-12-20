# Multi-Repository & Branching Strategy

This document defines the recommended Git branching, release, and promotion strategy for `databricks_ai_platform`—both for the current MVP and as the platform scales into the target 6-repository enterprise topology.

---

## Core Principles

1. **Trunk-Based Development (`main` + short-lived PRs):** No long-lived `dev`, `staging`, or `prod` branches. Long-lived environment branches cause merge drift, broken Terraform diffs, and inconsistent promotion artifacts.
2. **Environments Live in CI/CD, Not Git:** Promote across `dev` → `staging` → `prod` using **GitHub Environments** (with OIDC credentials, required reviewers, and environment-specific variables/tfvars).
3. **Immutable Releases via SemVer Tags:** Shared libraries, CI templates, and governed data contracts are versioned with immutable Git tags (`vX.Y.Z`).
4. **Hotfix Branches Only On Demand:** Never maintain permanent `release/*` branches. Create `release/vX.Y` from a production tag only when `prod` needs an urgent patch while `main` has unreleased work.

---

## Branch Flow

```mermaid
flowchart LR
    FEAT["Short-lived branch\nfeat/* | fix/*"] -->|PR + CI checks| MAIN["main (Protected)"]
    MAIN -->|Auto| DEV["dev\n(GitHub Environment)"]
    MAIN -->|Tag vX.Y.Z / Auto| STG["staging\n(GitHub Environment + Gate)"]
    STG -->|Manual Approval| PROD["prod\n(GitHub Environment)"]
    PROD -.->|Urgent patch only| HF["release/vX.Y\n(cherry-pick to main)"]
```

### Branch Protection Rules (All Repositories)
- Protect `main` against direct pushes and force pushes.
- Require Pull Request review (1+ reviewer; Data Steward / Governance approval for `canonical` and `mdm` breaking schema changes).
- Require passing CI status checks before merge (`ruff`, `pytest`, `ai-platform validate`, `terraform fmt`/`validate`, `databricks bundle validate --strict`).
- Prefer **squash merge** for clean, linear history.

---

## Target Enterprise Multi-Repository Strategy

| Repository (Canonical) | Blueprint §9 Cross-Reference | Owner | Scope | Branching Strategy | Promotion / Release |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`data-platform-infra`** | `dbx-platform-foundation` *(+ FinOps SQL)* | Platform Engineering | Terraform modules, Azure Landing Zone, Databricks workspaces, networking/Private Endpoints, Unity Catalog | Trunk-based (`main` + PR) | `main` → `dev` (auto) → `staging` (approval) → `prod` (approval) via `environments/{env}.tfvars` |
| **`data-platform-framework`** | `dbx-data-ai-toolkit` | Platform Engineering | Shared Python libraries (ingestion, data quality, logging, Service Bus / MDM connectors) | Trunk-based (`main`) + **SemVer tags** (`v1.2.0`) | Release tag builds & publishes versioned wheel; consumers pin `>=X.Y,<X+1` |
| **`data-platform-ci-templates`** | `dbx-engineering-standards` + `dbx-devsecops` | Platform / DevSecOps | Reusable GitHub Actions workflows, composite actions, security checks, standard DAB templates | Trunk-based (`main`) + **immutable tags** (`v1.2.0`) + floating major (`v1`) | Callers reference `@v1` or pinned SHA / `@v1.2.0` |
| **`data-core-canonical`** | Shared core domain repo | Platform Eng. + Data Governance | Transverse ingestion (Landing → Bronze) & Canonical enterprise model (`Client`, `Contrat`, `Produit`, `Tiers`) | Trunk-based (`main`) + **SemVer tags** (on-demand `release/vX.Y` for hotfixes) | `main` → `dev` → tag → `staging` (contract tests) → approval → `prod` |
| **`data-core-mdm`** | Shared core domain repo | MDM Team / Data Stewards | Match & merge reconciliation, Golden Records, reference tables, MDM events to Azure Service Bus | Trunk-based (`main`) + **SemVer tags** (on-demand `release/vX.Y` for hotfixes) | Same as Canonical + Data Steward approval gate on `prod` |
| **`data-domain-<domain>`** | Domain-owned workload repos | Domain Data Team | Consumes `silver_<env>` & `mdm_<env>`, Lakeflow SDP/Spark pipelines, star schemas, Data Products, Lakebase, domain `databricks.yml` | Pure trunk-based (`main` + short-lived PRs) | PR checks → `main` → `dev` → `staging` → approval → `prod` (continuous per domain) |

> **Blueprint alignment note:** The `dbx-aiops` and `dbx-finops` repos mentioned in [Databricks_Data_AI_Engineering_Framework_Updated_Blueprint.docx](Databricks_Data_AI_Engineering_Framework_Updated_Blueprint.docx) (§9) are **deferred P2/P3 split candidates**. Until then, keep FinOps SQL in `data-platform-infra` (`sql/finops/`) and treat `data-platform-*` / `data-core-*` / `data-domain-<domain>` as the single canonical repository taxonomy.

---

## MVP Pragmatism (Current Phase)

While the team is small (1–3 developers) during MVP, keep the repository unified (or split at most into **2 repos**: `data-platform-infra` + workloads) while preserving clean directory boundaries (`infra/terraform/`, `src/ai_platform/`, `bundles/`, `sql/`, `templates/`).

- **Current repo alignment:** All GitHub Actions workflows (`infra-terraform.yml`, `ci-bundles.yml`, `cd-staging.yml`) trigger on `main`, and production promotion (`cd-prod-promote.yml`) runs via `workflow_dispatch` with manual GitHub Environment approval.
- **When to split:** Extract `data-core-mdm` and `data-domain-<domain>` first once dedicated teams onboard; publish `ai_platform` as a versioned wheel at that point.
