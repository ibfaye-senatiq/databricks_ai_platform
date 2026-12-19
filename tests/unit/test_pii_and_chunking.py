import pytest

from ai_platform.genai.chunking import chunk_document
from ai_platform.genai.pii import build_presidio_redactor, contains_pii, redact_pii


def test_redact_pii_replaces_sensitive_entities() -> None:
    raw = "Contact jane.doe@example.com, SSN 123-45-6789, phone 555-234-5678."
    result = redact_pii(raw)
    assert result.had_pii
    assert result.entity_counts == {"EMAIL": 1, "SSN": 1, "PHONE": 1}
    assert not contains_pii(result.redacted_text)
    assert "[REDACTED_EMAIL]" in result.redacted_text
    assert "[REDACTED_SSN]" in result.redacted_text


def test_redact_pii_runs_custom_redactor_before_regex() -> None:
    raw = "Customer Jane Doe emailed jane.doe@example.com."

    def fake_presidio(text: str) -> str:
        return text.replace("Jane Doe", "[REDACTED_PERSON]")

    result = redact_pii(raw, custom_redactor=fake_presidio)
    assert result.had_pii
    assert result.entity_counts["CUSTOM_REDACTOR"] == 1
    assert result.entity_counts["EMAIL"] == 1
    assert "[REDACTED_PERSON]" in result.redacted_text
    assert "[REDACTED_EMAIL]" in result.redacted_text


def test_build_presidio_redactor_raises_helpful_error_when_missing() -> None:
    with pytest.raises(ImportError, match="Microsoft Presidio is not installed"):
        build_presidio_redactor()


def test_chunk_document_redacts_upstream_and_is_deterministic() -> None:
    text = "Policy text for alice@example.com. " * 20
    chunks_a = chunk_document(
        doc_id="doc-1", text=text, source_uri="vol/a.md", chunk_size=120, chunk_overlap=20
    )
    chunks_b = chunk_document(
        doc_id="doc-1", text=text, source_uri="vol/a.md", chunk_size=120, chunk_overlap=20
    )
    assert len(chunks_a) > 1
    assert [c.chunk_id for c in chunks_a] == [c.chunk_id for c in chunks_b]
    assert all(c.pii_redacted for c in chunks_a)
    assert all(not contains_pii(c.content) for c in chunks_a)
