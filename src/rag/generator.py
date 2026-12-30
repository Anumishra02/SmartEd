"""Generation providers with an opt-in OpenAI-compatible text/vision client."""
from __future__ import annotations

import json
import os
from typing import Any, Protocol


class GenerationProvider(Protocol):
    def generate(self, question: str, subject: str, grade: int,
                 context: dict[str, Any], history: list[dict[str, str]] | None = None,
                 *, image_data_uri: str | None = None,
                 visual_observations: str | None = None) -> dict[str, Any]: ...

    def extract_image_question(self, image_data_uri: str) -> dict[str, Any]: ...


class UnavailableGenerator:
    def generate(self, question: str, subject: str, grade: int,
                 context: dict[str, Any], history: list[dict[str, str]] | None = None,
                 *, image_data_uri: str | None = None,
                 visual_observations: str | None = None) -> dict[str, Any]:
        if not context.get("evidence"):
            return _result("insufficient_evidence", abstention_reason="No eligible evidence was retrieved.")
        return _result("generation_unavailable", abstention_reason="No generation provider is configured.")

    def extract_image_question(self, image_data_uri: str) -> dict[str, Any]:
        return {"status": "generation_unavailable", "question": None, "visual_observations": None,
                "error": "No vision provider is configured."}


def _result(status: str, **kwargs: Any) -> dict[str, Any]:
    return {"status": status, "answer": None, "explanation": None, "citations": [],
            "visual_observations": None, "abstention_reason": None, "error": None, **kwargs}


def token_usage(response: Any) -> dict[str, int]:
    usage = getattr(response, "usage", None)
    pairs = {"input_tokens": getattr(usage, "prompt_tokens", None),
             "output_tokens": getattr(usage, "completion_tokens", None),
             "total_tokens": getattr(usage, "total_tokens", None)}
    return {name: value for name, value in pairs.items() if type(value) is int and value >= 0}


class OpenAICompatibleProvider:
    """Optional configured provider. Credentials and model names are env-only."""

    def __init__(self, *, api_key: str, text_model: str, vision_model: str | None,
                 base_url: str | None = None, timeout_seconds: float = 30.0):
        from openai import OpenAI
        self.text_model = text_model
        self.vision_model = vision_model
        self.vision_enabled = vision_model is not None
        self.client = OpenAI(api_key=api_key, base_url=base_url or None,
                             timeout=timeout_seconds, max_retries=0)

    @staticmethod
    def _parse_json(response: Any) -> dict[str, Any]:
        try:
            value = json.loads(response.choices[0].message.content or "")
        except Exception:
            return _result("provider_error", error="Provider returned an unreadable structured response.")
        if not isinstance(value, dict):
            return _result("provider_error", error="Provider response was not a JSON object.")
        return value

    def generate_quiz(self, request: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
        """Generate structured draft questions; the quiz module validates every field."""
        if not context.get("evidence"):
            return {"status": "insufficient_evidence", "questions": []}
        payload = {
            "request": request,
            "evidence": [{"page_id": row["page_id"], "subject": row["subject"],
                          "class": row["class"], "chapter_title": row.get("chapter_title"),
                          "physical_pdf_page": row["physical_pdf_page"],
                          "excerpt": row["excerpt"]} for row in context["evidence"]],
        }
        prompt = (
            "Create the requested NCERT-aligned quiz using only the supplied evidence. "
            "Do not create questions whose answers are not supported by it. Every question "
            "must cite one or more supplied page_id values. Return a JSON object with a "
            "questions array. Each question has question, question_type, difficulty, topic, "
            "options (array of {id,text} for MCQ; empty for short answer), correct_answer "
            "(MCQ option id or short-answer string), explanation, and citations (page_id strings). "
            "Do not include markdown.\n\n" + json.dumps(payload, ensure_ascii=False)
        )
        try:
            response = self.client.chat.completions.create(
                model=self.text_model,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}],
            )
            data = self._parse_json(response)
            if data.get("status") == "provider_error":
                return data
            return {"status": "ok", "questions": data.get("questions")}
        except Exception as exc:
            return {"status": "provider_error", "error": _safe_provider_error(exc)}

    def extract_image_question(self, image_data_uri: str) -> dict[str, Any]:
        if not self.vision_model:
            return {"status": "generation_unavailable", "question": None,
                    "visual_observations": None, "error": "No vision model is configured."}
        try:
            response = self.client.chat.completions.create(
                model=self.vision_model, response_format={"type": "json_object"},
                messages=[{"role": "user", "content": [
                    {"type": "text", "text": (
                        "Read the student's question from this image. Return JSON with keys "
                        "readable (boolean), question (string or null), and visual_observations "
                        "(string). Report only visible details; do not solve the question or add facts."
                    )},
                    {"type": "image_url", "image_url": {"url": image_data_uri}},
                ]}],
            )
            data = self._parse_json(response)
            if data.get("status") == "provider_error":
                return {"status": "provider_error", "question": None, "visual_observations": None,
                        "error": data["error"], "usage": token_usage(response)}
            question = data.get("question")
            readable = data.get("readable") is True and isinstance(question, str) and bool(question.strip())
            return {"status": "ok" if readable else "image_unreadable",
                    "question": question.strip() if readable else None,
                    "visual_observations": str(data.get("visual_observations") or "")[:2000],
                    "error": None if readable else "The image question could not be read confidently.",
                    "usage": token_usage(response)}
        except Exception as exc:
            return {"status": "provider_error", "question": None, "visual_observations": None,
                    "error": _safe_provider_error(exc)}

    def generate(self, question: str, subject: str, grade: int,
                 context: dict[str, Any], history: list[dict[str, str]] | None = None,
                 *, image_data_uri: str | None = None,
                 visual_observations: str | None = None) -> dict[str, Any]:
        citations = context.get("citations", [])
        evidence = context.get("evidence", [])
        payload = {
            "question": question, "subject": subject, "class": grade,
            "visual_observations": visual_observations,
            "evidence": [{"page_id": x["page_id"], "class": x["class"], "subject": x["subject"],
                          "chapter_title": x.get("chapter_title"),
                          "source_kind": x.get("source_kind", "textbook"),
                          "physical_pdf_page": x["physical_pdf_page"], "excerpt": x["excerpt"]}
                         for x in evidence],
        }
        prompt = (
            "You are a patient NCERT PCM tutor for Classes 11-12. Use only the supplied evidence "
            "for scientific facts, formulas, and citations. If the evidence cannot support an answer, "
            "abstain. Explain steps clearly when useful. Cite only supplied page_id values. Return "
            "JSON with keys answer (string or null), explanation (string or null), citations "
            "(array of page_id strings), and insufficient_evidence (boolean). Conversation history "
            "is context, not a source of textbook facts.\n\nINPUT:\n" + json.dumps(payload, ensure_ascii=False)
        )
        messages: list[dict[str, Any]] = []
        for turn in (history or [])[-8:]:
            messages.append({"role": turn["role"], "content": turn["content"][:2000]})
        user_content: Any = prompt
        if image_data_uri:
            user_content = [{"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": image_data_uri}}]
        messages.append({"role": "user", "content": user_content})
        try:
            response = self.client.chat.completions.create(
                model=self.vision_model if image_data_uri else self.text_model,
                response_format={"type": "json_object"}, messages=messages,
            )
            data = self._parse_json(response)
        except Exception as exc:
            return _result("provider_error", error=_safe_provider_error(exc))
        usage = token_usage(response)
        if data.get("status") == "provider_error":
            return data | {"usage": usage}
        valid_ids = {item["page_id"] for item in citations}
        generated_ids = data.get("citations", [])
        if (not isinstance(generated_ids, list)
                or any(not isinstance(pid, str) or pid not in valid_ids for pid in generated_ids)):
            return _result("invalid_provider_citations",
                           abstention_reason="Provider cited a page that was not supplied as evidence.", usage=usage)
        if data.get("insufficient_evidence") is True or not data.get("answer"):
            return _result("insufficient_evidence", abstention_reason="Provider reported insufficient evidence.", usage=usage)
        answer, explanation = data["answer"], data.get("explanation")
        if not isinstance(answer, str) or not answer.strip() or (explanation is not None and not isinstance(explanation, str)):
            return _result("provider_error", error="Provider returned invalid answer fields.", usage=usage)
        return {
            "status": "ok", "answer": answer.strip(), "explanation": explanation or "",
            "citations": list(dict.fromkeys(generated_ids)),
            "visual_observations": visual_observations,
            "abstention_reason": None, "error": None, "usage": usage,
        }


def _safe_provider_error(exc: Exception) -> str:
    # Never return provider exception text; SDK errors can contain request details.
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return "The generation provider timed out."
    return "The generation provider request failed."


def provider_from_environment() -> GenerationProvider | None:
    """Return None unless all required text-provider configuration is present."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    text_model = os.getenv("OPENAI_TEXT_MODEL", "").strip()
    if not api_key or not text_model:
        return None
    vision_model = os.getenv("OPENAI_VISION_MODEL", "").strip() or None
    try:
        timeout_seconds = float(os.getenv("OPENAI_TIMEOUT_SECONDS", "").strip() or "30")
        if not 1 <= timeout_seconds <= 120:
            return None
        return OpenAICompatibleProvider(
            api_key=api_key, text_model=text_model, vision_model=vision_model,
            base_url=os.getenv("OPENAI_BASE_URL"), timeout_seconds=timeout_seconds,
        )
    except Exception:
        return None
