from email.message import EmailMessage
from pathlib import Path
import re
import sys
from urllib.parse import urlparse, parse_qs

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from api.main import create_app
from api.curriculum import Curriculum


class FakeSMTP:
    sent = []

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self):
        pass

    def login(self, *args):
        pass

    def send_message(self, message: EmailMessage):
        self.sent.append(message)


def test_register_verify_login_logout_preserves_guest_progress(tmp_path, monkeypatch):
    monkeypatch.setenv("SMARTED_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("SMARTED_PUBLIC_URL", "http://testserver")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)
    FakeSMTP.sent.clear()

    app = create_app(tmp_path / "smarted.sqlite3", curriculum=Curriculum(tmp_path), use_hybrid=False, provider=None)
    with TestClient(app) as client:
        guest = client.get("/api/session").json()
        client.put("/api/profile", json={"name": "Guest Student", "grade": 12})
        client.put("/api/chapters/12-chemistry-1/activity", json={"completed": True})

        response = client.post("/api/auth/register", json={
            "email": "student@example.com",
            "name": "Student",
            "grade": 12,
            "password": "a very strong password",
        })
        assert response.status_code == 200
        assert response.json()["status"] == "verification_sent"
        assert len(FakeSMTP.sent) == 1

        body = FakeSMTP.sent[0].get_content()
        token = parse_qs(urlparse(re.search(r"http://testserver/auth/verify\?token=([^\s]+)", body).group(0)).query)["token"][0]
        verified = client.post("/api/auth/verify", json={"token": token})
        assert verified.status_code == 200

        login = client.post("/api/auth/login", json={
            "email": "student@example.com",
            "password": "a very strong password",
        })
        assert login.status_code == 200
        assert login.json()["auth"]["authenticated"] is True

        session = client.get("/api/session").json()
        assert session["auth"]["email"] == "student@example.com"
        assert session["profile"] == {"name": "Guest Student", "grade": 12}
        assert client.get("/api/dashboard?grade=12").json()["completed"] == 1

        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/dashboard?grade=12").status_code == 401
