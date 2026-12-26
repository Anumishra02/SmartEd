"""Preserves PDF originals, native text layout, drawings, and page renders.

This is *not* a full OCR or semantic recognition pipeline. Original books stay local.
"""
import argparse
import hashlib
import json
from pathlib import Path
import fitz
from .schema import DocumentRecord, PageRecord


def ingest_pdf(pdf_path: str | Path, output_directory: str | Path, dpi: int = 200) -> DocumentRecord:
    pdf_path = Path(pdf_path)
    if dpi <= 0:
        raise ValueError("dpi must be positive")
    doc_id = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    root = Path(output_directory) / doc_id
    root.mkdir(parents=True, exist_ok=True)
    pages = []
    with fitz.open(pdf_path) as pdf:
        for index, page in enumerate(pdf):
            page_id = f"{doc_id[:12]}-p{index + 1:04d}"
            image_file = root / f"{page_id}.png"
            text_file = root / f"{page_id}.rawdict.json"
            drawings_file = root / f"{page_id}.drawings.json"
            page.get_pixmap(dpi=dpi, alpha=False).save(str(image_file))
            text_file.write_text(json.dumps(page.get_text("rawdict"), default=str), encoding="utf-8")
            drawings_file.write_text(json.dumps(page.get_drawings(), default=str), encoding="utf-8")
            pages.append(PageRecord(
                id=page_id,
                document_id=doc_id,
                index_zero_based=index,
                width_pt=page.rect.width,
                height_pt=page.rect.height,
                render_dpi=dpi,
                rendered_image=str(image_file),
                native_text=page.get_text("text"),
                vector_paths_path=str(drawings_file),
                raw_text_path=str(text_file),
            ))
    record = DocumentRecord(id=doc_id, source_filename=pdf_path.name, pages=pages)
    (root / "document.json").write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", help="Path to local NCERT PDF")
    parser.add_argument("--out", default="data/processed")
    parser.add_argument("--dpi", type=int, default=200)
    args = parser.parse_args()
    result = ingest_pdf(args.pdf, args.out, args.dpi)
    print(f"Ingested {len(result.pages)} pages; source SHA256: {result.id}")

if __name__ == "__main__":
    main()
