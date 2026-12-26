"""SQLite-backed quiz sessions with private answer-key storage."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .engine import QuizEngine
from .evaluator import AnswerEvaluator


class QuizSessionManager:
    def __init__(self, db_path: str | Path = "data/smarted_quiz.db",
                 engine: QuizEngine | None = None,
                 evaluator: AnswerEvaluator | None = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = engine
        self.evaluator = evaluator or AnswerEvaluator()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        connection = self._connect()
        try:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS quiz_sessions (
                    session_id TEXT PRIMARY KEY,
                    public_quiz TEXT NOT NULL,
                    answer_keys TEXT NOT NULL,
                    submitted INTEGER NOT NULL DEFAULT 0,
                    submission_answers TEXT,
                    evaluation_results TEXT,
                    owner_id TEXT,
                    submitted_at TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)
            connection.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(quiz_sessions)")}
            if "owner_id" not in columns:
                connection.execute("ALTER TABLE quiz_sessions ADD COLUMN owner_id TEXT")
            if "submitted_at" not in columns:
                connection.execute("ALTER TABLE quiz_sessions ADD COLUMN submitted_at TEXT")
            connection.execute("CREATE INDEX IF NOT EXISTS quiz_sessions_owner ON quiz_sessions(owner_id, submitted)")
            connection.commit()
        finally:
            connection.close()

    def create_session(self, subject: str | dict[str, Any] = "Physics", grade: int = 11,
                       quiz_result: dict[str, Any] | None = None,
                       *, question_count: int = 5, question_type: str = "mcq",
                       difficulty: str = "medium", topic: str | None = None,
                       owner_id: str | None = None) -> dict[str, Any]:
        if isinstance(subject, dict):
            quiz_result = subject
            subject = "Physics"
            grade = 11
        if quiz_result is None:
            if self.engine is None:
                self.engine = QuizEngine()
            quiz_result = self.engine.generate_quiz_with_keys(
                subject=subject, grade=grade, question_count=question_count,
                question_type=question_type, difficulty=difficulty, topic=topic)
        if quiz_result.get("status") != "ok":
            return quiz_result

        quiz = quiz_result.get("quiz")
        answer_key = quiz_result.get("answer_key")
        if not isinstance(quiz, dict) or not isinstance(answer_key, dict):
            raise ValueError("A valid generated quiz and answer key are required")

        session_id = "quiz_" + uuid.uuid4().hex
        public_quiz = json.loads(json.dumps(quiz))
        public_quiz["questions"] = [
            {key: value for key, value in question.items()
             if key not in {"correct_answer", "answer_key", "explanation", "rubric"}}
            for question in public_quiz.get("questions", [])
        ]

        connection = self._connect()
        try:
            connection.execute(
                "INSERT INTO quiz_sessions (session_id, public_quiz, answer_keys, owner_id) VALUES (?, ?, ?, ?)",
                (session_id, json.dumps(public_quiz, ensure_ascii=False),
                 json.dumps(answer_key, ensure_ascii=False), owner_id),
            )
            connection.commit()
        finally:
            connection.close()
        return {"status": "ok", "session_id": session_id,
                "quiz": public_quiz, "evidence_page_ids": quiz_result.get("evidence_page_ids", [])}

    def get_quiz(self, session_id: str, *, owner_id: str | None = None) -> dict[str, Any]:
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT public_quiz, submitted FROM quiz_sessions WHERE session_id = ? AND owner_id IS ?",
                (session_id, owner_id),
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise KeyError("Quiz session not found")
        quiz = json.loads(row["public_quiz"])
        return {"status": "ok", "session_id": session_id,
                "submitted": bool(row["submitted"]), "quiz": quiz}

    def submit_answers(self, session_id: str, answers: dict[str, Any], *, owner_id: str | None = None) -> dict[str, Any]:
        if not isinstance(answers, dict):
            raise ValueError("answers must be an object keyed by question_id")
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT public_quiz, answer_keys, submitted FROM quiz_sessions WHERE session_id = ? AND owner_id IS ?",
                (session_id, owner_id),
            ).fetchone()
            if row is None:
                raise KeyError("Quiz session not found")
            if row["submitted"]:
                raise ValueError("This quiz session has already been submitted")

            quiz = json.loads(row["public_quiz"])
            answer_keys = json.loads(row["answer_keys"])
            evaluations = []
            question_by_id = {question["question_id"]: question
                              for question in quiz.get("questions", [])}
            for question_id, question in question_by_id.items():
                answer_key = answer_keys.get(question_id)
                if not isinstance(answer_key, dict):
                    raise ValueError("Session answer key is malformed")
                submission = answers.get(question_id)
                result = self.evaluator.evaluate(question, answer_key, submission)
                evaluations.append({"question_id": question_id, **result})

            unexpected = set(answers) - set(question_by_id)
            if unexpected:
                raise ValueError("Answers contain unknown question IDs")

            total = sum(item["score"] for item in evaluations
                        if isinstance(item["score"], (int, float)))
            maximum = sum(item["max_score"] for item in evaluations)
            payload = {"status": "ok", "session_id": session_id,
                       "submitted": True, "score": total, "maximum_score": maximum,
                       "evaluations": evaluations}
            updated = connection.execute(
                "UPDATE quiz_sessions SET submitted = 1, submission_answers = ?, evaluation_results = ?, submitted_at = ? "
                "WHERE session_id = ? AND owner_id IS ? AND submitted = 0",
                (json.dumps(answers, ensure_ascii=False), json.dumps(payload, ensure_ascii=False),
                 datetime.now(timezone.utc).isoformat(sep=" "), session_id, owner_id),
            )
            if updated.rowcount != 1:
                raise ValueError("This quiz session has already been submitted")
            connection.commit()
        finally:
            connection.close()
        return payload

    def get_feedback(self, session_id: str, *, owner_id: str | None = None) -> dict[str, Any]:
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT submitted, evaluation_results FROM quiz_sessions WHERE session_id = ? AND owner_id IS ?",
                (session_id, owner_id),
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise KeyError("Quiz session not found")
        if not row["submitted"]:
            return {"status": "not_submitted", "session_id": session_id,
                    "feedback": None, "message": "Feedback is available only after submission."}
        return json.loads(row["evaluation_results"])
