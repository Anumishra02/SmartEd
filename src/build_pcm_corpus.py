import json
import hashlib
from pathlib import Path
from collections import Counter

SOURCE = Path("data/extracted/pages_manifest_v1.jsonl")
OUT = Path("data/processed/pcm_pages_v1.jsonl")
REPORT = Path("reports/pcm_corpus_v1.json")

def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

if not SOURCE.is_file():
    raise FileNotFoundError(SOURCE)

OUT.parent.mkdir(parents=True, exist_ok=True)
REPORT.parent.mkdir(parents=True, exist_ok=True)

if OUT.exists() or REPORT.exists():
    raise FileExistsError("Output already exists. Refusing to overwrite.")

records = []
seen = set()
subjects = Counter()
classes = Counter()
editions = Counter()
sources = {}

with SOURCE.open(encoding="utf-8") as f:
    for line_number, line in enumerate(f, 1):
        if not line.strip():
            continue

        row = json.loads(line)
        required = [
            "class", "subject", "part", "edition",
            "source_pdf", "source_sha256", "page", "text"
        ]

        missing = [k for k in required if k not in row]
        if missing:
            raise ValueError(f"Missing fields at line {line_number}: {missing}")

        text = row["text"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Empty text at line {line_number}")

        source_hash = row["source_sha256"]
        if len(source_hash) != 64:
            raise ValueError(f"Invalid source SHA-256 at line {line_number}")

        identity = (
            str(row["class"]), row["subject"], str(row["part"]),
            row["edition"], source_hash, int(row["page"])
        )

        if identity in seen:
            raise ValueError(f"Duplicate source page: {identity}")
        seen.add(identity)

        identity_text = "|".join(map(str, identity))
        page_id = hashlib.sha256(
            identity_text.encode("utf-8")
        ).hexdigest()

        record = {
            "schema_version": "1.0",
            "page_id": page_id,
            "class": str(row["class"]),
            "subject": row["subject"],
            "part": str(row["part"]),
            "edition": row["edition"],
            "source_pdf": row["source_pdf"],
            "source_sha256": source_hash,
            "pdf_page": int(row["page"]),
            "text": text,
            "text_sha256": hashlib.sha256(
                text.encode("utf-8")
            ).hexdigest()
        }

        records.append(record)
        subjects[row["subject"]] += 1
        classes[str(row["class"])] += 1
        editions[row["edition"]] += 1

        sources[row["source_pdf"]] = {
            "sha256": source_hash
        }

with OUT.open("x", encoding="utf-8", newline="\n") as f:
    for record in records:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

report = {
    "schema_version": "1.0",
    "source_manifest": str(SOURCE),
    "source_manifest_sha256": sha256_file(SOURCE),
    "output_file": str(OUT),
    "output_sha256": sha256_file(OUT),
    "total_pages": len(records),
    "unique_page_ids": len(seen),
    "empty_pages": 0,
    "subjects": dict(subjects),
    "classes": dict(classes),
    "editions": dict(editions),
    "source_count": len(sources),
    "sources": sources
}

with REPORT.open("x", encoding="utf-8") as f:
    json.dump(report, f, indent=2, ensure_ascii=False)

print("PCM CORPUS BUILD SUCCESSFUL")
print("Pages:", len(records))
print("Unique IDs:", len(seen))
print("Subjects:", dict(subjects))
print("Classes:", dict(classes))
print("Editions:", dict(editions))
print("Source PDFs:", len(sources))
print("Corpus:", OUT)
print("SHA-256:", report["output_sha256"])
print("Report:", REPORT)
