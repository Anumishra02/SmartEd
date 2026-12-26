"""Build reproducible, page-preserving PCM retrieval chunks."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from transformers import AutoTokenizer

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / "data/processed/pcm_pages_v1.jsonl"
OUT = ROOT / "data/processed/retrieval_chunks_v1"

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
CHUNK_SIZES = (400, 600, 800)
OVERLAP = 80

REQUIRED_FIELDS = {
    "page_id", "class", "subject", "part", "edition",
    "source_pdf", "source_sha256", "pdf_page",
    "text", "text_sha256",
}


def sha256_text(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def load_pages():
    pages = []
    seen = set()

    with INPUT.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue

            record = json.loads(line)
            missing = REQUIRED_FIELDS - record.keys()

            if missing:
                raise ValueError(
                    f"Line {line_number}: missing fields {sorted(missing)}"
                )

            page_id = record["page_id"]

            if page_id in seen:
                raise ValueError(f"Duplicate page_id: {page_id}")

            seen.add(page_id)

            if sha256_text(record["text"]) != record["text_sha256"]:
                raise ValueError(f"Text hash mismatch: {page_id}")

            if not record["text"].strip():
                raise ValueError(f"Empty page text: {page_id}")

            pages.append(record)

    if not pages:
        raise ValueError("Canonical corpus is empty.")

    return pages


def make_chunks(page, tokenizer, chunk_size):
    text = page["text"]

    encoded = tokenizer(
        text,
        add_special_tokens=False,
        return_offsets_mapping=True,
        truncation=False,
    )

    offsets = encoded["offset_mapping"]
    token_count = len(offsets)

    if token_count == 0:
        raise ValueError(f"No tokens found for page {page['page_id']}")

    stride = chunk_size - OVERLAP
    chunks = []

    for start in range(0, token_count, stride):
        end = min(start + chunk_size, token_count)

        # Character offsets preserve the original source text exactly.
        char_start = offsets[start][0]
        char_end = offsets[end - 1][1]

        chunk_text = text[char_start:char_end]

        if not chunk_text.strip():
            raise ValueError(f"Empty chunk on page {page['page_id']}")

        text_hash = sha256_text(chunk_text)

        identity = (
            f"{page['page_id']}|{chunk_size}|{OVERLAP}|"
            f"{start}|{end}|{text_hash}"
        )
        chunk_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()

        chunks.append({
            "schema_version": "1.0",
            "chunk_id": chunk_id,
            "page_id": page["page_id"],
            "chunk_size": chunk_size,
            "overlap_tokens": OVERLAP,
            "chunk_index": len(chunks),
            "start_token": start,
            "end_token": end,
            "token_count": end - start,
            "char_start": char_start,
            "char_end": char_end,
            "class": page["class"],
            "subject": page["subject"],
            "part": page["part"],
            "edition": page["edition"],
            "source_pdf": page["source_pdf"],
            "source_sha256": page["source_sha256"],
            "pdf_page": page["pdf_page"],
            "text": chunk_text,
            "text_sha256": text_hash,
        })

        if end == token_count:
            break

    return chunks


def main():
    if not INPUT.is_file():
        raise FileNotFoundError(INPUT)

    pages = load_pages()
    print(f"Loaded and verified pages: {len(pages)}")

    print(f"Loading tokenizer: {MODEL}")
    tokenizer = AutoTokenizer.from_pretrained(
        MODEL,
        use_fast=True,
    )

    if not tokenizer.is_fast:
        raise RuntimeError("A fast tokenizer is required for exact offsets.")

    OUT.mkdir(parents=True, exist_ok=True)

    report = {
        "schema_version": "1.0",
        "input": str(INPUT.relative_to(ROOT)),
        "tokenizer": MODEL,
        "tokenizer_class": tokenizer.__class__.__name__,
        "overlap_tokens": OVERLAP,
        "source_pages": len(pages),
        "configurations": {},
    }

    for chunk_size in CHUNK_SIZES:
        output = OUT / f"chunks_{chunk_size}.jsonl"
        chunks_written = 0
        subject_counts = Counter()
        page_chunk_counts = Counter()
        token_counts = []

        # Exclusive creation protects previous results.
        with output.open("x", encoding="utf-8", newline="") as handle:
            for page in pages:
                chunks = make_chunks(page, tokenizer, chunk_size)

                for chunk in chunks:
                    handle.write(
                        json.dumps(chunk, ensure_ascii=False) + "\n"
                    )
                    chunks_written += 1
                    subject_counts[chunk["subject"]] += 1
                    page_chunk_counts[chunk["page_id"]] += 1
                    token_counts.append(chunk["token_count"])

        report["configurations"][str(chunk_size)] = {
            "file": str(output.relative_to(ROOT)),
            "chunks": chunks_written,
            "pages_with_chunks": len(page_chunk_counts),
            "min_tokens": min(token_counts),
            "median_tokens": sorted(token_counts)[len(token_counts) // 2],
            "max_tokens": max(token_counts),
            "chunks_by_subject": dict(subject_counts),
        }

        print(
            f"Created {chunk_size}-token chunks: "
            f"{chunks_written} | "
            f"pages={len(page_chunk_counts)} | "
            f"max_tokens={max(token_counts)}"
        )

    report_path = OUT / "chunking_report.json"

    with report_path.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)

    print("\nCHUNKING COMPLETE")
    print(f"Input pages: {len(pages)}")
    print(f"Output directory: {OUT}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
