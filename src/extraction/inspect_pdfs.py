import pymupdf as fitz
import pathlib
from pdf_source_guard import source_record, verify_source_pdf

for pdf in sorted(pathlib.Path("data/raw_pdfs").glob("*.pdf")):
    record = source_record(pdf)
    if record.get("status") != "active":
        print(f"skip: {pdf.name} | status={record.get('status')}")
        continue
    verify_source_pdf(pdf)
    doc = fitz.open(pdf)
    pages = len(doc)
    text_pages = sum(1 for p in doc if len(p.get_text().strip()) > 50)
    images = sum(len(p.get_images()) for p in doc)
    print(f"{pdf.name}: {pages} pages | {text_pages} with text | {images} images")
