"""Render dev gold_v3 boxes over guarded source-PDF pages for visual review."""
import json
from pathlib import Path

import pymupdf as fitz
from PIL import Image, ImageDraw

from pdf_source_guard import verify_source_pdf

ROOT = Path(__file__).resolve().parents[2]
PDF_REL = "data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf"
PDF_HASH = "224e6b4e21c5701c84fdccab885b0e15d212509b73e3720c7fd64d6716928be8"
GOLD = ROOT / "data/sample/gold_v3_new_physics"
OUT = ROOT / "data/sample/evidence/box_checks"


def main():
    verify_source_pdf(PDF_REL, PDF_HASH, ("active",))
    OUT.mkdir(parents=True, exist_ok=True)
    with fitz.open(ROOT / PDF_REL) as doc:
        for path in sorted(GOLD.glob("11_Physics_1n_*.json")):
            gold = json.loads(path.read_text(encoding="utf-8"))
            equations = [e for e in gold.get("equations", []) if e.get("bbox_norm_topleft")]
            if not equations:
                continue
            page_id = gold["page_id"]
            page_no = int(gold["box_source_page"]["pdf_page_number_1based"])
            pix = doc[page_no - 1].get_pixmap(dpi=110, alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            draw = ImageDraw.Draw(image)
            for index, equation in enumerate(equations, 1):
                x0, y0, x1, y1 = equation["bbox_norm_topleft"]
                draw.rectangle([x0 * image.width, y0 * image.height,
                                x1 * image.width, y1 * image.height],
                               outline=(255, 0, 0), width=2)
                draw.text((x0 * image.width, max(0, y0 * image.height - 12)),
                          str(index), fill=(255, 0, 0))
            output = OUT / f"{page_id}.png"
            image.save(output)
            print(output.relative_to(ROOT), len(equations), "boxes")


if __name__ == "__main__":
    main()
