from ai_platform.genai.evaluation import (
    GenerationMetrics,
    LatencyCostMetrics,
    RetrievalMetrics,
    SafetyMetrics,
    evaluate_rag_gate,
)
from ai_platform.genai.rag_model import EnterpriseRAGChain


def test_rag_evaluation_4d_gate_passes() -> None:
    report = evaluate_rag_gate(
        retrieval=RetrievalMetrics(context_precision=0.85, context_recall=0.82),
        generation=GenerationMetrics(faithfulness=0.92, answer_relevance=0.88),
        safety=SafetyMetrics(pii_leakage_rate=0.0, toxicity_rate=0.0),
        latency_cost=LatencyCostMetrics(p95_latency_ms=1800.0, avg_tokens_per_query=900.0),
    )
    assert report.passed
    assert all(report.dimension_pass.values())


def test_rag_evaluation_4d_gate_isolates_failing_dimensions() -> None:
    report = evaluate_rag_gate(
        retrieval=RetrievalMetrics(context_precision=0.50, context_recall=0.85),
        generation=GenerationMetrics(faithfulness=0.92, answer_relevance=0.88),
        safety=SafetyMetrics(pii_leakage_rate=0.05, toxicity_rate=0.0),
        latency_cost=LatencyCostMetrics(p95_latency_ms=4200.0, avg_tokens_per_query=900.0),
    )
    assert not report.passed
    assert report.dimension_pass == {
        "retrieval": False,
        "generation": True,
        "safety": False,
        "latency_cost": False,
    }


def test_enterprise_rag_chain_uses_registered_prompt() -> None:
    chain = EnterpriseRAGChain(
        retriever=lambda q, k: ["Private Link is required in prod."],
        generator=lambda prompt: f"ANSWER: {prompt.splitlines()[-1]}",
        prompt_uri="prompts:/ai_staging.genai.enterprise_rag_prompt/1",
        prompt_loader=lambda uri: "Context:\n{context}\nQ: {question}",
    )
    res = chain.invoke("Is Private Link required?")
    assert res.prompt_uri == "prompts:/ai_staging.genai.enterprise_rag_prompt/1"
    assert "Is Private Link required?" in res.answer
