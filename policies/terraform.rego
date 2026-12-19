package main

import rego.v1

# Enforce Option A hybrid networking: prod must never enable public workspace API access.
deny contains msg if {
	input.environment == "prod"
	input.public_network_access_enabled == true
	msg := "Production environment must set public_network_access_enabled = false (Private Link enforced)."
}

# Reject placeholder Databricks Account / Metastore UUIDs.
deny contains msg if {
	input.databricks_account_id == "00000000-0000-0000-0000-000000000000"
	input.environment == "prod"
	msg := "Production tfvars must not use placeholder databricks_account_id."
}
