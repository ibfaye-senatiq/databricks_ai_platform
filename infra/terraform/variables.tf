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
}

variable "uc_metastore_id" {
  description = "Shared Unity Catalog Metastore ID across dev, staging, and prod workspaces."
  type        = string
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
}
