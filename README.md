# Databricks AI Engineering Platform (`databricks_ai_platform`)

An enterprise-grade **DataOps, MLOps, and GenAIOps** platform for **Azure Databricks** built on strict separation of infrastructure and workload lifecycles, native Databricks platform capabilities, and defense-in-depth governance.

## Architecture & Ownership

| Layer | Owner | Path | Release Cadence |
| :--- | :--- | :--- | :--- |
| Azure VNet Injection, Private Link, Egress UDR, Workspaces (`dev`/`staging`/`prod`), Shared UC Metastore & Catalogs, Env-Scoped Entra ID SPNs (OIDC), Key Vault Secret Scopes, FinOps Cluster Policies | **Terraform** (`azurerm` isolated remote state per env) | `infra/terraform/` | Platform / Infra (`.github/workflows/infra-terraform.yml`) |
| Jobs, Pipelines, ML & GenAI Reference Workloads, AI Search Indexes, Model Serving, AI Gateway, Cross-Catalog Promotion & Rollback | **Declarative Automation Bundles (DABs)** | `bundles/` | Workload / App (`ci-bundles.yml`, `cd-staging.yml`, `cd-prod-promote.yml`) |
| FinOps Cost Attribution & Append-Only Audit DDL | **Native Databricks SQL** (`system.billing.usage`, `delta.appendOnly`) | `sql/` | Versioned with platform |

> **Single-Owner Rule:** Databricks Git Folders and Git credentials are intentionally excluded from Terraform.

## Key Security & Governance Controls

- **Environment-Scoped Service Principals (12 SPNs):** `spn-{infra-deploy|app-deploy|training-runtime|serving-runtime}-{dev|staging|prod}` authenticated via GitHub Actions OIDC (no static client secrets).
- **Cross-Catalog Immutable Model Promotion:** Models are trained once and promoted from `ai_staging` → `ai_prod` via `MlflowClient.copy_model_version()`. Production serving endpoints **only** read `@champion` from `ai_prod`.
- **Automated Rollback & Storage-Enforced Audit Trail:** Failed post-deployment health checks automatically revert `@champion` and the serving endpoint to `@previous-champion`, recording every outcome in `${catalog}.governance.model_promotions` with `TBLPROPERTIES ('delta.appendOnly' = 'true')`.
- **GenAIOps Native Stack:** Upstream PII redaction prior to chunking/indexing, **Databricks AI Search** Delta Sync Index, native **MLflow Prompt Registry**, native **MLflow Tracing**, 4-dimension RAG evaluation (retrieval, generation, safety, latency/cost), and centralized **Databricks AI Gateway** guardrails/rate limits/fallback/logging.

## Quickstart (Local Validation)

```bash
# Install package and dev tools
uv pip install -e ".[dev]"

# Run linter, unit tests, and platform policy checks
ruff check src tests bundles
pytest tests/unit -v
ai-platform validate --root .
ai-platform doctor --env dev
```

## Creating New Workloads (Native DAB Templates)

Use native `databricks bundle init` with the validated reference templates:

```bash
databricks bundle init ./templates/ml-workload
databricks bundle init ./templates/genai-rag-workload
```

## Documentation

- [Updated Framework Blueprint (DOCX)](docs/Databricks_Data_AI_Engineering_Framework_Updated_Blueprint.docx) — Productized Data & AI Engineering Framework covering self-service, Data Mesh, 9 workstreams, AIOps safety model, and KPIs.
- [V2 Target Enterprise Architecture](docs/target_architecture.md) — Full 5-plane target architecture, MVP-vs-scale-out maturity matrix (incl. P2/P3 deferrals), 6-repo mapping (reconciled with Blueprint §9), and V1 → V2 Strangler-Fig migration strategy.
- [Platform Architecture](docs/architecture.md) — Ownership boundaries, 12-SPN OIDC model, hybrid Private Link networking, Lakeflow SDP strategy, and CI/CD workflows.
- [Python Platform Library](docs/python_library.md) — Detailed API reference for every module under `src/ai_platform/`.
- [Infrastructure, Bundles, SQL & Templates](docs/infrastructure_and_bundles.md) — Terraform modules, DAB bundles/jobs/pipelines, AI Gateway config, SQL assets, and Free Edition testing notes.
- [Multi-Repository & Branching Strategy](docs/branching_strategy.md) — Trunk-based Git flow, SemVer release tags, and target 6-repository enterprise split.
- [Implementation Plan](docs/implementation_plan.md) — Original platform blueprint and phased roadmap.

## Phase 6 Roadmap (Deferred Post-MVP)

- GPU-backed LLM fine-tuning (LoRA / Mosaic AI Model Training) with dataset snapshot lineage.
- Multi-agent orchestration with tool-calling trace evaluation.
- Automated Lakehouse Monitoring drift-triggered retraining.
