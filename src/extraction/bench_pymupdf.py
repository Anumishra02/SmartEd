import json
import re
import time
import pathlib
import pandas as pd
import pymupdf as fitz
from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein
from pdf_source_guard import verify_manifest_row

m = pd.read_csv("data/sample/manifest.csv")
FIG = re.compile(r"Fig(?:ure)?\.?\s*\d+\.\d+")

def norm(s):
    return re.sub(r"\s+", " ", s).strip()

rows, docs = [], {}
for _, r in m[(m["split"] == "dev") & (m["status"] == "active")].iterrows():
    verify_manifest_row(r)
    gold_path = pathlib.Path(f'data/sample/gold/{r["id"]}.json')
    gold = json.loads(gold_path.read_text(encoding="utf-8"))
    if not gold["text_excerpt"].strip():
        continue                      # skip unfilled gold files

    if r["pdf"] not in docs:
        docs[r["pdf"]] = fitz.open(r["pdf"])
    page = docs[r["pdf"]][int(r["page"]) - 1]

    t0 = time.perf_counter()
    text = norm(page.get_text())
    seconds = time.perf_counter() - t0

    # 1. Text error: find the best matching window, then measure edits
    ref = norm(gold["text_excerpt"])
    def cer_in_text(ref, text):
        prev = [0] * (len(text) + 1)          # free start: row 0 is all zeros
        for i, rc in enumerate(ref, 1):
            cur = [i]
            for j, tc in enumerate(text, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                               prev[j - 1] + (rc != tc)))
            prev = cur
        return min(prev) / max(len(ref), 1)    # free end: best cell in last row

    ref = norm(gold["text_excerpt"])
    cer = cer_in_text(ref, text)
    if cer > 0:
        print("CER > 0 on", r["id"], "| gold:", ref)

    # 2. Figure labels found in the text
    NUM = re.compile(r"\d+\.\d+")
    found = set(NUM.findall(" ".join(FIG.findall(text))))
    want = set(n for x in gold["figure_labels"] for n in NUM.findall(x))
    label_recall = len(found & want) / len(want) if want else None

    # 3. Equations: how many gold equations have all their letters/digits in the text
    def squash(s):
        s = s.replace("\u2212", "-").replace("\u2013", "-")   # unicode minus -> "-"
        return re.sub(r"[\s{}\\^_]", "", s)

    def latex_core(eq):
        return squash(re.sub(r"\\[A-Za-z]+", "", eq))          # drop \frac, \hat, ...

    eq_scores = [
        fuzz.partial_ratio(latex_core(eq), squash(text)) / 100
        for eq in gold["equations_latex"]
    ]
    eq_rate = sum(eq_scores) / len(eq_scores) if eq_scores else None

    rows.append({
        "id": r["id"], "subject": r["subject"], "pick_reason": r["pick_reason"],
        "cer": round(cer, 3), "label_recall": label_recall,
        "eq_rough_hit": eq_rate, "seconds": round(seconds, 4),
    })

df = pd.DataFrame(rows)
if df.empty:
    print("No filled gold files found. Fill some in data/sample/gold/ first.")
    raise SystemExit
pathlib.Path("reports").mkdir(exist_ok=True)
df.to_csv("reports/bench_pymupdf.csv", index=False)

print(f"pages scored: {len(df)}")
print(df.groupby("subject")[["cer", "label_recall", "eq_rough_hit", "seconds"]].mean().round(3))
print(df.groupby("pick_reason")[["cer"]].mean().round(3))
print(df.to_string(index=False))
