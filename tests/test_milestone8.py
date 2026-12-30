from types import SimpleNamespace

from fastapi.testclient import TestClient

from api.curriculum import Curriculum
from api.main import create_app
from evaluation.m6_tutor import observed_usage, score_reviews
from rag import generator
from rag.context_builder import ContextBuilder
from rag.generator import token_usage


def test_context_preserves_source_layout_and_caps_unique_pages():
    text = ("Unrelated material. " * 22) + "\nVoltage relates to current:\nV = I × R\nwhere R is resistance."
    excerpt = ContextBuilder._excerpt(text, "voltage current", 77)
    assert excerpt in text
    assert "current:\nV = I × R" in excerpt

    page = {"page_id": "a" * 64, "physical_pdf_page": 1, "class": 11, "subject": "Physics",
            "text": text, "rrf_rank": 1, "source_pdf": "fixture.pdf"}
    other = page | {"page_id": "b" * 64, "text": "Second source."}
    context = ContextBuilder(max_pages=2, max_chars_per_page=77).build("voltage current", [page, page, other])
    assert [item["page_id"] for item in context["evidence"]] == [page["page_id"], other["page_id"]]


def test_demo_tutor_cites_original_note_with_provider_usage(tmp_path):
    class CaptureProvider:
        vision_enabled = False
        text_model = "synthetic-fixture"

        def generate(self, question, subject, grade, context, history, **kwargs):
            note = context["evidence"][0]
            assert note["source_kind"] == "study_note"
            assert note["physical_pdf_page"] is None
            return {"status": "ok", "answer": "A synthetic test response.", "citations": [note["page_id"]],
                    "usage": {"input_tokens": 22, "output_tokens": 8}}

    app = create_app(tmp_path / "progress.db", curriculum=Curriculum(tmp_path), provider=CaptureProvider())
    with TestClient(app) as client:
        client.get("/api/session")
        result = client.post("/api/tutor", json={
            "grade": 11, "subject": "Physics", "question": "Explain Newton's laws of motion."})
        assert result.status_code == 200
        payload = result.json()
        assert payload["status"] == "ok"
        assert payload["usage"] == {"generation": {"input_tokens": 22, "output_tokens": 8}}
        citation = payload["citations"][0]
        assert citation["source_kind"] == "study_note"
        assert client.get("/api/chapters/" + citation["chapter_id"]).status_code == 200
        assert client.get("/api/pages/" + citation["page_id"]).status_code == 404


def test_public_limits_reject_large_streams_and_bound_tutor_requests(tmp_path):
    app = create_app(tmp_path / "progress.db", curriculum=Curriculum(tmp_path))
    with TestClient(app) as client:
        client.get("/api/session")
        assert client.post("/api/tutor", headers={"sec-fetch-site": "cross-site"}, json={}).status_code == 403
        assert client.post("/api/tutor", content=b"x" * 66_000).status_code == 413
        assert client.post("/api/tutor", content=iter([b"x" * 40_000, b"x" * 30_000])).status_code == 413
        for _ in range(12):
            assert client.post("/api/tutor", json={
                "grade": 11, "subject": "Physics", "question": "Explain Newton's laws of motion."}).status_code == 200
        limited = client.post("/api/tutor", json={
            "grade": 11, "subject": "Physics", "question": "Explain Newton's laws of motion."})
        assert limited.status_code == 429 and limited.headers["Retry-After"] == "60"


def test_live_scorer_counts_unsupported_claims_and_uses_capture_tokens():
    telemetry = token_usage(SimpleNamespace(usage=SimpleNamespace(prompt_tokens=11, completion_tokens=4, total_tokens=15)))
    assert telemetry == {"input_tokens": 11, "output_tokens": 4, "total_tokens": 15}
    assert observed_usage({"input_modality": "image", "usage": {"generation": telemetry}})["input_tokens"] is None
    capture = {"mode": "live", "cases": [{
        "query_id": "sample", "status": "ok", "answer": "Fixture",
        "evidence": [{"page_id": "page"}], "citations": [{"page_id": "page"}],
        "latency_ms": 12, "usage": {"generation": telemetry},
    }]}
    reviews = [{"query_id": "sample", "review_method": "independent_human", "reviewers": ["fixture-a", "fixture-b"],
                "answerability": "answerable", "answer_status": "answered", "scientifically_correct": False,
                "available_evidence_ids": ["page"], "expected_essential_claim_ids": ["claim"],
                "claims": [{"claim_id": "claim", "is_factual": True, "essential": True,
                            "support_status": "contradicted", "cited_evidence_ids": ["page"]}]}]
    report = score_reviews(capture, reviews, {"sample": {"answerability": "answerable", "chapter_id": "fixture"}})
    assert report["unsupported_or_contradicted_claims"] == {"count": 1, "assessed": 1, "rate": 1.0}
    assert report["quality"]["input_tokens"]["value"] == 11


def test_blank_optional_timeout_keeps_configured_provider_active(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-secret")
    monkeypatch.setenv("OPENAI_TEXT_MODEL", "fixture-model")
    monkeypatch.setenv("OPENAI_TIMEOUT_SECONDS", "")
    monkeypatch.setattr(generator, "OpenAICompatibleProvider", lambda **settings: settings)
    assert generator.provider_from_environment()["timeout_seconds"] == 30.0
