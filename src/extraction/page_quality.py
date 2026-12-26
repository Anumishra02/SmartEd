import json
import re
import pandas as pd

COMMON = {"the", "and", "of", "is", "to", "in", "that", "are", "for", "with"}

rows = []
with open("data/extracted/pages.jsonl", encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        words = re.findall(r"[a-zA-Z]+", r["text"].lower())
        rate = sum(w in COMMON for w in words) / len(words) if words else 0
        rows.append({
            "class": r["class"], "subject": r["subject"],
            "part": r["part"], "page": r["page"], "rate": rate,
        })

df = pd.DataFrame(rows)
df["bad"] = df["rate"] < 0.08
df.to_csv("data/extracted/page_quality.csv", index=False)

summary = df.groupby(["class", "subject", "part"]).agg(
    pages=("page", "count"),
    bad_pages=("bad", "sum"),
    mean_rate=("rate", "mean"),
).reset_index()
summary["bad_pct"] = (100 * summary["bad_pages"] / summary["pages"]).round(1)
print(summary.to_string(index=False))