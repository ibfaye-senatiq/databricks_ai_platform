# Databricks notebook source
# COMMAND ----------
"""Phase 2 DataOps: Bronze -> Silver -> Gold Delta Lake pipeline with quality gates."""

from ai_platform.data.delta_ops import get_delta_snapshot_version, write_medallion_table
from ai_platform.data.quality import validate_records
from ai_platform.ml.features import build_feature_dataset

dbutils.widgets.text("catalog", "ai_dev")  # noqa: F821
dbutils.widgets.text("environment", "dev")  # noqa: F821
catalog = dbutils.widgets.get("catalog")  # noqa: F821

# Sample Bronze records (replace with Auto Loader / Lakeflow ingestion in production)
raw_records = [
    {
        "customer_id": "c-001",
        "tenure_months": 24,
        "monthly_spend": 120.0,
        "support_tickets_90d": 1,
        "churned": 0,
    },
    {
        "customer_id": "c-002",
        "tenure_months": 3,
        "monthly_spend": 45.0,
        "support_tickets_90d": 5,
        "churned": 1,
    },
    {
        "customer_id": "c-003",
        "tenure_months": 18,
        "monthly_spend": 95.0,
        "support_tickets_90d": 0,
        "churned": 0,
    },
    {
        "customer_id": "c-004",
        "tenure_months": 2,
        "monthly_spend": 30.0,
        "support_tickets_90d": 4,
        "churned": 1,
    },
]

report = validate_records(
    raw_records,
    dataset_name=f"{catalog}.bronze.customer_events",
    required_columns=["customer_id", "tenure_months", "monthly_spend", "churned"],
    unique_key="customer_id",
    numeric_bounds={"monthly_spend": (0.0, 100000.0), "tenure_months": (0, 600)},
)
report.raise_for_failures()

gold_rows = build_feature_dataset(raw_records)
gold_table = f"{catalog}.gold.customer_churn_features"
write_medallion_table(spark.createDataFrame(gold_rows), gold_table, mode="overwrite")  # noqa: F821
snapshot = get_delta_snapshot_version(spark, gold_table)  # noqa: F821
print(f"Wrote {gold_table} at Delta snapshot version {snapshot.version}")
