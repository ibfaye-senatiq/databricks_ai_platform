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
| **OPA/Conftest Policy-as-Code & FinOps Tag Checks** | **✅ Live in CI** | `policies/dab.rego` (incl. `bundles/domains/`), `policies/terraform.rego`, `trivy`, `pip-audit` |
| **Pluggable PII Masking (Presidio hook + UC Column Mask SQL)** | **🟡 Starter** | `src/ai_platform/genai/pii.py`, `sql/governance/pii_column_masks.sql` |
| **ML Drift Detection (`compute_psi`, `evaluate_drift`)** | **🟡 Starter** | `src/ai_platform/ml/monitoring.py` (ready to wire into Lakehouse Monitoring) |
| **Data Contracts (ODCS v3 YAML + CI Validation)** | **✅ Enforced in CI** | `contracts/*.odcs.yaml`, checked by `ai-platform validate` (`odcs_data_contracts`) |
| **Multi-Domain FinOps Tagging (Cluster Policy Regex + Domain SQL)** | **✅ Ready** | `modules/cluster_policies` (`regex` on `cost_center`/`owner`), `sql/finops/cost_by_workload_and_tag.sql` |
| **Real Ingestion Sources (Auto Loader / Lakeflow Connect / Service Bus)** | **⏳ Scale-Out (P1)** | Replace sample Bronze rows per domain |
| **Domain-Scoped Catalogs (`core_*`, `mdm_*`, `<domain>_*`)** | **⏳ Scale-Out (P1)** | Split catalogs in Terraform once 2+ domain teams onboard; then add `bundles/domains/*` to `cd-staging.yml` |
| **Azure Policy + Serverless Budget Policies** | **⏳ Scale-Out (P2)** | Runtime cloud & serverless DBU enforcement |
| **Self-Service Developer Portal, APIs & Access Workflows (§5)** | **⏳ Deferred (P2)** | MVP uses `templates/` + `databricks bundle init` and Git PRs (`CODEOWNERS`) |
| **Unified Platform Observability AI/BI Dashboard** | **⏳ Scale-Out (P2)** | Combine SDP quality, SLAs, drift, RAG eval, and FinOps cost |
| **AIOps Event Model, Anomaly Detection, RCA & R0–R4 Remediation (WS06)** | **⏳ Deferred (P2/P3)** | Not in MVP scope; implement after telemetry & FinOps baseline mature |

---

## 3. MVP Repo → Target 6-Repository Mapping

| Target Enterprise Repository (Canonical) | Blueprint §9 Cross-Reference | Current Location in This MVP | Split Trigger |
| :--- | :--- | :--- | :--- |
| **`data-platform-infra`** | `dbx-platform-foundation` *(+ FinOps SQL until P2 split)* | `infra/terraform/`, `sql/governance/`, `sql/finops/` | First permanent Azure environment |
| **`data-platform-framework`** | `dbx-data-ai-toolkit` | `src/ai_platform/` (published as SemVer wheel) | When 2+ workload repos consume it |
| **`data-platform-ci-templates`** | `dbx-engineering-standards` + `dbx-devsecops` | `.github/workflows/`, `policies/`, `templates/` | When 2+ repos share CI/OPA templates |
| **`data-core-canonical`** | Shared core domain repo | Reference ETL in `bundles/ml_reference/` | First shared enterprise entity (`Client`, `Contrat`) |
| **`data-core-mdm`** | Shared core domain repo | *New repo* (match & merge + Service Bus events) | MDM team onboarding |
| **`data-domain-<domain>`** | Domain-owned workload repos | `bundles/domains/<domain>/`, `bundles/ml_reference/`, `bundles/genai_rag_reference/`, `contracts/` | Per domain team onboarding |

> **Blueprint alignment note:** [Databricks_Data_AI_Engineering_Framework_Updated_Blueprint.docx](Databricks_Data_AI_Engineering_Framework_Updated_Blueprint.docx) (§9) also lists `dbx-aiops` and `dbx-finops` as future platform repos. Keep AIOps (WS06) and dedicated FinOps automation inside this canonical topology until P2/P3 maturity warrants splitting them out.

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

---

## 5. Dual-Workspace Production Topology & Initial Domains

To isolate Core/Platform production workloads from self-service and domain-specific pipelines, V2 uses **two Production workspaces attached to the same shared Unity Catalog Metastore** (governed once, never copied):

```mermaid
flowchart LR
    subgraph CORE_WS["Prod Workspace 1: Core & Platform\n(dbw-aiplat-prod)"]
        CORE_JOBS["Canonical, MDM, Core ML & AI Gateway"]
    end

    subgraph UC["Shared Unity Catalog Metastore"]
        CORE_CAT["core_prod / mdm_prod / ai_prod"]
        D_RET["domain_retail_savings_prod\n(incl. FlexiFonds isolated schema)"]
        D_CRP["domain_corporate_financing_prod"]
        D_AMG["domain_asset_management_prod"]
        D_GRC["domain_governance_compliance_prod"]
        CORE_CAT -->|"Read-only UC grants\n+ ODCS Data Contracts"| D_RET
        CORE_CAT -->|"Read-only UC grants\n+ ODCS Data Contracts"| D_CRP
        CORE_CAT -->|"Read-only UC grants\n+ ODCS Data Contracts"| D_AMG
        CORE_CAT -->|"Read-only UC grants\n+ ODCS Data Contracts"| D_GRC
    end

    subgraph DOM_WS["Prod Workspace 2: Self-Service & Domains\n(dbw-aiplat-domains-prod)"]
        DOM_JOBS["Domain DABs (Lakeflow SDP, Star Schemas,\nBI, AI/BI, Self-Service)"]
    end

    CORE_WS --> CORE_CAT
    DOM_WS --> D_RET
    DOM_WS --> D_CRP
    DOM_WS --> D_AMG
    DOM_WS --> D_GRC
```

> **Branching note:** Do **not** use long-lived `data-domain-<domain>` Git branches. Use **folder-per-domain on trunk-based `main`** (`bundles/domains/<domain>/` with `.github/CODEOWNERS`) during MVP, and graduate each folder to its own **`data-domain-<domain>` repository** when team size warrants it.

### Initial Domain Portfolio

| Domain (`bundles/domains/`) | Catalog (`prod`) | Sub-Domains & Scope | Key Governance / Regulatory Considerations |
| :--- | :--- | :--- | :--- |
| **`retail_savings`** (*Particuliers*) | `domain_retail_savings_prod` | **REER+** (Class A shares, 30% tax credits, semi-annual valuation), **FlexiFonds** (*Prudent*, *Équilibré*, *Croissance*, capital-protected notes), **Advisory / *Services-conseils*** (KYC, investor profiling, *Mon plan de match*), **Workplace Savings** (payroll deduction, local reps) | **Strict legal-entity separation:** Isolate *FlexiFonds de solidarité FTQ inc.* data in dedicated schemas/grants (separate dealer compliance, no 30% tax credit mixing). High PII sensitivity (**Law 25** KYC/payroll data). |
| **`corporate_financing`** (*Entreprises*) | `domain_corporate_financing_prod` | Direct corporate investments (equity, VC, unsecured loans, succession), Regional funds (*Fonds régionaux*), Real estate (*Fonds immobilier*), Sector verticals (aerospace, agri-food, life sciences, IT/telecom, energy, manufacturing, mining, transport, social economy) | Confidential deal-flow & valuation data; row/column-level access by sector team; strict lineage for semi-annual valuation inputs. |
| **`asset_management`** (*Asset Management & Treasury*) | `domain_asset_management_prod` | Portfolio & liquidity management (illiquid PE/SME vs. liquid public markets), Semi-annual NAV determination, ESG integration & economic impact tracking | Reproducible point-in-time Delta snapshots for NAV audits; cross-domain read-only inputs from `corporate_financing` and `retail_savings`. |
| **`governance_compliance`** (*GRC & Enabling*) | `domain_governance_compliance_prod` | Dual regulatory & legal (founding Quebec statute, **AMF**, FlexiFonds mutual fund dealer compliance, **Law 25** privacy), Digital channels & operations (onboarding, external transfers), Economic education | Append-only audit tables (`delta.appendOnly = true`), Law 25 consent/masking/retention enforcement, PII redaction upstream of any GenAI indexing. |
