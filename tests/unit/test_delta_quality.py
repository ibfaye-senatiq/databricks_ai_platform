import pytest

from ai_platform.data.delta_ops import get_delta_snapshot_version
from ai_platform.data.quality import validate_records


def test_get_delta_snapshot_version(fake_spark) -> None:
    snap = get_delta_snapshot_version(fake_spark, "ai_dev.gold.customer_churn_features")
    assert snap.table_name == "ai_dev.gold.customer_churn_features"
    assert snap.version == 42


def test_validate_records_passes_clean_data() -> None:
    rows = [
        {"customer_id": "c1", "monthly_spend": 50.0},
        {"customer_id": "c2", "monthly_spend": 120.0},
    ]
    report = validate_records(
        rows,
        dataset_name="ai_dev.bronze.customers",
        required_columns=["customer_id", "monthly_spend"],
        unique_key="customer_id",
        numeric_bounds={"monthly_spend": (0.0, 500.0)},
    )
    assert report.passed
    report.raise_for_failures()


def test_validate_records_detects_duplicates_nulls_and_bounds() -> None:
    rows = [
        {"customer_id": "c1", "monthly_spend": -5.0},
        {"customer_id": "c1", "monthly_spend": None},
    ]
    report = validate_records(
        rows,
        dataset_name="ai_dev.bronze.customers",
        required_columns=["customer_id", "monthly_spend"],
        unique_key="customer_id",
        numeric_bounds={"monthly_spend": (0.0, 500.0)},
    )
    assert not report.passed
    with pytest.raises(ValueError, match="Data quality failed"):
        report.raise_for_failures()
