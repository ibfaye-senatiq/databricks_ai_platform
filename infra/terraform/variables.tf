variable "environment" {
  description = "Deployment environment (dev, staging, prod)."
  type        = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be one of: dev, staging, prod."
  }
}

variable "location" {
  description = "Azure region for all resources."
  type        = string
  default     = "eastus2"
}

variable "project_name" {
  description = "Short project identifier used in resource naming."
  type        = string
  default     = "aiplat"
}

variable "cost_center" {
  description = "FinOps cost center tag."
  type        = string
  default     = "cc-ai-engineering"
}

variable "owner" {
  description = "Owning team tag."
  type        = string
  default     = "ai-platform-team"
}

variable "databricks_account_id" {
  description = "Databricks Account ID for Unity Catalog metastore assignment."
  type        = string
  validation {
    condition     = var.databricks_account_id != "00000000-0000-0000-0000-000000000000" && length(trimspace(var.databricks_account_id)) > 0
    error_message = "databricks_account_id must be set to a real Databricks Account UUID (not the zero placeholder)."
  }
}

variable "uc_metastore_id" {
  description = "Shared Unity Catalog Metastore ID across dev, staging, and prod workspaces."
  type        = string
  validation {
    condition     = var.uc_metastore_id != "00000000-0000-0000-0000-000000000000" && length(trimspace(var.uc_metastore_id)) > 0
    error_message = "uc_metastore_id must be set to a real Unity Catalog Metastore UUID (not the zero placeholder)."
  }
}

variable "storage_account_name" {
  description = "ADLS Gen2 storage account backing the environment Unity Catalog external location."
  type        = string
}

variable "vnet_address_space" {
  description = "CIDR block for the environment VNet."
  type        = list(string)
}

variable "host_subnet_cidr" {
  description = "CIDR for Databricks public/host subnet (VNet injection)."
  type        = string
}

variable "container_subnet_cidr" {
  description = "CIDR for Databricks private/container subnet (VNet injection)."
  type        = string
}

variable "private_endpoint_subnet_cidr" {
  description = "CIDR for Azure Private Link endpoints."
  type        = string
}

variable "egress_firewall_private_ip" {
  description = "Azure Firewall private IP for controlled egress UDR."
  type        = string
}

variable "github_org_repo" {
  description = "GitHub org/repo slug for OIDC federated identity credentials (e.g., org/databricks-ai-platform)."
  type        = string
  validation {
    condition     = var.github_org_repo != "your-org/databricks-ai-platform" && can(regex("^[^/]+/[^/]+$", var.github_org_repo))
    error_message = "github_org_repo must be set to a real '<org>/<repo>' slug (not the placeholder value)."
  }
}

variable "downstream_promoter_spn_app_id" {
  description = "Optional Entra ID application ID of the next environment's app-deploy SPN for read-only cross-catalog model promotion (e.g., spn-app-deploy-prod on ai_staging)."
  type        = string
  default     = ""
}

variable "public_network_access_enabled" {
  description = "Allow public workspace API access (Option A hybrid: true in dev only; false in staging/prod with Private Link + self-hosted runners)."
  type        = bool
  default     = false
}

variable "key_vault_name_suffix" {
  description = "Optional suffix appended to the globally unique Azure Key Vault name (does not affect the Databricks secret scope name)."
  type        = string
  default     = ""
}
