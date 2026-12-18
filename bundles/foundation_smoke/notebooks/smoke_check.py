# Databricks notebook source
# COMMAND ----------
"""Phase 1 Foundation Smoke Check: verifies UC catalog access and runtime identity."""

dbutils.widgets.text("catalog", "ai_dev")  # noqa: F821
dbutils.widgets.text("environment", "dev")  # noqa: F821

catalog = dbutils.widgets.get("catalog")  # noqa: F821
environment = dbutils.widgets.get("environment")  # noqa: F821

spark.sql(f"USE CATALOG {catalog}")  # noqa: F821
schemas = [row.databaseName for row in spark.sql("SHOW SCHEMAS").collect()]  # noqa: F821
print(f"[{environment}] Connected to Unity Catalog '{catalog}'. Schemas: {schemas}")
