from pathlib import Path
import sys

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from api.curriculum import Curriculum
from api.main import create_app


def test_public_demo_runs_without_private_textbook_assets_or_provider(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_TEXT_MODEL", raising=False)
    catalog = Curriculum(tmp_path)
    app = create_app(tmp_path / "demo.sqlite3", curriculum=catalog, use_hybrid=True, provider=None)

    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["mode"] == "offline"
        assert health["textbook_assets"] is False
        assert health["hybrid_retrieval"] is False
        assert health["chapters"] == 74

        session = client.get("/api/session").json()
        assert session["features"]["ai"] is False
        assert session["features"]["textbook_assets_available"] is False

        chapters = client.get("/api/chapters?grade=11&subject=Physics").json()
        assert chapters
        chapter_id = chapters[0]["id"]
        lesson = client.get(f"/api/chapters/{chapter_id}").json()
        assert lesson["study_note"]

        practice = client.post("/api/practice", json={
            "grade": 11, "subject": "Physics", "chapter_id": chapter_id,
            "mode": "curriculum", "count": 1,
        }).json()
        assert practice["status"] == "ok"
        question = practice["quiz"]["questions"][0]
        result = client.post(
            f"/api/practice/{practice['session_id']}/submit",
            json={"answers": {question["question_id"]: question["options"][0]["id"]}},
        )
        assert result.status_code == 200
        assert result.json()["evaluations"][0]["status"] == "graded"

        dashboard = client.get("/api/dashboard?grade=11").json()
        assert dashboard["quiz_count"] == 1

        tutor = client.post("/api/tutor", json={
            "grade": 11, "subject": "Physics", "question": "Explain Newton's laws of motion."
        }).json()
        assert tutor["status"] in {"insufficient_evidence", "generation_unavailable"}
        assert tutor["answer"] is None
