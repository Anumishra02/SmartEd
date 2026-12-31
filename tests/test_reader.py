from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from api.curriculum import Curriculum
from api.main import create_app
from extraction import pdf_source_guard


def make_reader(tmp_path, monkeypatch):
    path = tmp_path / "school-volume.pdf"
    with pymupdf.open() as document:
        for number in range(1, 6):
            document.new_page().insert_text((72, 72), f"Original reader fixture page {number}")
        document.set_toc([[1, "Units and Measurements", 4]])
        document.save(path)
    digest = sha256(path.read_bytes()).hexdigest()
    inventory = tmp_path / "books.csv"
    inventory.write_text(f"pdf,status,source_sha256\n{path},active,{digest}\n", encoding="utf-8")
    monkeypatch.setattr(pdf_source_guard, "BOOK_MANIFEST", inventory)
    mapping = tmp_path / "page-map.json"
    mapping.write_text(json.dumps({"chapters": [{"class": 11, "subject": "Physics", "chapter_number": 1,
                                                "source_pdf": path.name, "source_sha256": digest,
                                                "mapped_physical_pages": [{"page_id": "b" * 64, "printed_page": 3,
                                                                           "physical_pdf_page": 2}]}]}), encoding="utf-8")
    app = create_app(tmp_path / "students.sqlite3", curriculum=Curriculum(tmp_path, page_map=mapping))
    return app, digest, path, inventory


def test_reader_uses_registered_volume_and_verified_numbering(tmp_path, monkeypatch):
    app, book, path, inventory = make_reader(tmp_path, monkeypatch)
    with TestClient(app) as client:
        client.get("/api/session")
        metadata = client.get("/api/reader/chapters/11-physics-1").json()
        assert metadata["id"] == book and metadata["page_count"] == 5
        assert metadata["printed_pages"] == {"2": 3} and metadata["chapter_start"] == 2
        assert str(path) not in json.dumps(metadata)
        uri = f"/api/reader/books/{book}/pages"
        texture = client.get(f"{uri}/5?dpi=240")
        assert texture.headers["content-type"] == "image/png"
        assert texture.headers["cache-control"] == "no-store"
        assert "fixture" in [word[-1] for word in client.get(f"{uri}/5/words").json()["words"]]
        assert client.get(f"{uri}/6").status_code == 404
        assert client.get(f"{uri}/1?dpi=999").status_code == 422
        inventory.write_text(f"pdf,status,source_sha256\n{path},frozen_evidence,{book}\n", encoding="utf-8")
        assert client.get(f"{uri}/5?dpi=240").status_code == 404


def test_reader_persists_account_positions_and_bookmarks_by_owner(tmp_path, monkeypatch):
    app, book, _, _ = make_reader(tmp_path, monkeypatch)
    monkeypatch.setenv("SMARTED_ENV", "development")
    monkeypatch.setenv("SMARTED_DEV_AUTH_LINKS", "1")
    with TestClient(app) as client:
        email = "reader-fixture@example.test"
        password = "Reader test password"
        register = client.post("/api/auth/register", json={"email": email, "password": password, "name": "Student", "grade": 11})
        token = parse_qs(urlsplit(register.json()["verification_url"]).query)["token"][0]
        assert client.post("/api/auth/verify", json={"token": token}).status_code == 200
        assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200
        uri = f"/api/reader/books/{book}"
        assert client.put(f"{uri}/position", json={"page": 5}).status_code == 200
        assert client.put(f"{uri}/bookmarks/3", json={"note": "Check this diagram"}).status_code == 200
        assert client.put(f"{uri}/bookmarks/2", json={"note": ""}).status_code == 200
        assert client.put(f"{uri}/position", json={"page": 12}).status_code == 404
        client.cookies.clear()
        client.get("/api/session")
        info = "/api/reader/chapters/11-physics-1"
        assert client.get(info).json()["reading"] == {"page": None, "bookmarks": []}
        assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200
        assert client.get(info).json()["reading"] == {"page": 5, "bookmarks": [{"page": 2, "note": ""}, {"page": 3, "note": "Check this diagram"}]}
        assert client.delete(f"{uri}/bookmarks/2").status_code == 200
        assert client.get(info).json()["reading"]["bookmarks"] == [{"page": 3, "note": "Check this diagram"}]


def test_reader_does_not_offer_public_demo_an_unregistered_pdf(tmp_path):
    app = create_app(tmp_path / "students.sqlite3", curriculum=Curriculum(tmp_path))
    with TestClient(app) as client:
        client.get("/api/session")
        response = client.get("/api/reader/chapters/11-physics-1")
        assert response.status_code == 404
        assert "study note" in response.json()["detail"]
