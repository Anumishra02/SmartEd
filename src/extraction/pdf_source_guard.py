"""Fail-closed SHA-256 checks for source PDFs registered in data/manifest_books.csv."""
import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOOK_MANIFEST = ROOT / "data/manifest_books.csv"


class SourcePDFError(RuntimeError):
    pass


def _canonical(path):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    return str(path.resolve()).casefold()


def source_record(path):
    if not BOOK_MANIFEST.exists():
        raise SourcePDFError(f"Missing source inventory: {BOOK_MANIFEST}")
    wanted = _canonical(path)
    with BOOK_MANIFEST.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if _canonical(row["pdf"]) == wanted:
                return row
    raise SourcePDFError(f"Source PDF is not registered in {BOOK_MANIFEST}: {path}")


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_source_pdf(path, expected_sha256=None, allowed_statuses=("active",)):
    """Verify a registered file before parsing it; rejects missing, frozen, or changed inputs."""
    record = source_record(path)
    status = record.get("status", "")
    if status not in allowed_statuses:
        raise SourcePDFError(
            f"Refusing to parse {path}: registry status is {status!r}; "
            f"allowed statuses are {tuple(allowed_statuses)!r}"
        )
    registered = record.get("source_sha256", "").strip().lower()
    if not registered:
        raise SourcePDFError(f"No registered SHA-256 for source PDF: {path}")
    if expected_sha256 and expected_sha256.strip().lower() != registered:
        raise SourcePDFError(
            f"Manifest/registry hash disagreement for {path}: "
            f"row={expected_sha256}, registry={registered}"
        )
    resolved = Path(path)
    if not resolved.is_absolute():
        resolved = ROOT / resolved
    if not resolved.is_file():
        raise SourcePDFError(f"Registered source PDF is missing: {resolved}")
    actual = sha256_file(resolved)
    if actual.lower() != registered:
        raise SourcePDFError(
            f"Source SHA-256 mismatch; refusing to parse {resolved}: "
            f"expected {registered}, got {actual}"
        )
    return record


def verify_manifest_row(row):
    """Verify an active sample-manifest row and reject frozen/test/unavailable rows."""
    status = str(row.get("status", ""))
    if status != "active":
        raise SourcePDFError(
            f"Refusing to parse manifest row {row.get('id', '<unknown>')}: "
            f"status is {status!r}, expected 'active'"
        )
    return verify_source_pdf(row["pdf"], row.get("source_sha256"), ("active",))
