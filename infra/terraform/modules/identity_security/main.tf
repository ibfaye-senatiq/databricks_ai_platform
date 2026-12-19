terraform {
  required_providers {
    azurerm = {
      source = "hashicorp/azurerm"
    }
    azuread = {
      source = "hashicorp/azuread"
    }
    databricks = {
      source = "databricks/databricks"
    }
  }
}

variable "resource_group_name" { type = string }
variable "location" { type = string }
variable "project_name" { type = string }
variable "environment" { type = string }
variable "github_org_repo" { type = string }
variable "key_vault_name_suffix" {
  type    = string
  default = ""
}
variable "tags" { type = map(string) }

data "azurerm_client_config" "current" {}

locals {
  # Environment-scoped Service Principals (4 roles x environment = strict blast-radius isolation)
  spn_roles = toset([
    "infra-deploy",
    "app-deploy",
    "training-runtime",
    "serving-runtime",
  ])
  oidc_roles = toset(["infra-deploy", "app-deploy"])
}

resource "azuread_application" "spn" {
  for_each     = local.spn_roles
  display_name = "spn-${each.key}-${var.environment}"
}

resource "azuread_service_principal" "spn" {
  for_each  = local.spn_roles
  client_id = azuread_application.spn[each.key].client_id
}

# GitHub Actions OIDC Workload Identity Federation for deploy SPNs (no static client secrets)
resource "azuread_application_federated_identity_credential" "github_oidc" {
  for_each       = local.oidc_roles
  application_id = azuread_application.spn[each.key].id
  display_name   = "github-oidc-${each.key}-${var.environment}"
  audiences      = ["api://AzureADTokenExchange"]
  issuer         = "https://token.actions.githubusercontent.com"
  subject        = "repo:${var.github_org_repo}:environment:${var.environment}"
}

# Register environment-scoped SPNs in the Databricks workspace
resource "databricks_service_principal" "workspace_spn" {
  for_each       = local.spn_roles
  application_id = azuread_application.spn[each.key].client_id
  display_name   = "spn-${each.key}-${var.environment}"
}

# Azure Key Vault backing the Databricks Secret Scope
resource "azurerm_key_vault" "this" {
  name                       = var.key_vault_name_suffix != "" ? "kv-${var.project_name}-${var.environment}-${var.key_vault_name_suffix}" : "kv-${var.project_name}-${var.environment}"
  location                   = var.location
  resource_group_name        = var.resource_group_name
  tenant_id                  = data.azurerm_client_config.current.tenant_id
  sku_name                   = "standard"
  purge_protection_enabled   = var.environment == "prod"
  soft_delete_retention_days = var.environment == "prod" ? 90 : 7
  rbac_authorization_enabled = true
  tags                       = var.tags
}

resource "databricks_secret_scope" "kv" {
  name = "kv-${var.project_name}-${var.environment}"

  keyvault_metadata {
    resource_id = azurerm_key_vault.this.id
    dns_name    = azurerm_key_vault.this.vault_uri
  }
}

output "spn_application_ids" {
  value = { for role, app in azuread_application.spn : role => app.client_id }
}

output "key_vault_id" {
  value = azurerm_key_vault.this.id
}
