variable "resource_group_name" { type = string }
variable "location" { type = string }
variable "project_name" { type = string }
variable "environment" { type = string }
variable "vnet_id" { type = string }
variable "host_subnet_name" { type = string }
variable "container_subnet_name" { type = string }
variable "host_subnet_nsg_association_id" { type = string }
variable "container_subnet_nsg_association_id" { type = string }
variable "private_endpoint_subnet_id" { type = string }
variable "public_network_access_enabled" {
  type    = bool
  default = false
}
variable "tags" { type = map(string) }

resource "azurerm_databricks_workspace" "this" {
  name                        = "dbw-${var.project_name}-${var.environment}"
  resource_group_name         = var.resource_group_name
  location                    = var.location
  sku                         = "premium"
  managed_resource_group_name = "rg-dbw-managed-${var.project_name}-${var.environment}"

  # Enterprise security: Private Link + No Public IP (Secure Cluster Connectivity).
  # Hybrid Option A allows public API access in dev only; staging/prod enforce false.
  public_network_access_enabled         = var.public_network_access_enabled
  network_security_group_rules_required = "NoAzureDatabricksRules"

  custom_parameters {
    no_public_ip                                         = true
    virtual_network_id                                   = var.vnet_id
    public_subnet_name                                   = var.host_subnet_name
    private_subnet_name                                  = var.container_subnet_name
    public_subnet_network_security_group_association_id  = var.host_subnet_nsg_association_id
    private_subnet_network_security_group_association_id = var.container_subnet_nsg_association_id
  }

  tags = var.tags
}

# Azure Private Link endpoint for Databricks UI/API (front-end & back-end)
resource "azurerm_private_endpoint" "databricks_ui_api" {
  name                = "pe-dbw-${var.project_name}-${var.environment}"
  location            = var.location
  resource_group_name = var.resource_group_name
  subnet_id           = var.private_endpoint_subnet_id
  tags                = var.tags

  private_service_connection {
    name                           = "psc-dbw-${var.environment}"
    private_connection_resource_id = azurerm_databricks_workspace.this.id
    subresource_names              = ["databricks_ui_api"]
    is_manual_connection           = false
  }
}

resource "azurerm_databricks_access_connector" "uc" {
  name                = "dbac-${var.project_name}-${var.environment}"
  resource_group_name = var.resource_group_name
  location            = var.location
  tags                = var.tags

  identity {
    type = "SystemAssigned"
  }
}

output "workspace_id" { value = azurerm_databricks_workspace.this.id }
output "workspace_numeric_id" { value = azurerm_databricks_workspace.this.workspace_id }
output "workspace_url" { value = "https://${azurerm_databricks_workspace.this.workspace_url}" }
output "access_connector_id" { value = azurerm_databricks_access_connector.uc.id }
