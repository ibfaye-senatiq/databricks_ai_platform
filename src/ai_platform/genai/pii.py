"""Upstream PII detection and redaction prior to chunking and AI Search indexing.

Uses fast regex patterns by default (suitable for local unit tests and structured
patterns) and supports a pluggable ``custom_redactor`` hook for Microsoft Presidio
or Databricks native ``ai_mask()`` outputs in production pipelines.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "SSN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "PHONE": re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"),
    "CREDIT_CARD": re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"),
}

DEFAULT_PRESIDIO_ENTITIES: tuple[str, ...] = (
    "PERSON",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "US_SSN",
    "CREDIT_CARD",
    "LOCATION",
)


@dataclass(frozen=True)
class PIIRedactionResult:
    redacted_text: str
    entity_counts: dict[str, int]

    @property
    def had_pii(self) -> bool:
        return sum(self.entity_counts.values()) > 0


def build_presidio_redactor(
    *,
    entities: Sequence[str] = DEFAULT_PRESIDIO_ENTITIES,
    language: str = "en",
) -> Callable[[str], str]:
    """Return a callable backed by Microsoft Presidio when optional deps are installed."""
    try:
        from presidio_analyzer import AnalyzerEngine  # type: ignore[import-not-found]
        from presidio_anonymizer import AnonymizerEngine  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ImportError(
            "Microsoft Presidio is not installed. Install optional dependencies "
            "('presidio-analyzer' and 'presidio-anonymizer') or pass a custom redactor."
        ) from exc

    analyzer = AnalyzerEngine()
    anonymizer = AnonymizerEngine()
    entity_list = list(entities)

    def _redact(text: str) -> str:
        results = analyzer.analyze(text=text, entities=entity_list, language=language)
        if not results:
            return text
        return str(anonymizer.anonymize(text=text, analyzer_results=results).text)

    return _redact


def redact_pii(
    text: str,
    *,
    custom_redactor: Callable[[str], str] | None = None,
) -> PIIRedactionResult:
    """Detect and replace PII entities before text is chunked or indexed.

    When ``custom_redactor`` is provided (e.g., ``build_presidio_redactor()`` or a
    Databricks ``ai_mask()`` pre-processor), it runs first to catch unstructured PII
    such as person names and street addresses, followed by the deterministic regex pass.
    """
    counts: dict[str, int] = {}
    redacted = text
    if custom_redactor is not None:
        custom_output = custom_redactor(redacted)
        if custom_output != redacted:
            counts["CUSTOM_REDACTOR"] = 1
        redacted = custom_output

    for entity_type, pattern in PII_PATTERNS.items():
        matches = pattern.findall(redacted)
        if matches:
            counts[entity_type] = len(matches)
            redacted = pattern.sub(f"[REDACTED_{entity_type}]", redacted)
    return PIIRedactionResult(redacted_text=redacted, entity_counts=counts)


def contains_pii(text: str) -> bool:
    """Fast check for residual PII (used in safety evaluation checks)."""
    return any(pattern.search(text) is not None for pattern in PII_PATTERNS.values())
