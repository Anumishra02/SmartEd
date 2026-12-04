"""Deterministic answer evaluation; semantic grading is an injected interface."""
from __future__ import annotations
import re
import unicodedata
from typing import Any, Protocol


def normalize_answer(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold().strip()
    value = re.sub(r"[^\w\s.+\-*/=]", " ", value)
    return " ".join(value.split())


class SemanticEvaluator(Protocol):
    def evaluate(self, submission: str, expected: str, question: dict[str, Any]) -> dict[str, Any]: ...


class AnswerEvaluator:
    def __init__(self, semantic_evaluator: SemanticEvaluator | None = None):
        self.semantic_evaluator = semantic_evaluator

    def evaluate(self, question: dict[str, Any], answer_key: dict[str, Any], submission: Any) -> dict[str, Any]:
        base = {"max_score": 1.0, "expected_answer": answer_key["correct_answer"],
                "explanation": answer_key.get("explanation", question.get("explanation", "")),
                "citations": question["citations"]}
        if submission is None or not isinstance(submission, str) or not submission.strip():
            return {**base, "status": "invalid_submission", "score": 0.0,
                    "is_correct": False, "evaluation_method": "invalid_submission"}
        submitted = submission.strip()
        if question["question_type"] == "mcq":
            option_ids = {option["id"] for option in question["options"]}
            if submitted not in option_ids:
                return {**base, "status": "invalid_submission", "score": 0.0,
                        "is_correct": False, "evaluation_method": "invalid_option_id"}
            correct = submitted == answer_key["correct_answer"]
            return {**base, "status": "graded", "score": 1.0 if correct else 0.0,
                    "is_correct": correct, "evaluation_method": "exact_option_id"}

        expected = str(answer_key["correct_answer"])
        if normalize_answer(submitted) == normalize_answer(expected):
            return {**base, "status": "graded", "score": 1.0,
                    "is_correct": True, "evaluation_method": "normalized_exact_match"}
        rubric = answer_key.get("rubric")
        if isinstance(rubric, dict):
            accepted = rubric.get("accepted_answers", [])
            if any(normalize_answer(submitted) == normalize_answer(str(x)) for x in accepted):
                return {**base, "status": "graded", "score": 1.0,
                        "is_correct": True, "evaluation_method": "explicit_rubric_exact_match"}
            for criterion in rubric.get("partial_credit", []):
                if normalize_answer(submitted) == normalize_answer(str(criterion.get("answer", ""))):
                    score = criterion.get("score")
                    if isinstance(score, (int, float)) and 0 < score < 1:
                        return {**base, "status": "graded", "score": float(score),
                                "is_correct": False, "evaluation_method": "explicit_rubric_partial_credit"}
        if self.semantic_evaluator is not None:
            result = self.semantic_evaluator.evaluate(submitted, expected, question)
            score = result.get("score")
            if isinstance(score, (int, float)) and 0 <= score <= 1:
                return {**base, "status": "graded", "score": float(score),
                        "is_correct": bool(result.get("is_correct")),
                        "evaluation_method": result.get("evaluation_method", "configured_semantic_evaluator")}
        return {**base, "status": "ungraded", "score": None, "is_correct": None,
                "evaluation_method": "no_semantic_evaluator_configured"}
