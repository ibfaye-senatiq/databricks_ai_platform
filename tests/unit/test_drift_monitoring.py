import pytest

from ai_platform.ml.monitoring import DriftThresholds, compute_psi, evaluate_drift


def test_compute_psi_zero_for_identical_distributions() -> None:
    assert compute_psi([0.25, 0.25, 0.25, 0.25], [0.25, 0.25, 0.25, 0.25]) == 0.0


def test_compute_psi_rejects_mismatched_lengths() -> None:
    with pytest.raises(ValueError, match="equal and non-empty"):
        compute_psi([0.5, 0.5], [1.0])


def test_evaluate_drift_no_retrain_when_stable() -> None:
    report = evaluate_drift(
        feature_distributions={"monthly_spend": ([0.4, 0.4, 0.2], [0.42, 0.38, 0.20])},
        baseline_f1=0.90,
        current_f1=0.88,
    )
    assert not report.should_retrain
    assert report.reasons == []


def test_evaluate_drift_triggers_retrain_on_psi_and_f1_drop() -> None:
    report = evaluate_drift(
        feature_distributions={"tenure_months": ([0.7, 0.2, 0.1], [0.2, 0.3, 0.5])},
        baseline_f1=0.90,
        current_f1=0.80,
        thresholds=DriftThresholds(max_psi=0.20, max_f1_drop=0.05),
    )
    assert report.should_retrain
    assert any("feature_drift:tenure_months" in r for r in report.reasons)
    assert any("metric_drop:f1" in r for r in report.reasons)
