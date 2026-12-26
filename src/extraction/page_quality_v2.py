import json
import re
import pandas as pd
from collections import Counter

TRUSTED = {"12-Physics-1", "12-Physics-2", "12-Biology-1", "12-Chemistry-1"}
WORD = re.compile(r"[A-Za-z]{3,}")
MIXED = re.compile(r"\b[a-z]+[A-Z][A-Za-z]*\b")

pages = [json.loads(l) for l in open("data/extracted/pages.jsonl", encoding="utf-8")]

# 1. Build vocabulary from trusted books
counts = Counter()
for r in pages:
    key = f'{r["class"]}-{r["subject"]}-{r["part"]}'
    if key in TRUSTED:
        counts.update(w.lower() for w in WORD.findall(r["text"]))
vocab = {w for w, c in counts.items() if c >= 3}
print("Vocabulary size:", len(vocab))

# 2. Score every page
rows = []
for r in pages:
    text = r["text"]
    words = WORD.findall(text)
    n = len(words)
    known = sum(w.lower() in vocab for w in words) / n if n else 0
    mixed = len(MIXED.findall(text)) / n if n else 0
    symbols = sum(not (c.isalnum() or c.isspace()) for c in text) / max(len(text), 1)
    rows.append({
        "class": r["class"], "subject": r["subject"], "part": r["part"],
        "page": r["page"], "words": n,
        "known": round(known, 3), "mixed": round(mixed, 3),
        "symbols": round(symbols, 3),
    })

df = pd.DataFrame(rows)

# 3. Decide the page type
def label(row):
    if row["words"] < 25:
        return "formula_or_short"
    if row["known"] < 0.6 or row["mixed"] > 0.03:
        return "bad"
    return "good"

df["status"] = df.apply(label, axis=1)
df.to_csv("data/extracted/page_quality_v2.csv", index=False)

summary = df.pivot_table(
    index=["class", "subject", "part"],
    columns="status", values="page", aggfunc="count", fill_value=0,
)
print(summary)