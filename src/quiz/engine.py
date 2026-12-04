"""Evidence-grounded quiz request validation and provider-output handling."""
from __future__ import annotations
import uuid
from typing import Any

from rag.context_builder import ContextBuilder
from rag.generator import provider_from_environment
from rag.pipeline import validate_student_request
from rag.retriever import HybridRetriever

QUESTION_TYPES = {"mcq", "short_answer"}
DIFFICULTIES = {"easy", "medium", "hard"}
UNSET = object()


class QuizEngine:
    def __init__(self, *, retriever: Any | None = None, context_builder: ContextBuilder | None = None,
                 provider: Any = UNSET):
        self.retriever = retriever or HybridRetriever()
        self.context_builder = context_builder or ContextBuilder(max_pages=6, max_chars_per_page=1400,
                                                                  max_total_chars=5000)
        self.provider = provider_from_environment() if provider is UNSET else provider

    @staticmethod
    def _validate_request(question_count: int, question_type: str, difficulty: str) -> None:
        if isinstance(question_count, bool) or not isinstance(question_count, int) or not 1 <= question_count <= 20:
            raise ValueError("question_count must be an integer from 1 to 20")
        if question_type not in QUESTION_TYPES:
            raise ValueError("question_type must be mcq or short_answer")
        if difficulty not in DIFFICULTIES:
            raise ValueError("difficulty must be easy, medium, or hard")

    def _generate(self, *, subject: str, grade: int, question_count: int,
                  question_type: str, difficulty: str, topic: str | None) -> dict[str, Any]:
        subject, grade = validate_student_request(subject, grade)
        self._validate_request(question_count, question_type, difficulty)
        topic = topic.strip() if isinstance(topic, str) and topic.strip() else None
        if topic and len(topic) > 160:
            raise ValueError("topic must be at most 160 characters")
        retrieval_query = topic or f"important NCERT concepts and principles in {subject} Class {grade}"
        pages = self.retriever.retrieve(retrieval_query, subject=subject, grade=grade)
        context = self.context_builder.build(retrieval_query, pages)
        if not context["evidence"]:
            return {"status": "insufficient_evidence", "questions": [],
                    "message": "No eligible NCERT evidence was retrieved for this quiz request."}
        if self.provider is None or not callable(getattr(self.provider, "generate_quiz", None)):
            return {"status": "generation_unavailable", "questions": [],
                    "message": "No quiz generation provider is configured."}
        request = {"subject": subject, "class": grade, "question_count": question_count,
                   "question_type": question_type, "difficulty": difficulty, "topic": topic}
        try:
            generated = self.provider.generate_quiz(request, context)
        except Exception as exc:
            error = "Quiz generation provider timed out." if "timeout" in type(exc).__name__.lower() else "Quiz generation provider failed."
            return {"status": "provider_error", "questions": [], "message": error}
        if not isinstance(generated, dict) or generated.get("status") != "ok":
            return {"status": generated.get("status", "provider_error") if isinstance(generated, dict) else "provider_error",
                    "questions": [], "message": generated.get("error", "Quiz provider did not return questions.") if isinstance(generated, dict) else "Quiz provider returned invalid output."}
        questions = generated.get("questions")
        if not isinstance(questions, list) or len(questions) != question_count:
            return {"status": "invalid_provider_output", "questions": [],
                    "message": "Provider output did not contain the requested number of questions."}
        supplied_ids = {citation["page_id"] for citation in context["citations"]}
        student_questions = []
        answer_keys = {}
        for draft in questions:
            validated = self._validate_question(draft, request, supplied_ids, context["citations"])
            if validated is None:
                return {"status": "invalid_provider_output", "questions": [],
                        "message": "Provider output failed quiz schema or evidence validation."}
            public, private = validated
            if public["question_id"] in answer_keys:
                return {"status": "invalid_provider_output", "questions": [],
                        "message": "Duplicate question identifier."}
            student_questions.append(public)
            answer_keys[public["question_id"]] = private
        return {"status": "ok", "student_quiz": {**request, "questions": student_questions},
                "answer_key": answer_keys, "evidence_page_ids": sorted(supplied_ids)}

    @staticmethod
    def _validate_question(draft: Any, request: dict[str, Any], supplied_ids: set[str],
                          citation_map: list[dict[str, Any]]):
        if not isinstance(draft, dict):
            return None
        question, explanation, cited = draft.get("question"), draft.get("explanation"), draft.get("citations")
        qtype, difficulty = draft.get("question_type"), draft.get("difficulty")
        if (not isinstance(question, str) or not question.strip() or len(question) > 1200
                or not isinstance(explanation, str) or not explanation.strip()
                or qtype != request["question_type"] or difficulty != request["difficulty"]
                or not isinstance(cited, list) or not cited
                or any(not isinstance(pid, str) or pid not in supplied_ids for pid in cited)):
            return None
        options, correct, rubric = draft.get("options"), draft.get("correct_answer"), draft.get("rubric")
        if qtype == "mcq":
            if not isinstance(options, list) or len(options) < 2:
                return None
            if any(not isinstance(o, dict) or not isinstance(o.get("id"), str) or not o["id"].strip()
                   or not isinstance(o.get("text"), str) or not o["text"].strip() for o in options):
                return None
            option_ids = [o["id"] for o in options]
            if len(option_ids) != len(set(option_ids)) or correct not in option_ids:
                return None
            public_options = [{"id": o["id"], "text": o["text"].strip()} for o in options]
        else:
            if options not in (None, []) or not isinstance(correct, str) or not correct.strip():
                return None
            if rubric is not None:
                if not isinstance(rubric, dict): return None
                if not isinstance(rubric.get("accepted_answers", []), list) or not isinstance(rubric.get("partial_credit", []), list):
                    return None
                for criterion in rubric.get("partial_credit", []):
                    if (not isinstance(criterion, dict) or not isinstance(criterion.get("answer"), str)
                            or not isinstance(criterion.get("score"), (float, int))
                            or isinstance(criterion["score"], bool) or not 0 < criterion["score"] < 1):
                        return None
            public_options = []
        topic = request["topic"] or (draft.get("topic") if isinstance(draft.get("topic"), str) else None)
        if topic is None:
            titles = {c.get("chapter_title") for c in citation_map if c["page_id"] in cited and c.get("chapter_title")}
            topic = ", ".join(sorted(titles)) or "NCERT topic"
        cited_set = set(cited)
        citations = [c for c in citation_map if c["page_id"] in cited_set]
        qid = "q_" + uuid.uuid4().hex
        public = {"question_id": qid, "question": question.strip(), "question_type": qtype,
                  "options": public_options, "difficulty": difficulty, "subject": request["subject"],
                  "class": request["class"], "topic": topic, "citations": citations,
                  "evidence_page_ids": list(dict.fromkeys(cited))}
        private = {"correct_answer": correct.strip() if isinstance(correct, str) else correct,
                   "explanation": explanation.strip(), "rubric": rubric}
        return public, private

    def generate_quiz(self, *, subject: str, grade: int, question_count: int = 5,
                      question_type: str = "mcq", difficulty: str = "medium",
                      topic: str | None = None) -> dict[str, Any]:
        result = self._generate(subject=subject, grade=grade, question_count=question_count,
                                question_type=question_type, difficulty=difficulty, topic=topic)
        if result["status"] != "ok":
            return result
        return {"status": "ok", "quiz": result["student_quiz"],
                "evidence_page_ids": result["evidence_page_ids"]}

    def generate_quiz_with_keys(self, *, subject: str, grade: int, question_count: int = 5,
                                question_type: str = "mcq", difficulty: str = "medium",
                                topic: str | None = None) -> dict[str, Any]:
        """Internal session use: returns public quiz and private key together."""
        result = self._generate(subject=subject, grade=grade, question_count=question_count,
                                question_type=question_type, difficulty=difficulty, topic=topic)
        if result["status"] != "ok":
            return result
        return {"status": "ok", "quiz": result["student_quiz"],
                "answer_key": result["answer_key"],
                "evidence_page_ids": result["evidence_page_ids"]}
