"""Deterministic feature transformations for the classical ML reference workload."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

FEATURE_COLUMNS: tuple[str, ...] = (
    "tenure_months",
    "monthly_spend",
    "support_tickets_90d",
    "spend_per_month_ratio",
)


def build_feature_row(raw_record: dict[str, Any]) -> dict[str, float | int | str]:
    """Transform a raw customer record into a model-ready feature dictionary."""
    tenure = max(int(raw_record["tenure_months"]), 1)
    monthly_spend = float(raw_record["monthly_spend"])
    tickets = int(raw_record["support_tickets_90d"])

    return {
        "customer_id": str(raw_record["customer_id"]),
        "tenure_months": tenure,
        "monthly_spend": monthly_spend,
        "support_tickets_90d": tickets,
        "spend_per_month_ratio": round(monthly_spend / tenure, 4),
        "churned": int(raw_record["churned"]),
    }


def build_feature_dataset(raw_records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return [build_feature_row(record) for record in raw_records]
