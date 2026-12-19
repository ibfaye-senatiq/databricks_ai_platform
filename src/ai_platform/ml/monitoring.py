"""Phase 6 MLOps: Lightweight drift detection & retraining trigger logic.

Designed to pair with Databricks Lakehouse Monitoring metrics tables without
introducing heavy runtime dependencies into unit tests or CI.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class DriftThresholds:
    max_psi: float = 0.20
    max_f1_drop: float = 0.05


@dataclass(frozen=True)
class DriftReport:
    psi_by_feature: dict[str, float] = field(default_factory=dict)
    baseline_f1: float | None = None
    current_f1: float | None = None
    reasons: list[str] = field(default_factory=list)

    @property
    def should_retrain(self) -> bool:
        return len(self.reasons) > 0


def compute_psi(
    expected_proportions: Sequence[float],
    actual_proportions: Sequence[float],
    *,
    epsilon: float = 1e-6,
) -> float:
    """Compute Population Stability Index (PSI) between baseline and current bin distributions."""
    if len(expected_proportions) != len(actual_proportions) or not expected_proportions:
        raise ValueError("expected_proportions and actual_proportions must be equal and non-empty")

    psi = 0.0
    for exp_p, act_p in zip(expected_proportions, actual_proportions, strict=True):
        e = max(float(exp_p), epsilon)
        a = max(float(act_p), epsilon)
        psi += (a - e) * math.log(a / e)
    return round(psi, 4)


def evaluate_drift(
    *,
    feature_distributions: Mapping[str, tuple[Sequence[float], Sequence[float]]],
    baseline_f1: float | None = None,
    current_f1: float | None = None,
    thresholds: DriftThresholds | None = None,
) -> DriftReport:
    """Evaluate feature PSI and model F1 drop to decide whether retraining should trigger."""
    t = thresholds or DriftThresholds()
    psi_by_feature: dict[str, float] = {}
    reasons: list[str] = []

    for feature_name, (expected, actual) in feature_distributions.items():
        psi = compute_psi(expected, actual)
        psi_by_feature[feature_name] = psi
        if psi >= t.max_psi:
            reasons.append(f"feature_drift:{feature_name} psi={psi:.4f} >= {t.max_psi:.4f}")

    if baseline_f1 is not None and current_f1 is not None:
        drop = round(baseline_f1 - current_f1, 4)
        if drop > t.max_f1_drop:
            reasons.append(
                f"metric_drop:f1 dropped {drop:.4f} ({baseline_f1:.4f} -> {current_f1:.4f}, "
                f"max={t.max_f1_drop:.4f})"
            )

    return DriftReport(
        psi_by_feature=psi_by_feature,
        baseline_f1=baseline_f1,
        current_f1=current_f1,
        reasons=reasons,
    )
