"""RAG pipeline using native MLflow Tracing and MLflow Prompt Registry.

Safety guardrails, rate limiting, fallback routing, and payload logging are enforced
centrally at Databricks AI Gateway (see bundles/promotion_and_serving/),
not duplicated in application Python code.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

try:
    import mlflow
except ImportError:  # pragma: no cover - allows unit testing without heavy runtime deps
    mlflow = None


def _trace(
    name: str, span_type: str = "CHAIN"
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Use native mlflow.trace when available; no-op fallback for minimal local unit tests."""
    if mlflow is not None and hasattr(mlflow, "trace"):
        return mlflow.trace(name=name, span_type=span_type)

    def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        return fn

    return _decorator


@dataclass(frozen=True)
class RAGResponse:
    answer: str
    contexts: list[str]
    prompt_uri: str


class EnterpriseRAGChain:
    """Thin RAG orchestrator backed by AI Search, MLflow Prompt Registry, and AI Gateway."""

    def __init__(
        self,
        *,
        retriever: Callable[[str, int], list[str]],
        generator: Callable[[str], str],
        prompt_uri: str,
        prompt_loader: Callable[[str], str] | None = None,
        top_k: int = 4,
    ) -> None:
        self._retriever = retriever
        self._generator = generator
        self.prompt_uri = prompt_uri
        self._prompt_loader = prompt_loader or self._load_from_mlflow_prompt_registry
        self._top_k = top_k

    @staticmethod
    def _load_from_mlflow_prompt_registry(prompt_uri: str) -> str:
        if mlflow is None or not hasattr(mlflow, "genai"):
            raise RuntimeError("mlflow.genai Prompt Registry is required to load prompt URIs")
        prompt = mlflow.genai.load_prompt(prompt_uri)
        return str(prompt.template)

    @_trace(name="ai_search_retrieve", span_type="RETRIEVER")
    def retrieve(self, question: str) -> list[str]:
        return self._retriever(question, self._top_k)

    @_trace(name="render_registered_prompt", span_type="CHAIN")
    def render_prompt(self, question: str, contexts: list[str]) -> str:
        template = self._prompt_loader(self.prompt_uri)
        context_block = "\n\n".join(f"[{i + 1}] {c}" for i, c in enumerate(contexts))
        return template.format(context=context_block, question=question)

    @_trace(name="ai_gateway_generate", span_type="LLM")
    def generate(self, rendered_prompt: str) -> str:
        return self._generator(rendered_prompt)

    @_trace(name="rag_pipeline", span_type="CHAIN")
    def invoke(self, question: str) -> RAGResponse:
        contexts = self.retrieve(question)
        rendered = self.render_prompt(question, contexts)
        answer = self.generate(rendered)
        return RAGResponse(answer=answer, contexts=contexts, prompt_uri=self.prompt_uri)
