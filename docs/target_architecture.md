# V2 Target Enterprise Architecture — Data & AI Platform

This blueprint presents the **full V2 target enterprise architecture**—building directly on what is already proven in this MVP repository—along with a **Data Mesh maturity matrix**, **6-repository evolution map**, and a **low-risk V1 → V2 migration strategy**.

---

## 1. Full-Picture V2 Target Architecture (5 Planes)

```mermaid
flowchart TB
    subgraph ING["1. Ingestion Plane"]
        CDC["Lakeflow Connect (DB / SaaS CDC)"]
        FILES["Auto Loader (UC Volumes / ADLS Gen2)"]
        EVT["Azure Service Bus / Event Streams / Zerobus"]
    end

    subgraph CORE["2. Shared Core & MDM Plane (Canonical)"]
        CANON["data-core-canonical\nLanding -> Bronze -> Silver Canonical\n(Client, Contrat, Produit, Tiers)"]
        MDM["data-core-mdm\nMatch & Merge | Golden Records\nReference Data | MDM Events"]
        CANON --> MDM
    end

    subgraph MESH["3. Domain Data Mesh Plane (Self-Service)"]
        D1["data-domain-<domain-a>\nLakeflow SDP | Star Schema | Data Products"]
        D2["data-domain-<domain-b>\nLakeflow SDP | Metric Views | Lakebase"]
        CONTR["Data Contracts (ODCS YAML)\nSchema | Quality SLAs | Owners"]
        D1 --- CONTR
        D2 --- CONTR
    end

    subgraph AI["4. AI, Serving & Consumption Plane"]
        MLOPS["MLOps\nTrain Once -> UC @champion -> Batch / Online"]
        GENAI["GenAIOps / RAG\nPII Redact -> AI Search -> Prompt Registry\nTracing -> 4D Eval"]
        GW["Databricks AI Gateway\nGuardrails | PII BLOCK/MASK | Rate Limits | Fallback"]
        BI["AI/BI Dashboards | Apps | Agents | Marketplace"]
        MLOPS --> GW
        GENAI --> GW
        GW --> BI
    end

    subgraph CTRL["5. Cross-Cutting Control Plane"]
        TF["Terraform (VNet, Private Link, Key Vault, OIDC SPNs)"]
        CICD["GitHub Actions (Trunk-based main) + DABs"]
        PAC["Policy-as-Code: OPA/Conftest + ai-platform validate + Azure Policy"]
        GOV["Unity Catalog (Column Masks, Row Filters, delta.appendOnly Audit)"]
        FIN["FinOps (system.billing.usage + Cluster & Serverless Budget Policies)"]
        OBS["Observability (SDP Metrics, Drift PSI/F1, Eval, Cost/Latency)"]
    end

    CDC --> CANON
    FILES --> CANON
    EVT --> CANON
    MDM --> D1
    MDM --> D2
    CANON --> D1
    CANON --> D2
    D1 --> MLOPS
    D1 --> GENAI
    D2 --> BI
    CTRL -.-> CORE
    CTRL -.-> MESH
    CTRL -.-> AI
```

---

## 2. Capability Maturity Matrix (MVP Proven vs. Scale-Out)

| Capability | Status | Where It Lives / Next Action |
| :--- | :--- | :--- |
| **Terraform vs. DABs Single-Owner Boundary** | **✅ Proven in MVP** | `infra/terraform/`, `bundles/`, enforced by `ai-platform validate` |
| **Azure Networking (VNet, Private Link, Hybrid Option A)** | **✅ Live-Validated** | `infra/terraform/modules/{networking,workspace}` (tested in `canadacentral`) |
| **12 Environment-Scoped SPNs (OIDC) & Key Vault** | **✅ Live-Validated** | `infra/terraform/modules/identity_security` |
| **Unity Catalog Isolation (`ai_dev` / `ai_staging` / `ai_prod`)** | **✅ Live-Validated** | `infra/terraform/modules/unity_catalog` (hyphenated ADLS containers fixed) |
| **Lakeflow SDP Medallion + Expectations + Delta CDF** | **✅ Live-Validated** | `bundles/ml_reference/` (tested on Free Edition) |
| **MLOps (Train Once → Cross-Catalog `copy_model_version` → Auto-Rollback)** | **✅ Proven in MVP** | `src/ai_platform/ml/`, `src/ai_platform/governance/` |
| **GenAIOps (PII Redact, Chunking, Prompt Registry, Tracing, 4D Eval)** | **✅ Proven in MVP** | `src/ai_platform/genai/`, `bundles/genai_rag_reference/` |
| **Centralized AI Gateway (Guardrails, Fallback, Payload Logging)** | **✅ Proven in MVP** | `bundles/promotion_and_serving/resources/serving_endpoints.yml` |
| **GitHub Governance (Branch Protection, Env Gates, Trunk-based `main`)** | **✅ Live** | `.github/workflows/`, `docs/branching_strategy.md` |
| **OPA/Conftest Policy-as-Code & FinOps Tag Checks** | **✅ Live in CI** | `policies/dab.rego`, `policies/terraform.rego`, `ci-bundles.yml` |
| **Pluggable PII Masking (Presidio hook + UC Column Mask SQL)** | **🟡 Starter** | `src/ai_platform/genai/pii.py`, `sql/governance/pii_column_masks.sql` |
| **ML Drift Detection (`compute_psi`, `evaluate_drift`)** | **🟡 Starter** | `src/ai_platform/ml/monitoring.py` (ready to wire into Lakehouse Monitoring) |
| **Data Contracts (ODCS YAML)** | **🟡 Starter** | `contracts/customer_churn_features.odcs.yaml` |
| **Real Ingestion Sources (Auto Loader / Lakeflow Connect / Service Bus)** | **⏳ Scale-Out** | Replace sample Bronze rows per domain |
| **Domain-Scoped Catalogs (`core_*`, `mdm_*`, `<domain>_*`)** | **⏳ Scale-Out** | Split catalogs once 2+ domain teams onboard |
| **Azure Policy + Serverless Budget Policies** | **⏳ Scale-Out** | Runtime cloud & serverless DBU enforcement |
| **Self-Service Access Workflows & Internal Marketplace** | **⏳ Scale-Out** | Group-based UC access requests + AI/BI discovery |
| **Unified Platform Observability AI/BI Dashboard** | **⏳ Scale-Out** | Combine SDP quality, SLAs, drift, RAG eval, and FinOps cost |

---

## 3. MVP Repo → Target 6-Repository Mapping

| Target Enterprise Repository | Current Location in This MVP | Split Trigger |
| :--- | :--- | :--- |
| **`data-platform-infra`** | `infra/terraform/`, `sql/governance/`, `sql/finops/` | First permanent Azure environment |
| **`data-platform-framework`** | `src/ai_platform/` (published as SemVer wheel) | When 2+ workload repos consume it |
| **`data-platform-ci-templates`** | `.github/workflows/`, `policies/`, `templates/` | When 2+ repos share CI/OPA templates |
| **`data-core-canonical`** | Reference ETL in `bundles/ml_reference/` | First shared enterprise entity (`Client`, `Contrat`) |
| **`data-core-mdm`** | *New repo* (match & merge + Service Bus events) | MDM team onboarding |
| **`data-domain-<domain>`** | `bundles/ml_reference/`, `bundles/genai_rag_reference/`, `contracts/` | Per domain team onboarding |

See [branching_strategy.md](branching_strategy.md) for the exact Git branching and SemVer release model per repository.

---

## 4. V1 → V2 Strangler-Fig Migration Strategy

Avoid a risky big-bang rewrite of the existing production platform. Migrate incrementally with zero disruption to V1 consumers:

```mermaid
flowchart LR
    P1["Phase A: Freeze & Coexist\n• Deploy V2 beside V1\n• No NEW workloads on V1\n• Share V1 data read-only via UC / Federation"]
    P2["Phase B: Pilot Use Case\n• Onboard 1 high-value ML or GenAI workload on V2\n• Validate SLAs, FinOps tags, & CI/CD"]
    P3["Phase C: Incremental Domain Migration\n• Migrate 1 domain at a time\n• Run V1/V2 parity checks + Data Contracts\n• Cut over consumers"]
    P4["Phase D: Sunset V1\n• Archive legacy pipelines\n• Reclaim V1 compute & storage cost"]

    P1 --> P2 --> P3 --> P4
```

### Guiding Migration Rules
1. **No new technical debt on V1:** All new use cases, AI/RAG apps, and domains onboard onto V2 via `templates/`.
2. **Coexist cleanly:** Use Unity Catalog, Delta Sharing, or Lakehouse Federation to expose V1 tables read-only to V2 during transition—never duplicate raw pipelines prematurely.
3. **Prove parity before cutover:** Compare row counts, business KPIs, and FinOps cost per workload between V1 and V2 before switching BI/downstream consumers.
4. **Retire V1 domain by domain:** Decommission legacy V1 jobs as soon as consumers move, turning V2 into immediate cost and maintenance savings.
