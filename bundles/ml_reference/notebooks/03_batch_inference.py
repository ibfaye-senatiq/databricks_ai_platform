# Databricks notebook source
# COMMAND ----------
"""Phase 2 MLOps: Batch inference strictly reading @champion from this environment's catalog."""

import mlflow

from ai_platform.data.delta_ops import write_medallion_table
from ai_platform.ml.features import FEATURE_COLUMNS

dbutils.widgets.text("catalog", "ai_dev")  # noqa: F821
catalog = dbutils.widgets.get("catalog")  # noqa: F821

mlflow.set_registry_uri("databricks-uc")
model_uri = f"models:/{catalog}.models.customer_churn_classifier@champion"
model = mlflow.pyfunc.load_model(model_uri)

features_pdf = spark.table(f"{catalog}.gold.customer_churn_features").toPandas()  # noqa: F821
features_pdf["predicted_churn"] = model.predict(features_pdf[list(FEATURE_COLUMNS)])

output_table = f"{catalog}.gold.customer_churn_predictions"
write_medallion_table(spark.createDataFrame(features_pdf), output_table, mode="overwrite")  # noqa: F821
print(f"Scored {len(features_pdf)} records using {model_uri} -> {output_table}")
