import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/extraction"))
import extract_text
import pdf_source_guard
from pdf_source_guard import SourcePDFError


def write_manifest(path, rows):
    fields = ["pdf", "edition", "source_sha256", "status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_active_sources_includes_external_folder_and_excludes_inactive(tmp_path, monkeypatch):
    root = tmp_path / "project"
    normal = root / "data/raw_pdfs/NCERT-Class-11-Math.pdf"
    new = root / "data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf"
    for pdf in (normal, new):
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(b"pdf")
    manifest = tmp_path / "manifest.csv"
    write_manifest(manifest, [
        {"pdf": "data/raw_pdfs/NCERT-Class-11-Math.pdf", "edition": "new", "source_sha256": "a", "status": "active"},
        {"pdf": "data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf", "edition": "new_143p", "source_sha256": "b", "status": "active"},
        {"pdf": "data/raw_pdfs/NCERT-Class-11-Physics-Part-1.pdf", "edition": "old_234p", "source_sha256": "c", "status": "frozen_evidence"},
        {"pdf": "data/raw_pdfs_old/NCERT-Class-11-Physics-Part-1_234p.pdf", "edition": "old_234p", "source_sha256": "d", "status": "archive_only"},
        {"pdf": "data/raw_pdfs/NCERT-Class-11-Biology.pdf", "edition": "unknown", "source_sha256": "", "status": "out_of_scope"},
    ])
    monkeypatch.setattr(extract_text, "ROOT", root)
    monkeypatch.setattr(extract_text, "verify_source_pdf", lambda pdf, expected, allowed: {
        "pdf": str(pdf.relative_to(root)).replace("\\", "/"), "edition": "new_143p" if "143p" in pdf.name else "new",
        "source_sha256": expected, "status": "active",
    })
    sources = extract_text.active_sources(manifest)
    assert [pdf for pdf, _ in sources] == [normal.resolve(), new.resolve()]
    identity = extract_text._identity_from_record(sources[1][1])
    assert identity == {"class": 11, "subject": "Physics", "part": "1"}
    assert sources[1][1]["edition"] == "new_143p"


def test_missing_active_source_fails_with_record_path(tmp_path, monkeypatch):
    root = tmp_path / "project"
    manifest = tmp_path / "manifest.csv"
    missing = "data/raw_pdfs/NCERT-Class-11-Math.pdf"
    write_manifest(manifest, [{"pdf": missing, "edition": "new", "source_sha256": "a", "status": "active"}])
    monkeypatch.setattr(extract_text, "ROOT", root)
    with pytest.raises(SourcePDFError, match="expects missing PDF"):
        extract_text.active_sources(manifest)


def test_duplicate_active_paths_fail(tmp_path, monkeypatch):
    root = tmp_path / "project"
    pdf = root / "data/raw_pdfs/NCERT-Class-11-Math.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"pdf")
    manifest = tmp_path / "manifest.csv"
    row = {"pdf": "data/raw_pdfs/NCERT-Class-11-Math.pdf", "edition": "new", "source_sha256": "a", "status": "active"}
    write_manifest(manifest, [row, row])
    monkeypatch.setattr(extract_text, "ROOT", root)
    monkeypatch.setattr(extract_text, "verify_source_pdf", lambda pdf, expected, allowed: row)
    with pytest.raises(SourcePDFError, match="Duplicate active manifest PDF path"):
        extract_text.active_sources(manifest)


def test_manifest_hash_mismatch_fails(tmp_path, monkeypatch):
    root = tmp_path / "project"
    pdf = root / "data/raw_pdfs/NCERT-Class-11-Math.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"pdf")
    manifest = tmp_path / "manifest.csv"
    import hashlib
    registered_hash = hashlib.sha256(b"expected file bytes").hexdigest()
    write_manifest(manifest, [{"pdf": str(pdf), "edition": "new", "source_sha256": registered_hash, "status": "active"}])
    monkeypatch.setattr(extract_text, "ROOT", root)
    monkeypatch.setattr(pdf_source_guard, "BOOK_MANIFEST", manifest)
    with pytest.raises(SourcePDFError, match="Source SHA-256 mismatch"):
        extract_text.active_sources(manifest)


def test_output_refuses_existing_file(tmp_path, monkeypatch):
    output = tmp_path / "pages_manifest_v1.jsonl"
    output.write_text("preserve", encoding="utf-8")
    monkeypatch.setattr(extract_text, "active_sources", lambda _manifest: [])
    with pytest.raises(FileExistsError):
        extract_text.extract(output_path=output, manifest_path=tmp_path / "not-used.csv")
    assert output.read_text(encoding="utf-8") == "preserve"


def test_page_filter_provenance_and_physical_numbers(tmp_path, monkeypatch):
    pdf = tmp_path / "NCERT-Class-11-Physics-Part-1_143p.pdf"
    pdf.write_bytes(b"placeholder")
    source = {"pdf": str(pdf), "edition": "new_143p", "source_sha256": "abc"}
    class Page:
        def __init__(self, text): self.text = text
        def get_text(self): return self.text
    class Doc:
        def __enter__(self): return iter([Page("x" * 49), Page("  " + "ü" * 50 + "  ")])
        def __exit__(self, *_): pass
    monkeypatch.setattr(extract_text, "active_sources", lambda _manifest: [(pdf, source)])
    monkeypatch.setattr(extract_text.fitz, "open", lambda _pdf: Doc())
    output = tmp_path / "out.jsonl"
    counts = extract_text.extract(output, tmp_path / "manifest.csv")
    records = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert list(counts.values()) == [1]
    assert records == [{
        "class": 11, "subject": "Physics", "part": "1", "edition": "new_143p",
        "source_pdf": str(pdf), "source_sha256": "abc", "page": 2, "text": "ü" * 50,
    }]
