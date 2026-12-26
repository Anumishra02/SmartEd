import io
import json
import pathlib
import re
import sys
import time

import pandas as pd
import pymupdf as fitz
from rapidfuzz import fuzz
from pdf_source_guard import verify_manifest_row

TOOL = sys.argv[1] if len(sys.argv) > 1 else "pymupdf"
SPLIT = sys.argv[2] if len(sys.argv) > 2 else "dev"
PCM = ["Physics", "Chemistry", "Math"]

CACHE = pathlib.Path(f"data/sample/tool_out/{TOOL}")
CACHE.mkdir(parents=True, exist_ok=True)


# ---------- the tools ----------
def read_pymupdf(page):
    return page.get_text()


def read_tesseract(page):
    import pytesseract
    from PIL import Image
    pytesseract.pytesseract.tesseract_cmd = (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    )
    pix = page.get_pixmap(dpi=300)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(img, lang="eng")


TOOLS = {"pymupdf": read_pymupdf, "tesseract": read_tesseract,
         "docling": lambda page: "", "mineru": lambda page: ""}
if TOOL not in TOOLS:
    raise SystemExit(f"Unknown tool {TOOL}. Use one of: {list(TOOLS)}")


# ---------- the scorer (same for every tool) ----------
def norm(s):
    s = (s.replace("\u2018", "'").replace("\u2019", "'")
          .replace("\u201c", '"').replace("\u201d", '"')
          .replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-"))
    return re.sub(r"\s+", " ", s).strip()


def cer_in_text(ref, text):
    prev = [0] * (len(text) + 1)
    for i, rc in enumerate(ref, 1):
        cur = [i]
        for j, tc in enumerate(text, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (rc != tc)))
        prev = cur
    return min(prev) / max(len(ref), 1)


def squash(s):
    return re.sub(r"[\s{}\\^_]", "", norm(s))


def latex_core(eq):
    return squash(re.sub(r"\\[A-Za-z]+", "", eq))


FIG = re.compile(r"Fig(?:ure)?\.?\s*\d+\.\d+")
NUM = re.compile(r"\d+\.\d+")

# ---------- run ----------
m = pd.read_csv("data/sample/manifest.csv")
m = m[m["subject"].isin(PCM) & (m["split"] == SPLIT)]
m = m[m["status"] == "active"]

rows, docs = [], {}
for _, r in m.iterrows():
    verify_manifest_row(r)
    gold = json.loads(
        pathlib.Path(f'data/sample/gold/{r["id"]}.json').read_text(encoding="utf-8")
    )
    if not gold["text_excerpt"].strip():
        continue

    cache_file = CACHE / f'{r["id"]}.txt'
    if cache_file.exists():
        raw = cache_file.read_text(encoding="utf-8")
        seconds = float("nan")
    else:
        if r["pdf"] not in docs:
            docs[r["pdf"]] = fitz.open(r["pdf"])
        page = docs[r["pdf"]][int(r["page"]) - 1]
        t0 = time.perf_counter()
        raw = TOOLS[TOOL](page)
        seconds = time.perf_counter() - t0
        cache_file.write_text(raw, encoding="utf-8")

    text = norm(raw)
    ref = norm(gold["text_excerpt"])
    cer = cer_in_text(ref, text)

    found = set(NUM.findall(" ".join(FIG.findall(text))))
    want = set(n for x in gold["figure_labels"] for n in NUM.findall(x))
    label_recall = len(found & want) / len(want) if want else None

    scores = [fuzz.partial_ratio(latex_core(e), squash(text)) / 100
              for e in gold["equations_latex"]]
    eq_score = sum(scores) / len(scores) if scores else None

    rows.append({
        "id": r["id"], "book": f'{r["class"]}-{r["subject"]}-{r["part"]}',
        "subject": r["subject"], "cer": round(cer, 3),
        "label_recall": label_recall,
        "eq_score": None if eq_score is None else round(eq_score, 3),
        "seconds": round(seconds, 3),
    })

df = pd.DataFrame(rows)
if df.empty:
    raise SystemExit("No filled gold files for PCM. Fill some first.")

pathlib.Path("reports").mkdir(exist_ok=True)
df.to_csv(f"reports/bench_{TOOL}_{SPLIT}.csv", index=False)

print(f"\nTOOL={TOOL}  split={SPLIT}  pages scored={len(df)}\n")
print(df.to_string(index=False))
print("\nBy book:")
print(df.groupby("book")[["cer", "eq_score"]].mean().round(3))
print("\nOverall PCM:")
print(df[["cer", "eq_score"]].mean().round(3))
