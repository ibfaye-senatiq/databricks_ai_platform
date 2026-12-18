# Databricks notebook source
# COMMAND ----------
"""Phase 3 GenAIOps: Upstream PII redaction & deterministic chunking with Delta CDF."""

from dataclasses import asdict

from ai_platform.data.delta_ops import get_delta_snapshot_version, write_medallion_table
from ai_platform.genai.chunking import chunk_document

dbutils.widgets.text("catalog", "ai_dev")  # noqa: F821
catalog = dbutils.widgets.get("catalog")  # noqa: F821

# Sample enterprise knowledge documents (replace with UC Volume ingestion in production)
raw_docs = [
    {
        "doc_id": "policy-001",
        "source_uri": "volumes/knowledge/security_policy.md",
        "text": (
            "All production Databricks workspaces enforce VNet injection and Private Link. "
            "For escalation contact secops@example.com or 555-019-2834."
        ),
    },
    {
        "doc_id": "policy-002",
        "source_uri": "volumes/knowledge/promotion_policy.md",
        "text": (
            "Models are trained once and promoted across catalogs using "
            "MlflowClient.copy_model_version(). "
            "Production serving endpoints only read @champion from ai_prod."
        ),
    },
]

all_chunks = []
for doc in raw_docs:
    chunks = chunk_document(
        doc_id=doc["doc_id"],
        text=doc["text"],
        source_uri=doc["source_uri"],
        enforce_pii_redaction=True,
    )
    all_chunks.extend(asdict(c) for c in chunks)

chunks_table = f"{catalog}.genai.knowledge_chunks"
write_medallion_table(
    spark.createDataFrame(all_chunks),  # noqa: F821
    chunks_table,
    mode="overwrite",
    enable_cdf=True,
)
snapshot = get_delta_snapshot_version(spark, chunks_table)  # noqa: F821
print(
    f"Indexed {len(all_chunks)} PII-redacted chunks into {chunks_table} "
    f"(version={snapshot.version})"
)
