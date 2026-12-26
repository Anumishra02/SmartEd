import json
import pathlib
import random
import pandas as pd
import pymupdf as fitz
from pdf_source_guard import verify_source_pdf

SEED = 42
random.seed(SEED)

OUT = pathlib.Path("data/sample")
(OUT / "images").mkdir(parents=True, exist_ok=True)
(OUT / "gold").mkdir(parents=True, exist_ok=True)

q = pd.read_csv("data/extracted/page_quality_v2.csv")
q = q[q["page"] > 12]          # skip title and index pages

def pdf_path(cls, subject, part):
    if subject == "Biology" or (subject == "Math" and cls == 11):
        return f"data/raw_pdfs/NCERT-Class-{cls}-{subject}.pdf"
    return f"data/raw_pdfs/NCERT-Class-{cls}-{subject}-Part-{part}.pdf"

records = []
for subject, g in q.groupby("subject"):
    top_symbols = g.nlargest(max(1, int(len(g) * 0.2)), "symbols")
    broken = g[g["status"] != "good"]
    pools = [("formula_heavy", top_symbols),
             ("broken_or_short", broken),
             ("random", g)]
    used = set()
    chosen = []
    for tag, pool in pools:
        pool = pool[~pool.index.isin(used)]
        take = pool.sample(min(5, len(pool)), random_state=SEED)
        for idx, row in take.iterrows():
            used.add(idx)
            chosen.append((tag, row))
    random.shuffle(chosen)
    for i, (tag, row) in enumerate(chosen):
        records.append({
            "id": f'{row["class"]}_{subject}_{row["part"]}_p{int(row["page"])}',
            "class": int(row["class"]),
            "subject": subject,
            "part": str(row["part"]),
            "page": int(row["page"]),
            "pick_reason": tag,
            "split": "dev" if i < 10 else "test",
            "pdf": pdf_path(row["class"], subject, row["part"]),
        })

docs = {}
# Preflight every proposed book before writing a single sample or gold file.
for pdf in {r["pdf"] for r in records}:
    verify_source_pdf(pdf)

for r in records:
    if r["pdf"] not in docs:
        docs[r["pdf"]] = fitz.open(r["pdf"])
    page = docs[r["pdf"]][r["page"] - 1]
    page.get_pixmap(dpi=150).save(OUT / "images" / f'{r["id"]}.png')
    gold = OUT / "gold" / f'{r["id"]}.json'
    if not gold.exists():
        gold.write_text(json.dumps({
            "id": r["id"],
            "text_excerpt": "",
            "equations_latex": [],
            "n_figures": 0,
            "figure_labels": [],
            "notes": "",
        }, indent=2), encoding="utf-8")

pd.DataFrame(records).to_csv(OUT / "manifest.csv", index=False)
print(pd.DataFrame(records).groupby(["subject", "split"]).size())
