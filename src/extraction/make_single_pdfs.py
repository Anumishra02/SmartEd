import json
import pathlib
import pandas as pd
import pymupdf as fitz
from pdf_source_guard import verify_manifest_row

OUT = pathlib.Path("data/sample/single")
OUT.mkdir(parents=True, exist_ok=True)
BROKEN = {"11-Physics-1"}

m = pd.read_csv("data/sample/manifest.csv")
m = m[m["subject"].isin(["Physics", "Chemistry", "Math"]) &
      (m["split"] == "dev") & (m["status"] == "active")]

for _, r in m.iterrows():
    verify_manifest_row(r)
    gold = json.loads(pathlib.Path(f'data/sample/gold/{r["id"]}.json').read_text(encoding="utf-8"))
    if not gold["text_excerpt"].strip():
        continue
    p = int(r["page"]) - 1
    book = f'{r["class"]}-{r["subject"]}-{r["part"]}'
    src, dst = fitz.open(r["pdf"]), fitz.open()
    if book in BROKEN:                       # same flattening we gave Docling
        pix = src[p].get_pixmap(dpi=200)
        page = dst.new_page(width=pix.width, height=pix.height)
        page.insert_image(page.rect, pixmap=pix)
    else:
        dst.insert_pdf(src, from_page=p, to_page=p)
    dst.save(OUT / f'{r["id"]}.pdf')
    print("saved", r["id"])
