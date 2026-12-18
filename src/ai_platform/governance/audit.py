"""Immutable promotion audit trail model linking Delta, Git, prompt/model, eval, and approval."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

PromotionOutcome = Literal["PROMOTED", "ROLLED_BACK"]


@dataclass(frozen=True)
class PromotionAuditRecord:
    """Append-only audit record written to `governance.model_promotions` (delta.appendOnly=true)."""

    audit_id: str
    source_model_uri: str
    target_model_name: str
    target_model_version: str
    previous_champion_version: str | None
    prompt_registry_uri: str | None
    delta_table: str
    delta_snapshot_version: int
    git_commit_sha: str
    evaluation_report_uri: str
    evaluation_metrics: dict[str, float]
    approver: str
    outcome: PromotionOutcome
    rollback_reason: str | None = None
    recorded_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_row(self) -> dict[str, Any]:
        return {
            "audit_id": self.audit_id,
            "source_model_uri": self.source_model_uri,
            "target_model_name": self.target_model_name,
            "target_model_version": self.target_model_version,
            "previous_champion_version": self.previous_champion_version,
            "prompt_registry_uri": self.prompt_registry_uri,
            "delta_table": self.delta_table,
            "delta_snapshot_version": self.delta_snapshot_version,
            "git_commit_sha": self.git_commit_sha,
            "evaluation_report_uri": self.evaluation_report_uri,
            "evaluation_metrics_json": json.dumps(self.evaluation_metrics, sort_keys=True),
            "approver": self.approver,
            "outcome": self.outcome,
            "rollback_reason": self.rollback_reason,
            "recorded_at_utc": self.recorded_at_utc,
        }


def append_audit_record(spark: Any, audit_table: str, record: PromotionAuditRecord) -> None:
    """Append an immutable audit record to the Delta append-only audit table."""
    df = spark.createDataFrame([record.to_row()])
    df.write.format("delta").mode("append").saveAsTable(audit_table)
