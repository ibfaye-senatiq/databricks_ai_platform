locals {
  common_tags = {
    cost_center = var.cost_center
    environment = var.environment
    owner       = var.owner
    project     = var.project_name
    managed_by  = "terraform"
  }
  catalog_name = "ai_${var.environment}"
}

resource "azurerm_resource_group" "this" {
  name     = "rg-${var.project_name}-${var.environment}"
  location = var.location
  tags     = local.common_tags
}

module "networking" {
  source = "./modules/networking"

  resource_group_name          = azurerm_resource_group.this.name
  location                     = azurerm_resource_group.this.location
  project_name                 = var.project_name
  environment                  = var.environment
  vnet_address_space           = var.vnet_address_space
  host_subnet_cidr             = var.host_subnet_cidr
  container_subnet_cidr        = var.container_subnet_cidr
  private_endpoint_subnet_cidr = var.private_endpoint_subnet_cidr
  egress_firewall_private_ip   = var.egress_firewall_private_ip
  tags                         = local.common_tags
}

module "workspace" {
  source = "./modules/workspace"

  resource_group_name                 = azurerm_resource_group.this.name
  location                            = azurerm_resource_group.this.location
  project_name                        = var.project_name
  environment                         = var.environment
  vnet_id                             = module.networking.vnet_id
  host_subnet_name                    = module.networking.host_subnet_name
  container_subnet_name               = module.networking.container_subnet_name
  host_subnet_nsg_association_id      = module.networking.host_subnet_nsg_association_id
  container_subnet_nsg_association_id = module.networking.container_subnet_nsg_association_id
  private_endpoint_subnet_id          = module.networking.private_endpoint_subnet_id
  public_network_access_enabled       = var.public_network_access_enabled
  tags                                = local.common_tags
}

module "identity_security" {
  source = "./modules/identity_security"

  resource_group_name   = azurerm_resource_group.this.name
  location              = azurerm_resource_group.this.location
  project_name          = var.project_name
  environment           = var.environment
  github_org_repo       = var.github_org_repo
  key_vault_name_suffix = var.key_vault_name_suffix
  tags                  = local.common_tags

  depends_on = [module.workspace]
}

module "unity_catalog" {
  source = "./modules/unity_catalog"

  environment                    = var.environment
  catalog_name                   = local.catalog_name
  uc_metastore_id                = var.uc_metastore_id
  workspace_numeric_id           = module.workspace.workspace_numeric_id
  storage_account_name           = var.storage_account_name
  access_connector_id            = module.workspace.access_connector_id
  app_deploy_spn_app_id          = module.identity_security.spn_application_ids["app-deploy"]
  training_runtime_spn_id        = module.identity_security.spn_application_ids["training-runtime"]
  serving_runtime_spn_id         = module.identity_security.spn_application_ids["serving-runtime"]
  downstream_promoter_spn_app_id = var.downstream_promoter_spn_app_id

  providers = {
    databricks         = databricks
    databricks.account = databricks.account
  }

  depends_on = [module.workspace, module.identity_security]
}

module "cluster_policies" {
  source = "./modules/cluster_policies"

  environment  = var.environment
  cost_center  = var.cost_center
  owner        = var.owner
  project_name = var.project_name

  depends_on = [module.workspace]
}
