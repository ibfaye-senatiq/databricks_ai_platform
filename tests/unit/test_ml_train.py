import pytest

from ai_platform.data.delta_ops import DeltaSnapshotRef
from ai_platform.ml.features import build_feature_dataset
from ai_platform.ml.train import evaluate_binary_predictions, register_candidate_model


def test_build_feature_dataset() -> None:
    rows = build_feature_dataset(
        [
            {
                "customer_id": "c1",
                "tenure_months": 4,
                "monthly_spend": 100.0,
                "support_tickets_90d": 2,
                "churned": 1,
            }
        ]
    )
    assert rows[0]["spend_per_month_ratio"] == 25.0


def test_register_candidate_model_sets_alias_and_lineage(fake_mlflow_client) -> None:
    metrics = evaluate_binary_predictions([1, 0, 1, 0], [1, 0, 1, 0])
    assert metrics["f1"] == 1.0

    snap = DeltaSnapshotRef(table_name="ai_staging.gold.customer_churn_features", version=12)
    result = register_candidate_model(
        fake_mlflow_client,
        model_uri="runs:/r1/model",
        uc_model_name="ai_staging.models.customer_churn_classifier",
        run_id="r1",
        metrics=metrics,
        delta_snapshot=snap,
        git_commit_sha="abc1234",
    )
    assert result.model_version == "1"
    assert (
        fake_mlflow_client.aliases[("ai_staging.models.customer_churn_classifier", "candidate")]
        == "1"
    )


def test_register_candidate_model_rejects_low_f1(fake_mlflow_client) -> None:
    snap = DeltaSnapshotRef(table_name="ai_staging.gold.customer_churn_features", version=12)
    with pytest.raises(ValueError, match="below registration threshold"):
        register_candidate_model(
            fake_mlflow_client,
            model_uri="runs:/r1/model",
            uc_model_name="ai_staging.models.customer_churn_classifier",
            run_id="r1",
            metrics={"f1": 0.4},
            delta_snapshot=snap,
            git_commit_sha="abc1234",
            min_f1=0.75,
        )
