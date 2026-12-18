"""Delta Lake Medallion helpers: ACID merges, CDF enablement, and snapshot version capture."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DeltaSnapshotRef:
    """Captures an immutable Delta table snapshot version for lineage and audit trails."""

    table_name: str
    version: int

    def as_dict(self) -> dict[str, Any]:
        return {"table_name": self.table_name, "version": self.version}


def get_delta_snapshot_version(spark: Any, table_name: str) -> DeltaSnapshotRef:
    """Return the latest committed Delta table version from DESCRIBE HISTORY."""
    history = spark.sql(f"DESCRIBE HISTORY {table_name} LIMIT 1").collect()
    if not history:
        raise ValueError(f"No Delta commit history found for table '{table_name}'")
    return DeltaSnapshotRef(table_name=table_name, version=int(history[0]["version"]))


def write_medallion_table(
    df: Any,
    table_name: str,
    *,
    mode: str = "overwrite",
    enable_cdf: bool = False,
    merge_schema: bool = False,
) -> None:
    """Write a Spark DataFrame to a Unity Catalog Delta table with optional CDF."""
    writer = df.write.format("delta").mode(mode)
    if merge_schema:
        writer = writer.option("mergeSchema", "true")
    if enable_cdf:
        writer = writer.option("delta.enableChangeDataFeed", "true")
    writer.saveAsTable(table_name)
