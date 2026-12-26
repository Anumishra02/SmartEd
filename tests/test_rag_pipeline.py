import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rag.context_builder import ContextBuilder
from rag.generator import OpenAICompatibleProvider
from rag.image_input import ImageInputError, validate_image
from rag.pipeline import RAGPipeline
from rag.retriever import iter_eligible_json_rows

PID = "a" * 64


def page(subject="Physics", page_id=PID):
    return {
        "page_id": page_id, "class": "11", "subject": subject,
        "chapter_title": "Sample chapter", "printed_page": None,
        "physical_pdf_page": 12, "source_pdf": "local-book.pdf", "rrf_rank": 1,
        "text": "A sample retrieved explanation. This is evidence text for a smoke test.",
    }


class FakeRetriever:
    def __init__(self, rows): self.rows = rows
    def retrieve(self, query, **filters): self.last_filters = filters; return self.rows


class MockProvider:
    text_model = "mock-text"
    vision_model = "mock-vision"
    vision_enabled = True

    def __init__(self, *, citations=None, extraction_status="ok", fail=None):
        self.citation_ids = citations
        self.extraction_status = extraction_status
        self.fail = fail
        self.received_image = False

    def extract_image_question(self, image_data_uri):
        assert image_data_uri.startswith("data:image/png;base64,")
        self.received_image = True
        return {"status": self.extraction_status,
                "question": "What does the diagram show?" if self.extraction_status == "ok" else None,
                "visual_observations": "A labeled diagram is visible." if self.extraction_status == "ok" else None,
                "error": "Image unreadable" if self.extraction_status != "ok" else None}

    def generate(self, question, subject, grade, context, history=None, *, image_data_uri=None, visual_observations=None):
        if self.fail:
            raise self.fail
        ids = self.citation_ids if self.citation_ids is not None else [context["citations"][0]["page_id"]]
        return {"status": "ok", "answer": "Supported answer", "explanation": "Evidence-based steps.",
                "citations": ids, "visual_observations": visual_observations}


def png_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), color="white").save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.mark.parametrize("subject,question", [
    ("Physics", "For an object accelerating at a constant rate, which relation connects starting speed, ending speed, and displacement?"),
    ("Chemistry", "When balancing a redox equation, why scale the half-reactions before combining them?"),
    ("Mathematics", "For two positive numbers, how can I choose a middle term to form a geometric progression?"),
])
def test_text_tutoring_for_each_subject(subject, question):
    retriever = FakeRetriever([page(subject)])
    result = RAGPipeline(retriever=retriever, generator=MockProvider()).ask_text(question, subject, 11)
    assert result["status"] == "ok"
    assert result["answer"] == "Supported answer"
    assert result["citations"][0]["page_id"] == PID
    assert retriever.last_filters == {"subject": subject, "grade": 11}


def test_image_validation_and_mock_vision_provider():
    provider = MockProvider()
    result = RAGPipeline(retriever=FakeRetriever([page()]), generator=provider).ask_image(
        png_bytes(), "image/png", "Physics", 11)
    assert result["status"] == "ok"
    assert result["input_modality"] == "image"
    assert provider.received_image
    assert result["question"] == "What does the diagram show?"
    assert result["visual_observations"] == "A labeled diagram is visible."


def test_invalid_or_unreadable_images_are_rejected():
    pipeline = RAGPipeline(retriever=FakeRetriever([page()]), generator=MockProvider())
    with pytest.raises(ImageInputError, match="JPEG, PNG, or WebP"):
        validate_image(b"payload", "application/pdf")
    result = pipeline.ask_image(b"not an image", "image/png", "Physics", 11)
    assert result["status"] == "image_unreadable"
    assert result["answer"] is None


def test_missing_generation_configuration_is_graceful(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_TEXT_MODEL", raising=False)
    pipeline = RAGPipeline(retriever=FakeRetriever([page()]))
    text_result = pipeline.ask_text("Explain this", "Physics", 11)
    image_result = pipeline.ask_image(png_bytes(), "image/png", "Physics", 11)
    assert text_result["status"] == "generation_unavailable"
    assert text_result["answer"] is None and text_result["evidence"]
    assert image_result["status"] == "generation_unavailable"
    assert image_result["answer"] is None


@pytest.mark.parametrize("failure,expected", [(TimeoutError("private"), "The generation provider timed out."),
                                                (RuntimeError("private"), "The generation provider request failed.")])
def test_provider_errors_are_sanitized(failure, expected):
    result = RAGPipeline(retriever=FakeRetriever([page()]), generator=MockProvider(fail=failure)).ask_text(
        "Explain", "Physics", 11)
    assert result["status"] == "provider_error"
    assert result["error"] == expected
    assert "private" not in result["error"]


def test_fabricated_citations_are_rejected():
    result = RAGPipeline(retriever=FakeRetriever([page()]),
                         generator=MockProvider(citations=["f" * 64])).ask_text("Explain", "Physics", 11)
    assert result["status"] == "invalid_provider_citations"
    assert result["answer"] is None


def test_configured_adapter_preserves_citation_ids_until_pipeline_resolves_them(monkeypatch):
    provider = OpenAICompatibleProvider(api_key="fixture-key", text_model="fixture-text", vision_model=None)
    response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({
        "answer": "A supported answer.", "explanation": "An explanation.", "citations": [PID],
    })))])
    monkeypatch.setattr(provider.client.chat.completions, "create", lambda **kwargs: response)
    result = RAGPipeline(retriever=FakeRetriever([page()]), generator=provider).ask_text("Explain", "Physics", 11)
    assert result["status"] == "ok"
    assert result["citations"][0]["page_id"] == PID
    assert result["model"] == "fixture-text"


def test_insufficient_evidence_abstains():
    result = RAGPipeline(retriever=FakeRetriever([]), generator=MockProvider()).ask_text("q", "Physics", 11)
    assert result["status"] == "insufficient_evidence"
    assert result["answer"] is None and result["citations"] == []


def test_citation_metadata_and_page_id_validation():
    result = RAGPipeline(retriever=FakeRetriever([page()]), generator=MockProvider()).ask_text("q", "Physics", 11)
    citation = result["citations"][0]
    assert citation["page_id"] == PID and citation["physical_pdf_page"] == 12
    assert citation["page_number_label"] == "physical PDF page 12"
    assert citation["printed_page"] is None
    with pytest.raises(ValueError, match="physical PDF page"):
        ContextBuilder().build("q", [{**page(), "physical_pdf_page": None}])
    with pytest.raises(ValueError, match="SHA-256 page_id"):
        ContextBuilder().build("q", [page(page_id="bad")])


def test_restricted_page_row_is_filtered_before_text_decode():
    rows = [b'{"page_id":"' + b"a" * 64 + b'","text":"safe fixture"}',
            b'{"page_id":"' + b"c" * 64 + b'","text":"\\ud800 invalid surrogate payload"}']
    parsed = list(iter_eligible_json_rows(rows, {PID}))
    assert [row[1]["page_id"] for row in parsed] == [PID]
