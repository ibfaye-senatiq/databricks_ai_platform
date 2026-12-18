import pytest

from ai_platform.governance.audit import PromotionAuditRecord
from ai_platform.governance.promotion import (
    HealthCheckResult,
    PromotionRequest,
    promote_model_cross_catalog,
)


def _make_request(
    src_catalog: str = "ai_staging", dst_catalog: str = "ai_prod"
) -> PromotionRequest:
    return PromotionRequest(
        source_model_name=f"{src_catalog}.models.customer_churn_classifier",
        source_version="3",
        target_model_name=f"{dst_catalog}.models.customer_churn_classifier",
        serving_endpoint_name="aiplat-customer_churn_classifier-prod",
        delta_table=f"{src_catalog}.gold.customer_churn_features",
        delta_snapshot_version=19,
        git_commit_sha="deadbeef",
        evaluation_report_uri="mlflow://ai_staging/eval/deadbeef",
        evaluation_metrics={"f1": 0.91},
        approver="alice@example.com",
    )


def test_cross_catalog_promotion_copies_artifact_and_writes_audit(fake_mlflow_client) -> None:
    # Existing v1 champion in ai_prod
    fake_mlflow_client.create_model_version("ai_prod.models.customer_churn_classifier", "s", "r0")
    fake_mlflow_client.set_registered_model_alias(
        "ai_prod.models.customer_churn_classifier", "champion", "1"
    )

    served: list[tuple[str, str, str]] = []
    audits: list[PromotionAuditRecord] = []

    result = promote_model_cross_catalog(
        fake_mlflow_client,
        request=_make_request(),
        update_serving_endpoint=lambda ep, m, v: served.append((ep, m, v)),
        health_check=lambda ep: HealthCheckResult(healthy=True, latency_ms=120.0, details="READY"),
        audit_writer=audits.append,
    )

    assert not result.rolled_back
    assert result.active_champion_version == "2"
    assert fake_mlflow_client.copy_calls == [
        (
            "models:/ai_staging.models.customer_churn_classifier/3",
            "ai_prod.models.customer_churn_classifier",
        )
    ]
    assert (
        fake_mlflow_client.aliases[
            ("ai_prod.models.customer_churn_classifier", "previous-champion")
        ]
        == "1"
    )
    assert (
        fake_mlflow_client.aliases[("ai_prod.models.customer_churn_classifier", "champion")] == "2"
    )
    assert served == [
        ("aiplat-customer_churn_classifier-prod", "ai_prod.models.customer_churn_classifier", "2")
    ]
    assert len(audits) == 1
    assert audits[0].outcome == "PROMOTED"
    assert audits[0].delta_snapshot_version == 19


def test_failed_health_check_triggers_automated_rollback(fake_mlflow_client) -> None:
    fake_mlflow_client.create_model_version("ai_prod.models.customer_churn_classifier", "s", "r0")
    fake_mlflow_client.set_registered_model_alias(
        "ai_prod.models.customer_churn_classifier", "champion", "1"
    )

    served: list[tuple[str, str, str]] = []
    audits: list[PromotionAuditRecord] = []

    result = promote_model_cross_catalog(
        fake_mlflow_client,
        request=_make_request(),
        update_serving_endpoint=lambda ep, m, v: served.append((ep, m, v)),
        health_check=lambda ep: HealthCheckResult(
            healthy=False, latency_ms=5000.0, details="TIMEOUT"
        ),
        audit_writer=audits.append,
    )

    assert result.rolled_back
    assert result.active_champion_version == "1"
    assert (
        fake_mlflow_client.aliases[("ai_prod.models.customer_churn_classifier", "champion")] == "1"
    )
    # First updated to v2, then rolled back to v1
    assert served[-1] == (
        "aiplat-customer_churn_classifier-prod",
        "ai_prod.models.customer_churn_classifier",
        "1",
    )
    assert audits[0].outcome == "ROLLED_BACK"
    assert "TIMEOUT" in (audits[0].rollback_reason or "")


def test_direct_dev_to_prod_promotion_is_blocked(fake_mlflow_client) -> None:
    with pytest.raises(ValueError, match="Direct promotion from ai_dev to ai_prod is forbidden"):
        promote_model_cross_catalog(
            fake_mlflow_client,
            request=_make_request(src_catalog="ai_dev", dst_catalog="ai_prod"),
            update_serving_endpoint=lambda ep, m, v: None,
            health_check=lambda ep: HealthCheckResult(
                healthy=True, latency_ms=50.0, details="READY"
            ),
        )
