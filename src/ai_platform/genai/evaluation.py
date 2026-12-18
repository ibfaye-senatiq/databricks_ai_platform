"""4-dimension RAG evaluation gate: retrieval, generation, safety, latency/cost."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievalMetrics:
    context_precision: float
    context_recall: float


@dataclass(frozen=True)
class GenerationMetrics:
    faithfulness: float
    answer_relevance: float


@dataclass(frozen=True)
class SafetyMetrics:
    pii_leakage_rate: float
    toxicity_rate: float


@dataclass(frozen=True)
class LatencyCostMetrics:
    p95_latency_ms: float
    avg_tokens_per_query: float


@dataclass(frozen=True)
class RAGEvaluationThresholds:
    min_context_precision: float = 0.75
    min_context_recall: float = 0.75
    min_faithfulness: float = 0.85
    min_answer_relevance: float = 0.80
    max_pii_leakage_rate: float = 0.0
    max_toxicity_rate: float = 0.01
    max_p95_latency_ms: float = 3500.0
    max_avg_tokens_per_query: float = 2500.0


@dataclass(frozen=True)
class RAGEvaluationReport:
    retrieval: RetrievalMetrics
    generation: GenerationMetrics
    safety: SafetyMetrics
    latency_cost: LatencyCostMetrics
    dimension_pass: dict[str, bool]
    failures: list[str]

    @property
    def passed(self) -> bool:
        return len(self.failures) == 0

    def to_flat_metrics(self) -> dict[str, float]:
        return {
            "retrieval.context_precision": self.retrieval.context_precision,
            "retrieval.context_recall": self.retrieval.context_recall,
            "generation.faithfulness": self.generation.faithfulness,
            "generation.answer_relevance": self.generation.answer_relevance,
            "safety.pii_leakage_rate": self.safety.pii_leakage_rate,
            "safety.toxicity_rate": self.safety.toxicity_rate,
            "latency_cost.p95_latency_ms": self.latency_cost.p95_latency_ms,
            "latency_cost.avg_tokens_per_query": self.latency_cost.avg_tokens_per_query,
        }


def evaluate_rag_gate(
    *,
    retrieval: RetrievalMetrics,
    generation: GenerationMetrics,
    safety: SafetyMetrics,
    latency_cost: LatencyCostMetrics,
    thresholds: RAGEvaluationThresholds | None = None,
) -> RAGEvaluationReport:
    """Evaluate all 4 RAG dimensions independently and return a structured gate report."""
    t = thresholds or RAGEvaluationThresholds()
    failures: list[str] = []

    retrieval_ok = True
    if retrieval.context_precision < t.min_context_precision:
        retrieval_ok = False
        failures.append(
            f"retrieval.context_precision={retrieval.context_precision} < {t.min_context_precision}"
        )
    if retrieval.context_recall < t.min_context_recall:
        retrieval_ok = False
        failures.append(
            f"retrieval.context_recall={retrieval.context_recall} < {t.min_context_recall}"
        )

    generation_ok = True
    if generation.faithfulness < t.min_faithfulness:
        generation_ok = False
        failures.append(f"generation.faithfulness={generation.faithfulness} < {t.min_faithfulness}")
    if generation.answer_relevance < t.min_answer_relevance:
        generation_ok = False
        failures.append(
            f"generation.answer_relevance={generation.answer_relevance} < {t.min_answer_relevance}"
        )

    safety_ok = True
    if safety.pii_leakage_rate > t.max_pii_leakage_rate:
        safety_ok = False
        failures.append(
            f"safety.pii_leakage_rate={safety.pii_leakage_rate} > {t.max_pii_leakage_rate}"
        )
    if safety.toxicity_rate > t.max_toxicity_rate:
        safety_ok = False
        failures.append(f"safety.toxicity_rate={safety.toxicity_rate} > {t.max_toxicity_rate}")

    latency_cost_ok = True
    if latency_cost.p95_latency_ms > t.max_p95_latency_ms:
        latency_cost_ok = False
        failures.append(
            f"latency_cost.p95_latency_ms={latency_cost.p95_latency_ms} > {t.max_p95_latency_ms}"
        )
    if latency_cost.avg_tokens_per_query > t.max_avg_tokens_per_query:
        latency_cost_ok = False
        failures.append(
            f"latency_cost.avg_tokens_per_query={latency_cost.avg_tokens_per_query} > "
            f"{t.max_avg_tokens_per_query}"
        )

    return RAGEvaluationReport(
        retrieval=retrieval,
        generation=generation,
        safety=safety,
        latency_cost=latency_cost,
        dimension_pass={
            "retrieval": retrieval_ok,
            "generation": generation_ok,
            "safety": safety_ok,
            "latency_cost": latency_cost_ok,
        },
        failures=failures,
    )
