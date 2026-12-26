"""Run Docling on dev sample pages and preserve formula provenance boxes.

Outputs are intentionally separate from the original Docling run:
data/sample/tool_out/docling_v2/<page-id>.*
Only the development portion of manifest.csv is read.
"""
import json
import pathlib
import argparse
import importlib.metadata
import sys

import fitz
import pandas as pd
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractCliOcrOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.types.doc import FormulaItem
from pdf_source_guard import verify_manifest_row

ROOT = pathlib.Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data/sample"
OUT = SAMPLE / "tool_out/docling_v2"
FLAT = SAMPLE / "flat/docling_v2"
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


def make_one_page_pdf(src_pdf, page_no, dst, rasterize):
    with fitz.open(src_pdf) as src:
        out = fitz.open()
        if rasterize:
            pix = src[page_no - 1].get_pixmap(dpi=200)
            page = out.new_page(width=pix.width, height=pix.height)
            page.insert_image(page.rect, pixmap=pix)
        else:
            out.insert_pdf(src, from_page=page_no - 1, to_page=page_no - 1)
        out.save(dst)
        out.close()


def formula_record(item, doc, source_page_no):
    record = {"latex": item.text, "source_page_no": int(source_page_no),
              "page_no": None, "docling_page_no": None, "page_size": None,
              "raw_bbox": None, "raw_coord_origin": None,
              "bbox_norm_topleft": None}
    if not item.prov:
        return record
    pv = item.prov[0]
    page = doc.pages.get(pv.page_no)
    if page is None:
        return record
    width, height = page.size.width, page.size.height
    box = pv.bbox.to_top_left_origin(height)
    record.update(
        page_no=int(source_page_no),
        docling_page_no=int(pv.page_no),
        page_size=[width, height],
        raw_bbox=[box.l, box.t, box.r, box.b],
        raw_coord_origin="TOPLEFT",
        bbox_norm_topleft=[box.l / width, box.t / height,
                           box.r / width, box.b / height],
    )
    return record


def log_stage(page_id, stage, detail=""):
    print(f"[{page_id}] stage={stage}" + (f" | {detail}" if detail else ""),
          flush=True)


def environment_record():
    versions = {"python": sys.version.split()[0]}
    for package in ("docling", "docling-core", "pymupdf", "pandas", "torch"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return versions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", nargs="*", help="optional dev page IDs to run; omit for all dev pages")
    args = parser.parse_args()
    manifest = pd.read_csv(SAMPLE / "manifest.csv")
    manifest = manifest[(manifest["split"] == "dev") &
                        manifest["subject"].isin(["Physics", "Chemistry", "Math"]) &
                        (manifest["status"] == "active")]
    if args.ids:
        manifest = manifest[manifest["id"].isin(args.ids)]
    converters = {}
    for _, row in manifest.iterrows():
        verify_manifest_row(row)
        page_id = row["id"]
        log_stage(page_id, "selected", f"source_page={row['page']} split=dev")
        gold_path = SAMPLE / "gold_v2" / f"{page_id}.json"
        if gold_path.exists():
            gold = json.loads(gold_path.read_text(encoding="utf-8"))
            if not gold.get("text_excerpt", "").strip():
                continue
        book = f"{row['class']}-{row['subject']}-{row['part']}"
        is_flat = book in BROKEN_BOOKS
        source = FLAT / f"{page_id}.pdf"
        log_stage(page_id, "prepare_one_page_pdf", f"rasterize={is_flat}")
        make_one_page_pdf(ROOT / row["pdf"], int(row["page"]), source, is_flat)
        page_range = (1, 1)
        if is_flat not in converters:
            log_stage(page_id, "initialize_converter", f"ocr={is_flat}")
            converters[is_flat] = make_converter(is_flat)
        log_stage(page_id, "convert_start", str(source))
        doc = converters[is_flat].convert(str(source), page_range=page_range).document
        log_stage(page_id, "convert_complete", f"pages={len(doc.pages)}")
        records = [formula_record(item, doc, row["page"])
                   for item, _ in doc.iterate_items() if isinstance(item, FormulaItem)]
        output = OUT / f"{page_id}.formulas_bbox.json"
        output.write_text(
            json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (OUT / f"{page_id}.md").write_text(doc.export_to_markdown(), encoding="utf-8")
        with_boxes = sum(r["bbox_norm_topleft"] is not None for r in records)
        log_stage(page_id, "outputs_saved",
                  f"formulas={len(records)} with_provenance={with_boxes} json={output}")
        env_path = OUT / f"{page_id}.environment.json"
        env_path.write_text(json.dumps(environment_record(), indent=2) + "\n",
                            encoding="utf-8")
        log_stage(page_id, "environment_saved", str(env_path))


if __name__ == "__main__":
    main()
