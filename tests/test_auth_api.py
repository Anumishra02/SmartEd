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

        duplicate = client.post("/api/auth/register", json={
            "email": "STUDENT@example.com",
            "name": "Different Name",
            "grade": 11,
            "password": "a different strong password",
        })
        assert duplicate.status_code == 409
        assert duplicate.json()["detail"] == {
            "code": "email_already_linked",
            "message": "This email is already linked to a SmartEd account.",
        }
        assert len(FakeSMTP.sent) == 1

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


def test_local_registration_returns_verification_link_without_smtp(tmp_path, monkeypatch):
    monkeypatch.delenv("SMARTED_SMTP_HOST", raising=False)
    monkeypatch.setenv("SMARTED_DEV_AUTH_LINKS", "1")
    monkeypatch.setenv("SMARTED_ENV", "development")
    monkeypatch.setenv("SMARTED_PUBLIC_URL", "http://testserver")
    app = create_app(tmp_path / "local-auth.sqlite3", curriculum=Curriculum(tmp_path), use_hybrid=False, provider=None)
    with TestClient(app) as client:
        response = client.post("/api/auth/register", json={
            "email": "local@example.com",
            "name": "Local Student",
            "grade": 11,
            "password": "a very strong password",
        })
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "verification_required"
        assert payload["verification_url"].startswith("http://testserver/auth/verify?token=")
        token = parse_qs(urlparse(payload["verification_url"]).query)["token"][0]
        assert client.post("/api/auth/verify", json={"token": token}).status_code == 200


def test_registration_without_smtp_or_dev_links_rolls_back_pending_account(tmp_path, monkeypatch):
    monkeypatch.delenv("SMARTED_SMTP_HOST", raising=False)
    monkeypatch.delenv("SMARTED_DEV_AUTH_LINKS", raising=False)
    app = create_app(tmp_path / "rollback-auth.sqlite3", curriculum=Curriculum(tmp_path), use_hybrid=False, provider=None)
    with TestClient(app) as client:
        payload = {
            "email": "retry@example.com",
            "name": "Retry Student",
            "grade": 11,
            "password": "a very strong password",
        }
        response = client.post("/api/auth/register", json=payload)
        assert response.status_code == 503
        retry = client.post("/api/auth/register", json=payload)
        assert retry.status_code == 503
        assert "Email delivery is not configured" in retry.json()["detail"]


def test_pending_registration_can_request_new_local_verification_link(tmp_path, monkeypatch):
    monkeypatch.delenv("SMARTED_SMTP_HOST", raising=False)
    monkeypatch.setenv("SMARTED_DEV_AUTH_LINKS", "1")
    monkeypatch.setenv("SMARTED_ENV", "development")
    monkeypatch.setenv("SMARTED_PUBLIC_URL", "http://testserver")
    app = create_app(tmp_path / "pending-auth.sqlite3", curriculum=Curriculum(tmp_path), use_hybrid=False, provider=None)
    with TestClient(app) as client:
        payload = {"email": "pending@example.com", "name": "Pending", "grade": 11,
                   "password": "a very strong password"}
        first = client.post("/api/auth/register", json=payload)
        second = client.post("/api/auth/register", json=payload)
        assert first.status_code == second.status_code == 200
        assert first.json()["registration_resumed"] is False
        assert second.json()["registration_resumed"] is True
        assert first.json()["verification_url"] != second.json()["verification_url"]
        token = parse_qs(urlparse(second.json()["verification_url"]).query)["token"][0]
        assert client.post("/api/auth/verify", json={"token": token}).status_code == 200
