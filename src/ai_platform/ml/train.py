"""MLOps training and Unity Catalog model registration (immutable candidate artifacts)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ai_platform.data.delta_ops import DeltaSnapshotRef


@dataclass(frozen=True)
class TrainingResult:
    model_name: str
    model_version: str
    run_id: str
    metrics: dict[str, float]
    delta_snapshot: DeltaSnapshotRef
    git_commit_sha: str


def evaluate_binary_predictions(
    y_true: list[int],
    y_pred: list[int],
) -> dict[str, float]:
    """Compute lightweight accuracy, precision, recall, and F1 without heavy runtime coupling."""
    if len(y_true) != len(y_pred) or not y_true:
        raise ValueError("y_true and y_pred must be non-empty sequences of equal length")

    tp = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == 1 and yp == 1)
    fp = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == 0 and yp == 1)
    fn = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == 1 and yp == 0)
    correct = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == yp)

    accuracy = correct / len(y_true)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return {
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def register_candidate_model(
    mlflow_client: Any,
    *,
    model_uri: str,
    uc_model_name: str,
    run_id: str,
    metrics: dict[str, float],
    delta_snapshot: DeltaSnapshotRef,
    git_commit_sha: str,
    min_f1: float = 0.70,
) -> TrainingResult:
    """Register an immutable UC model version tagged with Delta & Git lineage and @candidate."""
    if metrics.get("f1", 0.0) < min_f1:
        raise ValueError(
            f"Model F1={metrics.get('f1', 0.0):.4f} below registration threshold {min_f1:.4f}"
        )

    if hasattr(mlflow_client, "create_registered_model"):
        try:
            mlflow_client.create_registered_model(uc_model_name)
        except Exception as exc:
            if "RESOURCE_ALREADY_EXISTS" not in str(exc):
                raise

    mv = mlflow_client.create_model_version(
        name=uc_model_name,
        source=model_uri,
        run_id=run_id,
        tags={
            "git_commit_sha": git_commit_sha,
            "delta_table": delta_snapshot.table_name,
            "delta_snapshot_version": str(delta_snapshot.version),
        },
    )
    mlflow_client.set_registered_model_alias(uc_model_name, "candidate", str(mv.version))

    return TrainingResult(
        model_name=uc_model_name,
        model_version=str(mv.version),
        run_id=run_id,
        metrics=metrics,
        delta_snapshot=delta_snapshot,
        git_commit_sha=git_commit_sha,
    )
