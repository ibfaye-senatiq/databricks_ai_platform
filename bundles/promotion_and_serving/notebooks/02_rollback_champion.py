# Databricks notebook source
# COMMAND ----------
"""Phase 4 Governance: Manual emergency rollback to @previous-champion in target catalog."""

import mlflow
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import ServedEntityInput
from mlflow import MlflowClient

dbutils.widgets.text("target_catalog", "ai_prod")  # noqa: F821
dbutils.widgets.text("model_short_name", "customer_churn_classifier")  # noqa: F821
dbutils.widgets.text("serving_endpoint_name", "aiplat-customer_churn_classifier-prod")  # noqa: F821

target_catalog = dbutils.widgets.get("target_catalog")  # noqa: F821
model_short_name = dbutils.widgets.get("model_short_name")  # noqa: F821
endpoint_name = dbutils.widgets.get("serving_endpoint_name")  # noqa: F821

mlflow.set_registry_uri("databricks-uc")
client = MlflowClient()
model_name = f"{target_catalog}.models.{model_short_name}"

prev = client.get_model_version_by_alias(model_name, "previous-champion")
client.set_registered_model_alias(model_name, "champion", str(prev.version))

w = WorkspaceClient()
w.serving_endpoints.update_config_and_wait(
    name=endpoint_name,
    served_entities=[
        ServedEntityInput(
            entity_name=model_name,
            entity_version=str(prev.version),
            workload_size="Small",
            scale_to_zero_enabled=True,
        )
    ],
)
print(f"Rolled back {model_name} @champion and endpoint '{endpoint_name}' to v{prev.version}")
