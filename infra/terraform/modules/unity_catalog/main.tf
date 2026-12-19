terraform {
  required_providers {
    databricks = {
      source                = "databricks/databricks"
      configuration_aliases = [databricks.account]
    }
  }
}

variable "environment" { type = string }
variable "catalog_name" { type = string }
variable "uc_metastore_id" { type = string }
variable "workspace_numeric_id" { type = string }
variable "storage_account_name" { type = string }
variable "access_connector_id" { type = string }
variable "app_deploy_spn_app_id" { type = string }
variable "training_runtime_spn_id" { type = string }
variable "serving_runtime_spn_id" { type = string }
variable "downstream_promoter_spn_app_id" {
  type    = string
  default = ""
}

# Attach this environment's isolated workspace to the shared UC Metastore
resource "databricks_metastore_assignment" "this" {
  provider             = databricks.account
  metastore_id         = var.uc_metastore_id
  workspace_id         = var.workspace_numeric_id
  default_catalog_name = var.catalog_name
}

resource "databricks_storage_credential" "this" {
  name = "sc_${var.catalog_name}"
  azure_managed_identity {
    access_connector_id = var.access_connector_id
  }
  depends_on = [databricks_metastore_assignment.this]
}

resource "databricks_external_location" "this" {
  name            = "ext_${var.catalog_name}"
  url             = "abfss://${replace(var.catalog_name, "_", "-")}@${var.storage_account_name}.dfs.core.windows.net/"
  credential_name = databricks_storage_credential.this.id
}

resource "databricks_catalog" "this" {
  name           = var.catalog_name
  storage_root   = databricks_external_location.this.url
  isolation_mode = "ISOLATED"
  comment        = "Environment-isolated Unity Catalog for ${var.environment}"
}

locals {
  schemas = toset(["bronze", "silver", "gold", "models", "genai", "governance"])
}

resource "databricks_schema" "this" {
  for_each     = local.schemas
  catalog_name = databricks_catalog.this.name
  name         = each.key
}

# Least-privilege RBAC grants scoped strictly to this environment's SPNs
resource "databricks_grants" "catalog" {
  catalog = databricks_catalog.this.name

  grant {
    principal  = var.app_deploy_spn_app_id
    privileges = ["USE_CATALOG", "USE_SCHEMA", "CREATE_MODEL", "CREATE_TABLE"]
  }

  grant {
    principal  = var.training_runtime_spn_id
    privileges = ["USE_CATALOG", "USE_SCHEMA", "SELECT", "MODIFY", "CREATE_TABLE", "CREATE_MODEL"]
  }

  grant {
    principal  = var.serving_runtime_spn_id
    privileges = ["USE_CATALOG", "USE_SCHEMA", "SELECT", "EXECUTE"]
  }

  # Read-only catalog traversal for downstream cross-catalog model promotion
  # (e.g., spn-app-deploy-prod reading ai_staging.models via copy_model_version()).
  dynamic "grant" {
    for_each = var.downstream_promoter_spn_app_id != "" ? [var.downstream_promoter_spn_app_id] : []
    content {
      principal  = grant.value
      privileges = ["USE_CATALOG"]
    }
  }
}

resource "databricks_grants" "models_cross_catalog_read" {
  count  = var.downstream_promoter_spn_app_id != "" ? 1 : 0
  schema = databricks_schema.this["models"].id

  grant {
    principal  = var.downstream_promoter_spn_app_id
    privileges = ["USE_SCHEMA", "EXECUTE"]
  }
}

output "catalog_name" { value = databricks_catalog.this.name }
