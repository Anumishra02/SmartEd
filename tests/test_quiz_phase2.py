import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quiz.engine import QuizEngine
from quiz.evaluator import AnswerEvaluator, normalize_answer
from quiz.session import QuizSessionManager

PID = "a" * 64


class FakeRetriever:
    def __init__(self, pages):
        self.pages = pages

    def retrieve(self, query, **filters):
        self.last_filters = filters
        return self.pages


class MockQuizProvider:
    def __init__(self, questions):
        self.questions = questions

    def generate_quiz(self, request, context):
        return {"status": "ok", "questions": self.questions}


def page():
    return {
        "page_id": PID,
        "class": "11",
        "subject": "Physics",
        "chapter_title": "Units and Measurement",
        "printed_page": 1,
        "physical_pdf_page": 12,
        "source_pdf": "ncert.pdf",
        "rrf_rank": 1,
        "text": "Velocity is displacement divided by time.",
    }


def mcq_question(correct="A"):
    return {
        "question": "What is velocity?",
        "question_type": "mcq",
        "difficulty": "easy",
        "topic": "Motion",
        "options": [{"id": "A", "text": "Displacement per time"},
                    {"id": "B", "text": "Time per displacement"}],
        "correct_answer": correct,
        "explanation": "Velocity is displacement divided by time.",
        "citations": [PID],
    }


def short_question(correct="displacement divided by time"):
    return {
        "question": "Define velocity.",
        "question_type": "short_answer",
        "difficulty": "medium",
        "topic": "Motion",
        "options": [],
        "correct_answer": correct,
        "explanation": "Velocity is displacement divided by time.",
        "rubric": {"accepted_answers": ["change in position per unit time"],
                   "partial_credit": [{"answer": "displacement", "score": 0.5}]},
        "citations": [PID],
    }


def generate(engine_result):
    engine = engine_result
    return engine.generate_quiz(subject="Physics", grade=11, question_count=1,
                                question_type="mcq", difficulty="easy")


def test_valid_mcq_schema():
    engine = QuizEngine(retriever=FakeRetriever([page()]),
                        provider=MockQuizProvider([mcq_question()]))
    result = generate(engine)
    assert result["status"] == "ok"
    question = result["quiz"]["questions"][0]
    assert question["question_type"] == "mcq"
    assert len(question["options"]) == 2
    assert "correct_answer" not in question
    assert "explanation" not in question


def test_valid_short_answer_schema():
    engine = QuizEngine(retriever=FakeRetriever([page()]),
                        provider=MockQuizProvider([short_question()]))
    result = engine.generate_quiz(subject="Physics", grade=11, question_count=1,
                                  question_type="short_answer", difficulty="medium")
    assert result["status"] == "ok"
    question = result["quiz"]["questions"][0]
    assert question["question_type"] == "short_answer"
    assert question["options"] == []


def test_correct_mcq_answer():
    public = {"question_id": "q1", "question": "What is velocity?", "question_type": "mcq",
              "options": mcq_question()["options"], "citations": [{"page_id": PID}]}
    result = AnswerEvaluator().evaluate(public,
                                        {"correct_answer": "A", "explanation": "Correct"}, "A")
    assert result["is_correct"] is True and result["score"] == 1.0


def test_incorrect_mcq_answer():
    public = {"question_id": "q1", "question": "What is velocity?", "question_type": "mcq",
              "options": mcq_question()["options"], "citations": [{"page_id": PID}]}
    result = AnswerEvaluator().evaluate(public,
                                        {"correct_answer": "A", "explanation": "Correct"}, "B")
    assert result["is_correct"] is False and result["score"] == 0.0


def test_exact_short_answer_matching():
    public = {"question_id": "q1", "question": "Define velocity.", "question_type": "short_answer",
              "options": [], "citations": [{"page_id": PID}]}
    key = {"correct_answer": "Displacement divided by time", "explanation": "Correct"}
    result = AnswerEvaluator().evaluate(public, key, "  DISPLACEMENT   divided by TIME ")
    assert normalize_answer("Velocity") == "velocity"
    assert result["score"] == 1.0 and result["is_correct"] is True


def test_rubric_based_partial_credit():
    public = {"question_id": "q1", "question": "Define velocity.", "question_type": "short_answer",
              "options": [], "citations": [{"page_id": PID}]}
    key = {"correct_answer": "displacement divided by time", "explanation": "Correct",
           "rubric": {"accepted_answers": [],
                      "partial_credit": [{"answer": "displacement", "score": 0.5}]}}
    result = AnswerEvaluator().evaluate(public, key, "displacement")
    assert result["score"] == 0.5 and result["evaluation_method"] == "explicit_rubric_partial_credit"


def test_invalid_answer_handling():
    public_mcq = {"question_id": "q1", "question": "x", "question_type": "mcq",
                  "options": mcq_question()["options"], "citations": [{"page_id": PID}]}
    mcq = AnswerEvaluator().evaluate(public_mcq, {"correct_answer": "A", "explanation": "x"}, "Z")
    assert mcq["status"] == "invalid_submission" and mcq["evaluation_method"] == "invalid_option_id"

    public_short = {"question_id": "q2", "question": "x", "question_type": "short_answer",
                    "options": [], "citations": [{"page_id": PID}]}
    short = AnswerEvaluator().evaluate(public_short, {"correct_answer": "answer", "explanation": "x"}, "")
    assert short["status"] == "invalid_submission"


def test_answer_key_privacy_before_submission():
    engine = QuizEngine(retriever=FakeRetriever([page()]),
                        provider=MockQuizProvider([mcq_question()]))
    result = engine.generate_quiz_with_keys(subject="Physics", grade=11, question_count=1,
                                            question_type="mcq", difficulty="easy")
    db_path = ROOT / "data" / "test_answer_key_privacy.db"
    db_path.unlink(missing_ok=True)
    manager = QuizSessionManager(db_path, engine=engine)
    created = manager.create_session(result)
    session_id = created["session_id"]
    retrieved = manager.get_quiz(session_id)
    serialized = str(retrieved)
    assert "correct_answer" not in serialized
    assert "explanation" not in serialized
    assert "rubric" not in serialized
    feedback = manager.get_feedback(session_id)
    assert feedback["status"] == "not_submitted"
    db_path.unlink(missing_ok=True)


def test_citation_validation():
    bad = mcq_question()
    bad["citations"] = ["f" * 64]
    engine = QuizEngine(retriever=FakeRetriever([page()]), provider=MockQuizProvider([bad]))
    result = generate(engine)
    assert result["status"] == "invalid_provider_output"


def test_missing_generation_provider():
    engine = QuizEngine(retriever=FakeRetriever([page()]), provider=None)
    result = generate(engine)
    assert result["status"] == "generation_unavailable"


def test_insufficient_retrieval_evidence():
    engine = QuizEngine(retriever=FakeRetriever([]), provider=MockQuizProvider([mcq_question()]))
    result = generate(engine)
    assert result["status"] == "insufficient_evidence"


def test_session_creation_and_scoring():
    engine = QuizEngine(retriever=FakeRetriever([page()]),
                        provider=MockQuizProvider([mcq_question()]))
    result = engine.generate_quiz_with_keys(subject="Physics", grade=11, question_count=1,
                                            question_type="mcq", difficulty="easy")
    db_path = ROOT / "data" / "test_session_scoring.db"
    db_path.unlink(missing_ok=True)
    manager = QuizSessionManager(db_path, engine=engine)
    created = manager.create_session(result)
    question_id = created["quiz"]["questions"][0]["question_id"]
    submitted = manager.submit_answers(created["session_id"], {question_id: "A"})
    assert submitted["score"] == 1.0
    assert submitted["maximum_score"] == 1.0
    feedback = manager.get_feedback(created["session_id"])
    assert feedback["submitted"] is True
    db_path.unlink(missing_ok=True)


def test_duplicate_submission_prevention():
    engine = QuizEngine(retriever=FakeRetriever([page()]),
                        provider=MockQuizProvider([mcq_question()]))
    result = engine.generate_quiz_with_keys(subject="Physics", grade=11, question_count=1,
                                            question_type="mcq", difficulty="easy")
    db_path = ROOT / "data" / "test_duplicate_submission.db"
    db_path.unlink(missing_ok=True)
    manager = QuizSessionManager(db_path, engine=engine)
    created = manager.create_session(result)
    question_id = created["quiz"]["questions"][0]["question_id"]
    manager.submit_answers(created["session_id"], {question_id: "A"})
    with pytest.raises(ValueError, match="already been submitted"):
        manager.submit_answers(created["session_id"], {question_id: "B"})
    db_path.unlink(missing_ok=True)


def test_feedback_availability_only_after_submission():
    engine = QuizEngine(retriever=FakeRetriever([page()]),
                        provider=MockQuizProvider([mcq_question()]))
    result = engine.generate_quiz_with_keys(subject="Physics", grade=11, question_count=1,
                                            question_type="mcq", difficulty="easy")
    db_path = ROOT / "data" / "test_feedback_availability.db"
    db_path.unlink(missing_ok=True)
    manager = QuizSessionManager(db_path, engine=engine)
    created = manager.create_session(result)
    assert manager.get_feedback(created["session_id"])["status"] == "not_submitted"
    question_id = created["quiz"]["questions"][0]["question_id"]
    manager.submit_answers(created["session_id"], {question_id: "A"})
    assert manager.get_feedback(created["session_id"])["status"] == "ok"
    db_path.unlink(missing_ok=True)
