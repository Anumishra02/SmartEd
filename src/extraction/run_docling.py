import json
import pathlib
import pandas as pd
import pymupdf as fitz
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractCliOcrOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.types.doc import FormulaItem
from pdf_source_guard import verify_manifest_row

OUT = pathlib.Path("data/sample/tool_out/docling")
FLAT = pathlib.Path("data/sample/flat")
OUT.mkdir(parents=True, exist_ok=True)
FLAT.mkdir(parents=True, exist_ok=True)

BROKEN_BOOKS = {"11-Physics-1"}
TESS = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def make_converter(ocr):
    opts = PdfPipelineOptions()
    opts.do_formula_enrichment = True
    opts.do_table_structure = False
    opts.do_ocr = ocr
    if ocr:
        opts.ocr_options = TesseractCliOcrOptions(
            force_full_page_ocr=True, lang=["eng"], tesseract_cmd=TESS)
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def flatten(src_pdf, page_no, dst):
    """Render the page to a picture and save it as a PDF with no text layer."""
    pix = fitz.open(src_pdf)[page_no - 1].get_pixmap(dpi=200)
    out = fitz.open()
    p = out.new_page(width=pix.width, height=pix.height)
    p.insert_image(p.rect, pixmap=pix)
    out.save(dst)


converters = {}
m = pd.read_csv("data/sample/manifest.csv")
m = m[m["subject"].isin(["Physics", "Chemistry", "Math"]) &
      (m["split"] == "dev") & (m["status"] == "active")]

for _, r in m.iterrows():
    verify_manifest_row(r)
    gold = pathlib.Path(f'data/sample/gold/{r["id"]}.json')
    if not json.loads(gold.read_text(encoding="utf-8"))["text_excerpt"].strip():
        continue
    if (OUT / f'{r["id"]}.md').exists():
        continue
    book = f'{r["class"]}-{r["subject"]}-{r["part"]}'
    broken = book in BROKEN_BOOKS
    if broken:
        src = str(FLAT / f'{r["id"]}.pdf')
        flatten(r["pdf"], int(r["page"]), src)
        rng = (1, 1)
    else:
        src, rng = r["pdf"], (int(r["page"]), int(r["page"]))
    if broken not in converters:
        converters[broken] = make_converter(broken)
    doc = converters[broken].convert(src, page_range=rng).document
    formulas = [it.text for it, _ in doc.iterate_items() if isinstance(it, FormulaItem)]
    (OUT / f'{r["id"]}.md').write_text(doc.export_to_markdown(), encoding="utf-8")
    (OUT / f'{r["id"]}.txt').write_text(doc.export_to_markdown(), encoding="utf-8")
    (OUT / f'{r["id"]}.formulas.json').write_text(
        json.dumps(formulas, ensure_ascii=False, indent=1), encoding="utf-8")
    print(r["id"], "| flattened =", broken, "| formulas found =", len(formulas))
