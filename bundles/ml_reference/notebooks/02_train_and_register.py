# Databricks notebook source
# COMMAND ----------
"""Phase 2 MLOps: Train model once and register immutable @candidate artifact in UC."""

import mlflow
from mlflow import MlflowClient
from sklearn.linear_model import LogisticRegression

from ai_platform.data.delta_ops import get_delta_snapshot_version
from ai_platform.ml.features import FEATURE_COLUMNS
from ai_platform.ml.train import evaluate_binary_predictions, register_candidate_model

dbutils.widgets.text("catalog", "ai_dev")  # noqa: F821
dbutils.widgets.text("environment", "dev")  # noqa: F821
dbutils.widgets.text("git_commit_sha", "local-dev")  # noqa: F821

catalog = dbutils.widgets.get("catalog")  # noqa: F821
git_commit_sha = dbutils.widgets.get("git_commit_sha")  # noqa: F821

gold_table = f"{catalog}.gold.customer_churn_features"
uc_model_name = f"{catalog}.models.customer_churn_classifier"

mlflow.set_registry_uri("databricks-uc")
snapshot = get_delta_snapshot_version(spark, gold_table)  # noqa: F821
pdf = spark.table(gold_table).toPandas()  # noqa: F821

X = pdf[list(FEATURE_COLUMNS)]
y = pdf["churned"].astype(int)

with mlflow.start_run(run_name="churn-logreg-candidate") as run:
    clf = LogisticRegression(random_state=42).fit(X, y)
    preds = [int(p) for p in clf.predict(X)]
    metrics = evaluate_binary_predictions(y.tolist(), preds)

    mlflow.log_metrics(metrics)
    mlflow.set_tags(
        {
            "git_commit_sha": git_commit_sha,
            "delta_table": snapshot.table_name,
            "delta_snapshot_version": str(snapshot.version),
        }
    )
    model_info = mlflow.sklearn.log_model(clf, artifact_path="model", input_example=X.head(2))

result = register_candidate_model(
    MlflowClient(),
    model_uri=model_info.model_uri,
    uc_model_name=uc_model_name,
    run_id=run.info.run_id,
    metrics=metrics,
    delta_snapshot=snapshot,
    git_commit_sha=git_commit_sha,
)
print(
    f"Registered {result.model_name} v{result.model_version} "
    f"(@candidate) - metrics={result.metrics}"
)
