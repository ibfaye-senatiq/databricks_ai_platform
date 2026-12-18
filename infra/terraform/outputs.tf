output "workspace_url" {
  description = "Azure Databricks workspace URL."
  value       = module.workspace.workspace_url
}

output "workspace_id" {
  description = "Azure Resource ID of the Databricks workspace."
  value       = module.workspace.workspace_id
}

output "catalog_name" {
  description = "Unity Catalog catalog provisioned for this environment."
  value       = module.unity_catalog.catalog_name
}

output "environment_spn_application_ids" {
  description = "Environment-scoped Entra ID Service Principal application IDs."
  value       = module.identity_security.spn_application_ids
}

output "cluster_policy_ids" {
  description = "Terraform-managed Cluster Policy IDs."
  value       = module.cluster_policies.policy_ids
}
