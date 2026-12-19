terraform {
  required_version = ">= 1.7.0"

  # Remote state configured per environment via -backend-config=environments/backend-{env}.hcl
  # State files are strictly isolated: dev.tfstate, staging.tfstate, prod.tfstate
  backend "azurerm" {}

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
    databricks = {
      source  = "databricks/databricks"
      version = "~> 1.58"
    }
  }
}

provider "azurerm" {
  features {
    key_vault {
      purge_soft_delete_on_destroy = false
    }
  }
  # Uses ARM_USE_OIDC=true in GitHub Actions; falls back to `az login` locally.
}

provider "azuread" {
  # Uses ARM_USE_OIDC=true in GitHub Actions; falls back to `az login` locally.
}

provider "databricks" {
  host                        = module.workspace.workspace_url
  azure_workspace_resource_id = module.workspace.workspace_id
  azure_use_msi               = false
}

provider "databricks" {
  alias      = "account"
  host       = "https://accounts.azuredatabricks.net"
  account_id = var.databricks_account_id
}
