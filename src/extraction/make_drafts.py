import pathlib
import pandas as pd
import pymupdf as fitz
from pdf_source_guard import verify_manifest_row

m = pd.read_csv("data/sample/manifest.csv")
out = pathlib.Path("data/sample/draft")
out.mkdir(parents=True, exist_ok=True)

docs = {}
for _, r in m[(m["split"] == "dev") & (m["status"] == "active")].iterrows():
    verify_manifest_row(r)
    if r["pdf"] not in docs:
        docs[r["pdf"]] = fitz.open(r["pdf"])
    text = docs[r["pdf"]][int(r["page"]) - 1].get_text()
    (out / f'{r["id"]}.txt').write_text(text, encoding="utf-8")
print("drafts saved:", len(list(out.glob("*.txt"))))
