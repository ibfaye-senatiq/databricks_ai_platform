"""Deterministic document chunking for Databricks AI Search Delta Sync Indexes."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass

from ai_platform.genai.pii import redact_pii


@dataclass(frozen=True)
class DocumentChunk:
    chunk_id: str
    doc_id: str
    chunk_index: int
    content: str
    source_uri: str
    pii_redacted: bool


def chunk_document(
    *,
    doc_id: str,
    text: str,
    source_uri: str,
    chunk_size: int = 800,
    chunk_overlap: int = 120,
    enforce_pii_redaction: bool = True,
    custom_redactor: Callable[[str], str] | None = None,
) -> list[DocumentChunk]:
    """Redact PII upstream and split text into deterministic overlapping chunks."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and < chunk_size")

    pii_redacted = False
    clean_text = text
    if enforce_pii_redaction:
        redaction = redact_pii(text, custom_redactor=custom_redactor)
        clean_text = redaction.redacted_text
        pii_redacted = redaction.had_pii

    normalized = " ".join(clean_text.split())
    if not normalized:
        return []

    chunks: list[DocumentChunk] = []
    step = chunk_size - chunk_overlap
    idx = 0
    for start in range(0, len(normalized), step):
        segment = normalized[start : start + chunk_size].strip()
        if not segment:
            continue
        digest = hashlib.sha256(f"{doc_id}:{idx}:{segment}".encode()).hexdigest()[:16]
        chunks.append(
            DocumentChunk(
                chunk_id=f"{doc_id}-{idx}-{digest}",
                doc_id=doc_id,
                chunk_index=idx,
                content=segment,
                source_uri=source_uri,
                pii_redacted=pii_redacted,
            )
        )
        idx += 1
        if start + chunk_size >= len(normalized):
            break

    return chunks
