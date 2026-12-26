"""Extract native text from manifest-approved PCM source PDFs."""
import csv
import json
import pathlib
import re

import pymupdf as fitz

from pdf_source_guard import ROOT, SourcePDFError, verify_source_pdf

MANIFEST = ROOT / "data/manifest_books.csv"
OUT = ROOT / "data/extracted"
OUTPUT = OUT / "pages_manifest_v1.jsonl"


def _identity_from_record(record):
    """Use manifest identity fields when present; derive only absent fields from filename."""
    name = pathlib.Path(record["pdf"]).name
    match = re.match(
        r"NCERT-Class-(\d+)-([^-]+?)(?:-Part-(\d+))?(?:_\d+p)?\.pdf$",
        name,
        re.IGNORECASE,
    )
    if not match:
        raise SourcePDFError(
            f"Manifest record {record.get('pdf')!r} lacks class/subject/part metadata "
            "and its filename does not follow the supported NCERT naming pattern"
        )
    cls, subject, part = match.groups()
    return {
        "class": record.get("class") or int(cls),
        "subject": record.get("subject") or subject,
        "part": str(record.get("part") or part or "1"),
    }


def active_sources(manifest_path=MANIFEST):
    """Return verified active rows; fail closed on missing or duplicate source paths."""
    with pathlib.Path(manifest_path).open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    active = [row for row in rows if row.get("status") == "active"]
    seen = {}
    sources = []
    for row in active:
        rel_path = row.get("pdf", "").strip()
        if not rel_path:
            raise SourcePDFError(f"Active manifest record has no pdf path: {row!r}")
        pdf = pathlib.Path(rel_path)
        if not pdf.is_absolute():
            pdf = ROOT / pdf
        pdf = pdf.resolve()
        canonical = str(pdf).casefold()
        if canonical in seen:
            raise SourcePDFError(
                f"Duplicate active manifest PDF path {pdf}: records "
                f"{seen[canonical]!r} and {row!r}"
            )
        seen[canonical] = row
        if not pdf.is_file():
            raise SourcePDFError(
                f"Active manifest record {row!r} expects missing PDF at {pdf}"
            )
        if not row.get("source_sha256", "").strip():
            raise SourcePDFError(
                f"Active manifest record {row!r} has no source_sha256 for {pdf}"
            )
        if not row.get("edition", "").strip():
            raise SourcePDFError(
                f"Active manifest record {row!r} has no edition metadata for {pdf}"
            )
        # The guard checks the registry status and content hash, and compares the
        # manifest's expected hash against the registered hash.
        verified = verify_source_pdf(pdf, row.get("source_sha256"), ("active",))
        sources.append((pdf, verified))
    return sources


def extract(output_path=OUTPUT, manifest_path=MANIFEST):
    sources = active_sources(manifest_path)
    destination = pathlib.Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    records_written = 0
    page_counts = {}
    # Exclusive creation prevents accidentally replacing a prior manifest run.
    with destination.open("x", encoding="utf-8", newline="") as handle:
        for pdf, source in sources:
            identity = _identity_from_record(source)
            count = 0
            with fitz.open(pdf) as doc:
                for index, page in enumerate(doc):
                    text = page.get_text().strip()
                    if len(text) < 50:
                        continue
                    record = {
                        **identity,
                        "edition": source["edition"],
                        "source_pdf": source["pdf"],
                        "source_sha256": source["source_sha256"].lower(),
                        "page": index + 1,
                        "text": text,
                    }
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                    count += 1
            page_counts[source["pdf"]] = count
            records_written += count
            print(f"done: {pdf.name} | extracted_pages={count}")
    print(f"Saved {records_written} pages to {destination}")
    return page_counts


if __name__ == "__main__":
    extract()
