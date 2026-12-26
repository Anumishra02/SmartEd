from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from api.curriculum import Curriculum
from api.main import create_app
from quiz.session import QuizSessionManager


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return create_app(tmp_path / "students.sqlite3", curriculum=Curriculum(tmp_path), use_hybrid=False)


def test_offline_learning_journey_and_student_isolation(app):
    with TestClient(app) as student, TestClient(app) as other:
        assert student.get("/api/dashboard?grade=11").status_code == 401
        assert student.get("/api/session").json()["features"]["ai"] is False
        other.get("/api/session")
        assert student.put("/api/profile", json={"name": "Asha", "grade": 12}).json()["name"] == "Asha"
        assert other.get("/api/session").json()["profile"] == {"name": "", "grade": 11}
        assert student.get("/api/chapters?grade=12&subject=Chemistry").json()[0]["title"] == "Solutions"
        assert student.put("/api/chapters/12-chemistry-1/activity", json={"completed": True, "saved": True}).is_success
        practice = student.post("/api/practice", json={"grade": 12, "subject": "Chemistry", "chapter_id": "12-chemistry-1"}).json()
        question, = practice["quiz"]["questions"]
        assert "answer_key" not in practice and "correct_answer" not in question
        path = f"/api/practice/{practice['session_id']}"
        assert other.get(path).status_code == 404
        wrong = next(option["id"] for option in question["options"] if option["text"] != "0.40 mol/kg")
        answers = {"answers": {question["question_id"]: wrong}}
        assert other.post(path + "/submit", json=answers).status_code == 404
        assert student.post(path + "/submit", json=answers).json()["score"] == 0
        assert student.post(path + "/submit", json=answers).status_code == 409
        assert student.get(path).json()["feedback"]["maximum_score"] == 1
        progress = student.get("/api/dashboard?grade=12").json()
        assert progress["completed"] == 1 and progress["quiz_count"] == 1
        assert progress["revision"][0]["ready"] is True
        assert student.post("/api/revision/12-chemistry-1", json={"recalled": True}).is_success
        assert student.get("/api/dashboard?grade=12").json()["revision"][0]["ready"] is False
        tutor = student.post("/api/tutor", json={"grade": 12, "subject": "Chemistry", "question": "What are molarity and molality?"}).json()
        assert tutor["study_notes"][0]["id"] == "12-chemistry-1"
        assert student.get("/api/pages/unknown").status_code == 404


def test_two_simultaneous_submissions_have_one_winner(tmp_path):
    manager = QuizSessionManager(tmp_path / "quizzes.sqlite3")
    original = Curriculum(tmp_path).quiz(grade=11, subject="Physics", chapter_id="11-physics-2")
    session_id = manager.create_session(quiz_result=original, owner_id="student")["session_id"]

    def submit():
        try:
            manager.submit_answers(session_id, {}, owner_id="student")
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as threads:
        assert sum(threads.map(lambda _: submit(), range(2))) == 1
