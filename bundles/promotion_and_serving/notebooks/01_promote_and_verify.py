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
    ready = ep.state is not None and str(ep.state.ready) == "EndpointStateReady.READY"
    if not ready:
        latency_ms = (time.perf_counter() - start) * 1000.0
        return HealthCheckResult(healthy=False, latency_ms=latency_ms, details=str(ep.state))

    # Send a lightweight live scoring probe so control-plane readiness alone cannot pass.
    try:
        w.serving_endpoints.query(
            name=ep_name,
            dataframe_records=[
                {
                    "tenure_months": 12,
                    "monthly_spend": 75.0,
                    "support_tickets_90d": 1,
                    "spend_per_month_ratio": 6.25,
                }
            ],
        )
        latency_ms = (time.perf_counter() - start) * 1000.0
        return HealthCheckResult(healthy=True, latency_ms=latency_ms, details="READY+SCORED")
    except Exception as exc:
        latency_ms = (time.perf_counter() - start) * 1000.0
        return HealthCheckResult(
            healthy=False,
            latency_ms=latency_ms,
            details=f"Scoring probe failed: {exc}",
        )


def ensure_audit_table(table_name: str) -> None:
    """Idempotently create the append-only governance audit table before first promotion."""
    spark.sql(  # noqa: F821
        f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
          audit_id                  STRING        NOT NULL,
          source_model_uri          STRING        NOT NULL,
          target_model_name         STRING        NOT NULL,
          target_model_version      STRING        NOT NULL,
          previous_champion_version STRING,
          prompt_registry_uri       STRING,
          delta_table               STRING        NOT NULL,
          delta_snapshot_version    BIGINT        NOT NULL,
          git_commit_sha            STRING        NOT NULL,
          evaluation_report_uri     STRING        NOT NULL,
          evaluation_metrics_json   STRING        NOT NULL,
          approver                  STRING        NOT NULL,
          outcome                   STRING        NOT NULL,
          rollback_reason           STRING,
          recorded_at_utc           TIMESTAMP     NOT NULL
        )
        USING DELTA
        COMMENT 'Storage-enforced append-only audit trail for cross-catalog model promotions.'
        TBLPROPERTIES (
          'delta.appendOnly' = 'true',
          'delta.enableChangeDataFeed' = 'true'
        )
        """
    )


def resolve_source_lineage(model_name: str, version: str) -> tuple[str, int, str, dict[str, float]]:
    """Read immutable Delta & Git lineage and eval metrics from the source UC model version."""
    mv = mlflow_client.get_model_version(name=model_name, version=version)
    tags = dict(mv.tags or {})
    delta_table = tags.get("delta_table", f"{source_catalog}.gold.{model_short_name}_features")
    delta_version = int(tags.get("delta_snapshot_version", "0"))
    resolved_git_sha = tags.get("git_commit_sha", git_commit_sha)
    metrics: dict[str, float] = {}
    if mv.run_id:
        run = mlflow_client.get_run(mv.run_id)
        metrics = {k: float(v) for k, v in (run.data.metrics or {}).items()}
    return delta_table, delta_version, resolved_git_sha, metrics


audit_table = f"{target_catalog}.governance.model_promotions"
ensure_audit_table(audit_table)

source_model_name = f"{source_catalog}.models.{model_short_name}"
delta_table, delta_snapshot_version, resolved_git_sha, eval_metrics = resolve_source_lineage(
    source_model_name, source_version
)
req = PromotionRequest(
    source_model_name=source_model_name,
    source_version=source_version,
    target_model_name=f"{target_catalog}.models.{model_short_name}",
    serving_endpoint_name=endpoint_name,
    delta_table=delta_table,
    delta_snapshot_version=delta_snapshot_version,
    git_commit_sha=resolved_git_sha,
    evaluation_report_uri=f"mlflow://{source_catalog}/eval/{resolved_git_sha}",
    evaluation_metrics=eval_metrics,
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
