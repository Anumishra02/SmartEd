import hashlib
import json
from pathlib import Path
from transformers import AutoTokenizer

ROOT = Path(__file__).resolve().parent.parent
PAGES_FILE = ROOT / "data/processed/pcm_pages_v1.jsonl"
CHUNKS_FILE = ROOT / "data/processed/retrieval_chunks_dense_v1/chunks_200.jsonl"
MODEL = "sentence-transformers/all-MiniLM-L6-v2"

def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

pages = {}
with PAGES_FILE.open(encoding="utf-8") as f:
    for line in f:
        p = json.loads(line)
        pages[p["page_id"]] = p

tokenizer = AutoTokenizer.from_pretrained(MODEL, use_fast=True)

seen_ids = set()
seen_pages = set()
errors = []
total = 0
max_actual_tokens = 0
min_actual_tokens = float("inf")

with CHUNKS_FILE.open(encoding="utf-8") as f:
    for line_no, line in enumerate(f, 1):
        c = json.loads(line)
        total += 1

        if c["chunk_id"] in seen_ids:
            errors.append(f"Duplicate chunk ID at line {line_no}")
        seen_ids.add(c["chunk_id"])

        page = pages.get(c["page_id"])
        if page is None:
            errors.append(f"Unknown page ID at line {line_no}")
            continue

        seen_pages.add(c["page_id"])

        if c["text"] != page["text"][c["char_start"]:c["char_end"]]:
            errors.append(f"Source text mismatch at line {line_no}")

        if sha(c["text"]) != c["text_sha256"]:
            errors.append(f"Text hash mismatch at line {line_no}")

        for field in (
            "class", "subject", "part", "edition",
            "source_pdf", "source_sha256", "pdf_page"
        ):
            if c[field] != page[field]:
                errors.append(f"Provenance mismatch ({field}) at line {line_no}")

        encoded = tokenizer(
            c["text"],
            add_special_tokens=True,
            truncation=False
        )
        actual = len(encoded["input_ids"])
        max_actual_tokens = max(max_actual_tokens, actual)
        min_actual_tokens = min(min_actual_tokens, actual)

        if actual > 256:
            errors.append(
                f"MiniLM limit exceeded at line {line_no}: {actual} tokens"
            )

        if c["token_count"] > 200:
            errors.append(f"Configured chunk limit exceeded at line {line_no}")

print("TOTAL CHUNKS:", total)
print("UNIQUE CHUNK IDS:", len(seen_ids))
print("SOURCE PAGES COVERED:", len(seen_pages))
print("MIN ACTUAL TOKENS:", min_actual_tokens)
print("MAX ACTUAL TOKENS INCLUDING SPECIAL TOKENS:", max_actual_tokens)
print("VALIDATION ERRORS:", len(errors))

if errors:
    for error in errors[:20]:
        print("ERROR:", error)
    raise SystemExit("VALIDATION FAILED")

if len(seen_pages) != len(pages):
    raise SystemExit("Not all source pages are represented")

print("DENSE CHUNK VALIDATION: PASSED")
