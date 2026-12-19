# Domain Data Mesh Bundles (`bundles/domains/`)

Each subdirectory represents an autonomous business domain targeting the **Self-Service & Domains Production Workspace** (`dbw-aiplat-domains-prod`) while sharing the same Unity Catalog Metastore as Core/Platform (`dbw-aiplat-prod`).

- **Branching:** All domains develop on trunk-based **`main`** using short-lived PRs protected by [CODEOWNERS](../../.github/CODEOWNERS) — never long-lived `data-domain-<domain>` branches.
- **Data access:** Read-only on approved Core/MDM Silver & Gold tables; read/write strictly inside `domain_<domain>_<env>`.
- **Graduation path:** When a domain team scales out, extract `bundles/domains/<domain>/` into its own `data-domain-<domain>` repository with minimal churn.

## Initial Domains

| Folder | Prod Catalog | Scope |
| :--- | :--- | :--- |
| `retail_savings/` | `domain_retail_savings_prod` | REER+, FlexiFonds (isolated legal entity), Advisory/KYC, Workplace Savings |
| `corporate_financing/` | `domain_corporate_financing_prod` | Direct Investments, Regional & Real Estate Funds, Sector Verticals |
| `asset_management/` | `domain_asset_management_prod` | Portfolio & Liquidity, Semi-Annual NAV, ESG & Economic Impact |
| `governance_compliance/` | `domain_governance_compliance_prod` | AMF & Dealer Compliance, Law 25 Privacy, Digital Channels, Economic Education |
