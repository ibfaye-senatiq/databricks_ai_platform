# Databricks notebook source
# COMMAND ----------
"""Phase 3 GenAIOps: Sync PII-redacted Delta CDF chunks to Databricks AI Search."""

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.vectorsearch import (
    DeltaSyncVectorIndexSpecRequest,
    EmbeddingSourceColumn,
    PipelineType,
    VectorIndexType,
)

dbutils.widgets.text("catalog", "ai_dev")  # noqa: F821
dbutils.widgets.text("ai_search_endpoint", "ai-search-dev")  # noqa: F821

catalog = dbutils.widgets.get("catalog")  # noqa: F821
endpoint_name = dbutils.widgets.get("ai_search_endpoint")  # noqa: F821

source_table = f"{catalog}.genai.knowledge_chunks"
index_name = f"{catalog}.genai.knowledge_chunks_ai_search_idx"

w = WorkspaceClient()
existing = {idx.name for idx in w.vector_search_indexes.list_indexes(endpoint_name=endpoint_name)}

if index_name not in existing:
    w.vector_search_indexes.create_index(
        name=index_name,
        endpoint_name=endpoint_name,
        primary_key="chunk_id",
        index_type=VectorIndexType.DELTA_SYNC,
        delta_sync_index_spec=DeltaSyncVectorIndexSpecRequest(
            source_table=source_table,
            pipeline_type=PipelineType.TRIGGERED,
            embedding_source_columns=[
                EmbeddingSourceColumn(
                    name="content",
                    embedding_model_endpoint_name="databricks-gte-large-en",
                )
            ],
        ),
    )
    print(f"Created AI Search Delta Sync Index: {index_name}")
else:
    w.vector_search_indexes.sync_index(index_name=index_name)
    print(f"Triggered AI Search sync for index: {index_name}")
