"""Page-level native text triage; held-out test pages are excluded by metadata."""
import collections
import csv
import json
import pathlib
import re

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "data/extracted/pages_manifest_v1.jsonl"
SAMPLE_MANIFEST = ROOT / "data/sample/manifest.csv"
OUT = ROOT / "reports/text_health_v1.csv"

# The sample manifest's page field is the physical PDF page passed directly to
# the page renderer. Read only split/source/page metadata; never score test text.
with SAMPLE_MANIFEST.open(encoding="utf-8-sig", newline="") as f:
    sample_rows = list(csv.DictReader(f))
test_pages = {
    (row["pdf"].replace("\\", "/").casefold(), int(row["page"]))
    for row in sample_rows
    if row.get("split") == "test" and row.get("pdf") and row.get("page", "").isdigit()
}

def source_path(r):
    return str(r["source_pdf"]).replace("\\", "/").casefold()

recs = []
record_count = 0
excluded = 0
keys = None
marker = b', "text":'
with SRC.open("rb") as f:
    while True:
        prefix = bytearray()
        while not prefix.endswith(marker):
            char = f.read(1)
            if not char:
                break
            prefix.extend(char)
        if not prefix:
            break
        if not prefix.endswith(marker):
            raise ValueError(f"Truncated JSONL record in {SRC}")
        record_count += 1
        metadata = json.loads(bytes(prefix[:-len(marker)]).rstrip().rstrip(b",") + b"}")
        key = (source_path(metadata), int(metadata["page"]))
        if key in test_pages:
            excluded += 1
            # Discard test text bytes without decoding or retaining them.
            while True:
                char = f.read(1)
                if not char or char == b"\n":
                    break
            continue
        remainder = f.readline()
        record = json.loads(bytes(prefix) + remainder)
        if keys is None:
            keys = sorted(record.keys())
        recs.append(record)

print("file:", SRC, "| records:", record_count)
if not recs:
    raise RuntimeError(f"No non-held-out records found in {SRC}")
print("keys:", keys)
TEXT = next(k for k in ("text", "page_text", "content") if k in recs[0])
PAGE = next(k for k in ("pdf_page", "pdf_page_1based", "page", "page_number") if k in recs[0])
print("held-out test records excluded by metadata:", excluded)

WORD = re.compile(r"[A-Za-z]{3,}")
MIXED = re.compile(r"\b[a-z]+[A-Z][A-Za-z]*\b")
name = lambda r: pathlib.Path(r["source_pdf"]).name

# Vocabulary from Class 12 Physics and Chemistry Part 1, excluding test pages.
count = collections.Counter()
for r in recs:
    if any(k in name(r) for k in ("Class-12-Physics", "Class-12-Chemistry-Part-1")):
        count.update(w.lower() for w in WORD.findall(r[TEXT]))
vocab = {w for w, c in count.items() if c >= 3}

rows = []
for r in recs:
    words = WORD.findall(r[TEXT])
    n = len(words)
    known = sum(w.lower() in vocab for w in words) / n if n else 0
    mixed = len(MIXED.findall(r[TEXT])) / n if n else 0
    status = "short" if n < 25 else ("bad" if (known < 0.6 or mixed > 0.03) else "good")
    rows.append({
        "source": name(r), "edition": r.get("edition"), "page": r[PAGE],
        "words": n, "known": round(known, 3), "mixed": round(mixed, 3),
        "status": status,
    })

df = pd.DataFrame(rows)
OUT.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(OUT, index=False)
print("per-page output:", OUT, "| scored records:", len(df))
print(df.pivot_table(index="source", columns="status", values="page",
                     aggfunc="count", fill_value=0))
