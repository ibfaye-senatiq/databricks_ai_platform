# Databricks notebook source
# COMMAND ----------
"""Phase 4 Governance: Cross-catalog immutable promotion, health check & automated rollback."""

import time

import mlflow
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import EndpointCoreConfigInput, ServedEntityInput
from mlflow import MlflowClient

from ai_platform.governance.audit import append_audit_record
from ai_platform.governance.promotion import (
    HealthCheckResult,
    PromotionRequest,
    promote_model_cross_catalog,
)

dbutils.widgets.text("source_catalog", "ai_staging")  # noqa: F821
dbutils.widgets.text("target_catalog", "ai_prod")  # noqa: F821
dbutils.widgets.text("model_short_name", "customer_churn_classifier")  # noqa: F821
dbutils.widgets.text("source_version", "1")  # noqa: F821
dbutils.widgets.text("serving_endpoint_name", "aiplat-customer_churn_classifier-prod")  # noqa: F821
dbutils.widgets.text("git_commit_sha", "manual")  # noqa: F821
dbutils.widgets.text("approver", "release-manager")  # noqa: F821

source_catalog = dbutils.widgets.get("source_catalog")  # noqa: F821
target_catalog = dbutils.widgets.get("target_catalog")  # noqa: F821
model_short_name = dbutils.widgets.get("model_short_name")  # noqa: F821
source_version = dbutils.widgets.get("source_version")  # noqa: F821
endpoint_name = dbutils.widgets.get("serving_endpoint_name")  # noqa: F821
git_commit_sha = dbutils.widgets.get("git_commit_sha")  # noqa: F821
approver = dbutils.widgets.get("approver")  # noqa: F821

mlflow.set_registry_uri("databricks-uc")
w = WorkspaceClient()
mlflow_client = MlflowClient()


def update_serving(ep_name: str, model_name: str, version: str) -> None:
    config = EndpointCoreConfigInput(
        served_entities=[
            ServedEntityInput(
                entity_name=model_name,
                entity_version=version,
                workload_size="Small",
                scale_to_zero_enabled=True,
            )
        ]
    )
    existing = {ep.name for ep in w.serving_endpoints.list()}
    if ep_name in existing:
        w.serving_endpoints.update_config_and_wait(
            name=ep_name, served_entities=config.served_entities
        )
    else:
        w.serving_endpoints.create_and_wait(name=ep_name, config=config)


def run_health_check(ep_name: str) -> HealthCheckResult:
    start = time.perf_counter()
    ep = w.serving_endpoints.get(name=ep_name)
    latency_ms = (time.perf_counter() - start) * 1000.0
    ready = ep.state is not None and str(ep.state.ready) == "EndpointStateReady.READY"
    return HealthCheckResult(healthy=ready, latency_ms=latency_ms, details=str(ep.state))


audit_table = f"{target_catalog}.governance.model_promotions"
req = PromotionRequest(
    source_model_name=f"{source_catalog}.models.{model_short_name}",
    source_version=source_version,
    target_model_name=f"{target_catalog}.models.{model_short_name}",
    serving_endpoint_name=endpoint_name,
    delta_table=f"{source_catalog}.gold.customer_churn_features",
    delta_snapshot_version=0,
    git_commit_sha=git_commit_sha,
    evaluation_report_uri=f"mlflow://{source_catalog}/eval/{git_commit_sha}",
    evaluation_metrics={"f1": 0.90},
    approver=approver,
)

result = promote_model_cross_catalog(
    mlflow_client,
    request=req,
    update_serving_endpoint=update_serving,
    health_check=run_health_check,
    audit_writer=lambda rec: append_audit_record(spark, audit_table, rec),  # noqa: F821
)

if result.rolled_back:
    raise RuntimeError(
        f"Promotion rolled back to v{result.active_champion_version}: "
        f"{result.audit_record.rollback_reason}"
    )

print(
    f"Promoted {req.target_model_name} v{result.promoted_version} (@champion). "
    f"Audit ID: {result.audit_record.audit_id}"
)
