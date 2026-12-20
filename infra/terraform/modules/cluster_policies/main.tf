terraform {
  required_providers {
    databricks = {
      source = "databricks/databricks"
    }
  }
}

variable "environment" { type = string }
variable "cost_center" { type = string }
variable "owner" { type = string }
variable "project_name" { type = string }

locals {
  is_prod = var.environment == "prod"

  # Mandatory FinOps cost-attribution tags enforced on every cluster
  finops_policy_base = {
    "custom_tags.cost_center" = {
      type         = "regex"
      pattern      = "^cc-[a-z0-9-]+$"
      defaultValue = var.cost_center
    }
    "custom_tags.environment" = {
      type  = "fixed"
      value = var.environment
    }
    "custom_tags.owner" = {
      type         = "regex"
      pattern      = "^[a-z0-9-]+$"
      defaultValue = var.owner
    }
    "custom_tags.project" = {
      type  = "fixed"
      value = var.project_name
    }
    "custom_tags.workload" = {
      type    = "allowlist"
      values  = ["dataops", "ml-training", "ml-inference", "genai-rag", "promotion", "smoke"]
      default = "ml-training"
    }
    "autotermination_minutes" = {
      type         = "range"
      minValue     = 10
      maxValue     = local.is_prod ? 60 : 30
      defaultValue = 20
    }
    "data_security_mode" = {
      type  = "fixed"
      value = "SINGLE_USER"
    }
    "runtime_engine" = {
      type  = "fixed"
      value = "PHOTON"
    }
  }
}

resource "databricks_cluster_policy" "job_compute" {
  name = "aiplat-job-compute-${var.environment}"
  definition = jsonencode(merge(local.finops_policy_base, {
    "cluster_type" = {
      type  = "fixed"
      value = "job"
    }
    "azure_attributes.availability" = {
      type  = "fixed"
      value = local.is_prod ? "ON_DEMAND_AZURE" : "SPOT_WITH_FALLBACK_AZURE"
    }
    "autoscale.max_workers" = {
      type         = "range"
      minValue     = 1
      maxValue     = local.is_prod ? 16 : 4
      defaultValue = 2
    }
  }))
}

output "policy_ids" {
  value = {
    job_compute = databricks_cluster_policy.job_compute.id
  }
}
