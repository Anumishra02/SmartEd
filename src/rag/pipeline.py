"""Text and image tutoring orchestration with validated evidence citations."""
from __future__ import annotations
from typing import Any

from .context_builder import ContextBuilder
from .generator import GenerationProvider, provider_from_environment
from .image_input import ImageInputError, validate_image
from .retriever import HybridRetriever

SUBJECTS = {"physics": "Physics", "chemistry": "Chemistry", "math": "Mathematics", "mathematics": "Mathematics"}


def validate_student_request(subject: str, grade: int) -> tuple[str, int]:
    normalized = SUBJECTS.get(subject.strip().lower()) if isinstance(subject, str) else None
    if not normalized:
        raise ValueError("subject must be Physics, Chemistry, or Mathematics")
    if isinstance(grade, bool) or grade not in (11, 12):
        raise ValueError("class must be 11 or 12")
    return normalized, int(grade)


class RAGPipeline:
    def __init__(self, *, retriever: Any | None = None, context_builder: ContextBuilder | None = None,
                 generator: GenerationProvider | None = None):
        self.retriever = retriever or HybridRetriever()
        self.context_builder = context_builder or ContextBuilder()
        self.generator = generator if generator is not None else provider_from_environment()

    @staticmethod
    def _history(history: list[dict[str, str]] | None) -> list[dict[str, str]]:
        if history is None:
            return []
        if not isinstance(history, list) or len(history) > 20:
            raise ValueError("history must contain at most 20 turns")
        cleaned = []
        for turn in history:
            if not isinstance(turn, dict) or turn.get("role") not in {"user", "assistant"} or not isinstance(turn.get("content"), str):
                raise ValueError("history turns require role user/assistant and string content")
            cleaned.append({"role": turn["role"], "content": turn["content"][:4000]})
        return cleaned

    @staticmethod
    def _response(*, status: str, question: str | None, subject: str | None,
                  grade: int | None, modality: str, evidence: list[dict[str, Any]] | None = None,
                  citations: list[dict[str, Any]] | None = None, answer: str | None = None,
                  explanation: str | None = None, provider: str | None = None,
                  model: str | None = None, error: str | None = None,
                  abstention_reason: str | None = None,
                  visual_observations: str | None = None, usage: dict | None = None) -> dict[str, Any]:
        return {
            "status": status, "question": question, "subject": subject, "class": grade,
            "answer": answer, "explanation": explanation, "citations": citations or [],
            "retrieved_evidence_count": len(evidence or []), "evidence": evidence or [],
            "input_modality": modality, "provider": provider, "model": model,
            "error": error, "abstention_reason": abstention_reason,
            "visual_observations": visual_observations, "usage": usage or {},
        }

    def _answer(self, question: str, subject: str, grade: int,
                history: list[dict[str, str]], modality: str,
                image_data_uri: str | None = None,
                visual_observations: str | None = None) -> dict[str, Any]:
        pages = self.retriever.retrieve(question, subject=subject, grade=grade)
        context = self.context_builder.build(question, pages)
        if not context["evidence"]:
            return self._response(status="insufficient_evidence", question=question, subject=subject,
                                  grade=grade, modality=modality,
                                  abstention_reason="No eligible evidence was retrieved.",
                                  visual_observations=visual_observations)
        if self.generator is None:
            return self._response(status="generation_unavailable", question=question, subject=subject,
                                  grade=grade, modality=modality, evidence=context["evidence"],
                                  citations=context["citations"],
                                  abstention_reason="No generation provider is configured.",
                                  visual_observations=visual_observations)
        try:
            generated = self.generator.generate(question, subject, grade, context, history,
                                                image_data_uri=image_data_uri,
                                                visual_observations=visual_observations)
        except Exception as exc:
            error = "The generation provider timed out." if "timeout" in type(exc).__name__.lower() else "The generation provider request failed."
            return self._response(status="provider_error", question=question, subject=subject,
                                  grade=grade, modality=modality, evidence=context["evidence"],
                                  citations=context["citations"], error=error,
                                  provider=type(self.generator).__name__,
                                  visual_observations=visual_observations)
        status = generated.get("status", "provider_error")
        usage = {"generation": generated["usage"]} if generated.get("usage") else {}
        cited_ids = generated.get("citations", [])
        supplied = {c["page_id"]: c for c in context["citations"]}
        if status == "ok":
            if (not isinstance(cited_ids, list) or not cited_ids
                    or any(not isinstance(pid, str) or pid not in supplied for pid in cited_ids)):
                return self._response(status="invalid_provider_citations", question=question,
                                      subject=subject, grade=grade, modality=modality,
                                      evidence=context["evidence"], citations=context["citations"],
                                      abstention_reason="Provider citations did not match supplied evidence.",
                                      provider=type(self.generator).__name__,
                                      visual_observations=visual_observations, usage=usage)
            citations = [supplied[pid] for pid in dict.fromkeys(cited_ids)]
            return self._response(status="ok", question=question, subject=subject, grade=grade,
                                  modality=modality, evidence=context["evidence"], citations=citations,
                                  answer=generated.get("answer"), explanation=generated.get("explanation"),
                                  provider=type(self.generator).__name__,
                                  model=getattr(self.generator, "vision_model" if modality == "image" else "text_model", None),
                                  visual_observations=generated.get("visual_observations", visual_observations), usage=usage)
        return self._response(status=status, question=question, subject=subject, grade=grade,
                              modality=modality, evidence=context["evidence"], citations=context["citations"],
                              error=generated.get("error"),
                              abstention_reason=generated.get("abstention_reason"),
                              provider=type(self.generator).__name__,
                              model=getattr(self.generator, "vision_model" if modality == "image" else "text_model", None),
                              visual_observations=visual_observations, usage=usage)

    def ask_text(self, question: str, subject: str, grade: int,
                 history: list[dict[str, str]] | None = None) -> dict[str, Any]:
        subject, grade = validate_student_request(subject, grade)
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        return self._answer(question.strip(), subject, grade, self._history(history), "text")

    def ask_image(self, image_bytes: bytes, content_type: str, subject: str, grade: int,
                  *, question: str | None = None,
                  history: list[dict[str, str]] | None = None) -> dict[str, Any]:
        subject, grade = validate_student_request(subject, grade)
        history = self._history(history)
        try:
            image_uri = validate_image(image_bytes, content_type)
        except ImageInputError as exc:
            return self._response(status=exc.code, question=question, subject=subject, grade=grade,
                                  modality="image", error=str(exc))
        if self.generator is None or not getattr(self.generator, "vision_enabled", True):
            return self._response(status="generation_unavailable", question=question, subject=subject,
                                  grade=grade, modality="image", error="No vision provider is configured.",
                                  abstention_reason="Image question extraction requires a configured vision provider.")
        try:
            extraction = self.generator.extract_image_question(image_uri)
        except Exception as exc:
            error = "The vision provider timed out." if "timeout" in type(exc).__name__.lower() else "The vision provider request failed."
            return self._response(status="provider_error", question=None, subject=subject,
                                  grade=grade, modality="image", error=error,
                                  provider=type(self.generator).__name__,
                                  model=getattr(self.generator, "vision_model", None))
        if extraction.get("status") != "ok":
            return self._response(status=extraction.get("status", "provider_error"), question=None,
                                  subject=subject, grade=grade, modality="image",
                                  error=extraction.get("error"),
                                  abstention_reason="The image question could not be extracted.",
                                  usage={"image_extraction": extraction["usage"]} if extraction.get("usage") else None)
        extracted_question = question.strip() if isinstance(question, str) and question.strip() else extraction["question"]
        result = self._answer(extracted_question, subject, grade, history, "image",
                              image_data_uri=image_uri,
                              visual_observations=extraction.get("visual_observations"))
        if extraction.get("usage"):
            result["usage"]["image_extraction"] = extraction["usage"]
        return result

    # Compatibility method for the first retrieval-only pipeline interface.
    def ask(self, question: str) -> dict[str, Any]:
        return self.ask_text(question, "Physics", 11)
