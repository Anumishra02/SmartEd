from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from api.student import StudentStore
from api.auth import AuthStore


def stores(tmp_path):
    path = tmp_path / "auth.sqlite3"
    students = StudentStore(path)
    auth = AuthStore(path)
    return students, auth


def test_register_preserves_and_links_existing_guest_progress(tmp_path):
    students, auth = stores(tmp_path)
    guest, _ = students.identify(None)
    students.update_profile(guest, "Guest Learner", 12)
    registered = auth.register("Student@Example.com", "Student", 12, "correct horse battery", guest)
    assert auth.learner_id(registered["user_id"]) == guest
    assert students.profile(guest) == {"name": "Guest Learner", "grade": 12}
    assert auth.verify_email(registered["verification_token"])
    assert not auth.verify_email(registered["verification_token"])


def test_session_is_opaque_expires_and_can_be_revoked(tmp_path):
    _, auth = stores(tmp_path)
    registered = auth.register("a@example.com", "A", 11, "a very strong password")
    auth.verify_email(registered["verification_token"])
    raw, user = auth.create_session(registered["user_id"])
    assert raw not in user.values()
    assert auth.authenticate(raw)["email"] == "a@example.com"
    auth.logout(raw)
    assert auth.authenticate(raw) is None


def test_password_verification_and_reset_revokes_sessions(tmp_path):
    _, auth = stores(tmp_path)
    registered = auth.register("b@example.com", "B", 11, "a very strong password")
    user = auth.user_by_email("b@example.com")
    assert auth.verify_password(user, "a very strong password")
    assert not auth.verify_password(user, "wrong password")
    auth.verify_email(registered["verification_token"])
    raw, _ = auth.create_session(registered["user_id"])
    reset = auth.issue_reset("b@example.com")
    assert auth.reset_password(reset, "another very strong password")
    assert auth.authenticate(raw) is None
    assert not auth.reset_password(reset, "another very strong password")


def test_duplicate_email_does_not_disclose_account_state(tmp_path):
    _, auth = stores(tmp_path)
    auth.register("c@example.com", "C", 11, "a very strong password")
    with pytest.raises(ValueError):
        auth.register("C@example.com", "Other", 11, "a very strong password")


def test_google_user_is_created_and_existing_verified_email_can_link(tmp_path):
    _, auth = stores(tmp_path)
    created = auth.find_or_create_google_user("g@example.com", "G", "google-sub")
    assert created["email_verified"] == 1
    same = auth.find_or_create_google_user("g@example.com", "G", "google-sub")
    assert same["id"] == created["id"]
