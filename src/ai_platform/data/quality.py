"""Declarative data quality checks for Bronze -> Silver -> Gold pipelines."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class QualityCheckResult:
    check_name: str
    passed: bool
    details: str


@dataclass(frozen=True)
class QualityReport:
    dataset_name: str
    results: list[QualityCheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results)

    def raise_for_failures(self) -> None:
        failures = [r for r in self.results if not r.passed]
        if failures:
            summary = "; ".join(f"{f.check_name}: {f.details}" for f in failures)
            raise ValueError(f"Data quality failed for '{self.dataset_name}': {summary}")


def validate_records(
    records: Sequence[dict[str, Any]],
    *,
    dataset_name: str,
    required_columns: Sequence[str],
    unique_key: str | None = None,
    numeric_bounds: dict[str, tuple[float, float]] | None = None,
    min_rows: int = 1,
) -> QualityReport:
    """Run deterministic data quality assertions over tabular records."""
    results: list[QualityCheckResult] = []

    row_count = len(records)
    results.append(
        QualityCheckResult(
            check_name="min_rows",
            passed=row_count >= min_rows,
            details=f"rows={row_count}, required>={min_rows}",
        )
    )

    for col in required_columns:
        null_count = sum(1 for row in records if row.get(col) is None or row.get(col) == "")
        results.append(
            QualityCheckResult(
                check_name=f"non_null:{col}",
                passed=null_count == 0,
                details=f"nulls={null_count}",
            )
        )

    if unique_key is not None:
        keys = [row.get(unique_key) for row in records]
        duplicates = len(keys) - len(set(keys))
        results.append(
            QualityCheckResult(
                check_name=f"unique:{unique_key}",
                passed=duplicates == 0,
                details=f"duplicates={duplicates}",
            )
        )

    for col, (low, high) in (numeric_bounds or {}).items():
        out_of_bounds = sum(
            1 for row in records if row.get(col) is None or not (low <= float(row[col]) <= high)
        )
        results.append(
            QualityCheckResult(
                check_name=f"bounds:{col}",
                passed=out_of_bounds == 0,
                details=f"out_of_bounds={out_of_bounds} outside [{low}, {high}]",
            )
        )

    return QualityReport(dataset_name=dataset_name, results=results)
