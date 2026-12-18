"""Upstream PII detection and redaction prior to chunking and AI Search indexing."""

from __future__ import annotations

import re
from dataclasses import dataclass

PII_PATTERNS: dict[str, re.Pattern[str]] = {
    "EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "SSN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "PHONE": re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"),
    "CREDIT_CARD": re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"),
}


@dataclass(frozen=True)
class PIIRedactionResult:
    redacted_text: str
    entity_counts: dict[str, int]

    @property
    def had_pii(self) -> bool:
        return sum(self.entity_counts.values()) > 0


def redact_pii(text: str) -> PIIRedactionResult:
    """Detect and replace common PII entities before text is chunked or indexed."""
    counts: dict[str, int] = {}
    redacted = text
    for entity_type, pattern in PII_PATTERNS.items():
        matches = pattern.findall(redacted)
        if matches:
            counts[entity_type] = len(matches)
            redacted = pattern.sub(f"[REDACTED_{entity_type}]", redacted)
    return PIIRedactionResult(redacted_text=redacted, entity_counts=counts)


def contains_pii(text: str) -> bool:
    """Fast check for residual PII (used in safety evaluation checks)."""
    return any(pattern.search(text) is not None for pattern in PII_PATTERNS.values())
