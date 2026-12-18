"""Cross-catalog immutable model promotion, serving update, health check, and automated rollback."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ai_platform.governance.audit import PromotionAuditRecord


@dataclass(frozen=True)
class PromotionRequest:
    source_model_name: str  # e.g. ai_staging.models.customer_churn_classifier
    source_version: str
    target_model_name: str  # e.g. ai_prod.models.customer_churn_classifier
    serving_endpoint_name: str
    delta_table: str
    delta_snapshot_version: int
    git_commit_sha: str
    evaluation_report_uri: str
    evaluation_metrics: dict[str, float]
    approver: str
    prompt_registry_uri: str | None = None


@dataclass(frozen=True)
class HealthCheckResult:
    healthy: bool
    latency_ms: float
    details: str


@dataclass(frozen=True)
class PromotionResult:
    promoted_version: str
    active_champion_version: str | None
    rolled_back: bool
    audit_record: PromotionAuditRecord


def _validate_target_catalog_isolation(source_model_name: str, target_model_name: str) -> None:
    """Ensure prod never serves directly from dev/staging catalogs."""
    src_catalog = source_model_name.split(".")[0]
    dst_catalog = target_model_name.split(".")[0]
    if dst_catalog == "ai_prod" and src_catalog == "ai_dev":
        raise ValueError(
            "Direct promotion from ai_dev to ai_prod is forbidden; promote via ai_staging first."
        )


def _get_alias_version(mlflow_client: Any, model_name: str, alias: str) -> str | None:
    try:
        mv = mlflow_client.get_model_version_by_alias(model_name, alias)
        return str(mv.version)
    except Exception:
        return None


def promote_model_cross_catalog(
    mlflow_client: Any,
    *,
    request: PromotionRequest,
    update_serving_endpoint: Callable[[str, str, str], None],
    health_check: Callable[[str], HealthCheckResult],
    audit_writer: Callable[[PromotionAuditRecord], None] | None = None,
) -> PromotionResult:
    """Promote an immutable model version across UC catalogs with health check and rollback.

    Steps:
    1. Copy immutable artifact via `MlflowClient.copy_model_version()` into target catalog.
    2. Record existing `@champion` in target catalog as `@previous-champion`.
    3. Point `@champion` in target catalog to the newly copied version.
    4. Update the target Model Serving endpoint (strictly bound to target catalog).
    5. Run live health check; on failure, roll back `@champion` and serving endpoint automatically.
    6. Emit an immutable PromotionAuditRecord.
    """
    _validate_target_catalog_isolation(request.source_model_name, request.target_model_name)

    source_uri = f"models:/{request.source_model_name}/{request.source_version}"
    copied_mv = mlflow_client.copy_model_version(
        src_model_uri=source_uri,
        dst_name=request.target_model_name,
    )
    target_version = str(copied_mv.version)

    previous_champion = _get_alias_version(mlflow_client, request.target_model_name, "champion")
    if previous_champion is not None:
        mlflow_client.set_registered_model_alias(
            request.target_model_name, "previous-champion", previous_champion
        )

    mlflow_client.set_registered_model_alias(request.target_model_name, "champion", target_version)
    update_serving_endpoint(
        request.serving_endpoint_name, request.target_model_name, target_version
    )

    health = health_check(request.serving_endpoint_name)
    if health.healthy:
        audit_record = PromotionAuditRecord(
            audit_id=str(uuid.uuid4()),
            source_model_uri=source_uri,
            target_model_name=request.target_model_name,
            target_model_version=target_version,
            previous_champion_version=previous_champion,
            prompt_registry_uri=request.prompt_registry_uri,
            delta_table=request.delta_table,
            delta_snapshot_version=request.delta_snapshot_version,
            git_commit_sha=request.git_commit_sha,
            evaluation_report_uri=request.evaluation_report_uri,
            evaluation_metrics=request.evaluation_metrics,
            approver=request.approver,
            outcome="PROMOTED",
        )
        if audit_writer is not None:
            audit_writer(audit_record)
        return PromotionResult(
            promoted_version=target_version,
            active_champion_version=target_version,
            rolled_back=False,
            audit_record=audit_record,
        )

    # Automated rollback on failed post-deployment health check
    if previous_champion is not None:
        mlflow_client.set_registered_model_alias(
            request.target_model_name, "champion", previous_champion
        )
        update_serving_endpoint(
            request.serving_endpoint_name, request.target_model_name, previous_champion
        )
    else:
        mlflow_client.delete_registered_model_alias(request.target_model_name, "champion")

    audit_record = PromotionAuditRecord(
        audit_id=str(uuid.uuid4()),
        source_model_uri=source_uri,
        target_model_name=request.target_model_name,
        target_model_version=target_version,
        previous_champion_version=previous_champion,
        prompt_registry_uri=request.prompt_registry_uri,
        delta_table=request.delta_table,
        delta_snapshot_version=request.delta_snapshot_version,
        git_commit_sha=request.git_commit_sha,
        evaluation_report_uri=request.evaluation_report_uri,
        evaluation_metrics=request.evaluation_metrics,
        approver=request.approver,
        outcome="ROLLED_BACK",
        rollback_reason=f"Health check failed ({health.latency_ms:.1f}ms): {health.details}",
    )
    if audit_writer is not None:
        audit_writer(audit_record)

    return PromotionResult(
        promoted_version=target_version,
        active_champion_version=previous_champion,
        rolled_back=True,
        audit_record=audit_record,
    )
