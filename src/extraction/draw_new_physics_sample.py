"""One-time, versioned sample draw for the isolated 143-page Physics 11 edition.

The pre-split pass computes only in-memory sampling features. After assignment,
test page objects are not accessed again. Only dev pages are rendered and given
gold templates. No page text, feature values, formula labels, or predictions
are written to the manifest.
"""
import csv
import hashlib
import json
import math
import random
import re
from pathlib import Path

import pandas as pd
import pymupdf

from pdf_source_guard import verify_source_pdf

ROOT = Path(__file__).resolve().parents[2]
PDF_REL = "data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf"
PDF = ROOT / PDF_REL
BOOKS = ROOT / "data/manifest_books.csv"
MANIFEST = ROOT / "data/sample/manifest.csv"
PROTOCOL = ROOT / "docs/formula_evaluation_protocol_v1.5.md"
IMAGE_DIR = ROOT / "data/sample/images"
GOLD_DIR = ROOT / "data/sample/gold_v3_new_physics"
EXPECTED_PDF_HASH = "224e6b4e21c5701c84fdccab885b0e15d212509b73e3720c7fd64d6716928be8"


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_frozen_inputs():
    actual_script = sha256(Path(__file__))
    protocol = PROTOCOL.read_text(encoding="utf-8")
    match = re.search(r"^- Draw script SHA-256: `([0-9a-f]{64})`$", protocol, re.M)
    if not match or actual_script != match.group(1):
        raise RuntimeError("draw script hash differs from the value frozen in protocol v1.5")
    record = verify_source_pdf(PDF, allowed_statuses=("registered_not_sampled",))
    if record["source_sha256"].lower() != EXPECTED_PDF_HASH:
        raise RuntimeError("registered 143-page PDF hash differs from the approved draw source")


def ceil_twenty_percent(n):
    return math.ceil(0.20 * n)


def main():
    check_frozen_inputs()
    existing = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig", newline="")))
    if any(r["id"].startswith("11_Physics_1n_") for r in existing):
        raise RuntimeError("new-edition page IDs already exist; refusing to draw a second time")

    features = []
    with pymupdf.open(PDF) as doc:
        if len(doc) != 143:
            raise RuntimeError(f"approved source must have 143 pages, found {len(doc)}")
        # Sampling features are computed before assigning splits. Text is held
        # only in this loop and is never saved or printed.
        for page_no in range(13, 144):
            page = doc[page_no - 1]
            text = page.get_text()
            text_chars = len(text.strip())
            if text_chars < 50:
                continue
            nonspace = [ch for ch in text if not ch.isspace()]
            symbol_ratio = sum(not ch.isalnum() for ch in nonspace) / len(nonspace) if nonspace else 0.0
            drawing_count = len(page.get_drawings())
            features.append({"page": page_no, "text_chars": text_chars,
                             "symbol_ratio": symbol_ratio, "drawing_count": drawing_count})

        pool = pd.DataFrame(features).sort_values("page").reset_index(drop=True)
        if len(pool) < 15:
            raise RuntimeError(f"eligible page pool too small for draw: {len(pool)}")

        formula_n = ceil_twenty_percent(len(pool))
        formula = (pool.sort_values(["symbol_ratio", "page"], ascending=[False, True])
                   .head(formula_n))
        remaining = pool[~pool["page"].isin(formula["page"])].copy()
        diagram_n = ceil_twenty_percent(len(remaining))
        diagram = (remaining.sort_values(["drawing_count", "page"], ascending=[False, True])
                   .head(diagram_n))
        random_pool = remaining[~remaining["page"].isin(diagram["page"])].copy()

        def sample_five(group):
            if len(group) < 5:
                raise RuntimeError(f"stratum has fewer than five candidates: {len(group)}")
            return group.sample(n=5, random_state=42)["page"].astype(int).tolist()

        selected = [(p, "dev") for p in sample_five(formula)]
        selected.extend((p, "dev") for p in sample_five(diagram))
        selected.extend((p, "dev") for p in sample_five(random_pool))
        random.Random(42).shuffle(selected)
        selected = [(p, "dev" if i < 10 else "test") for i, (p, _) in enumerate(selected)]

        manifest_rows = []
        pdf_hash = sha256(PDF)
        for page_no, split in selected:
            page_id = f"11_Physics_1n_p{page_no}"
            manifest_rows.append({
                "id": page_id, "class": "11", "subject": "Physics", "part": "1n",
                "page": str(page_no), "pick_reason": "", "split": split,
                "pdf": PDF_REL, "edition": "new_143p", "source_sha256": pdf_hash,
                "status": "active" if split == "dev" else "not_inspected_test",
            })

        IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        GOLD_DIR.mkdir(parents=True, exist_ok=True)
        dev_pages = [page_no for page_no, split in selected if split == "dev"]
        for page_no in dev_pages:
            page_id = f"11_Physics_1n_p{page_no}"
            page = doc[page_no - 1]
            pix = page.get_pixmap(dpi=150, alpha=False)
            image_path = IMAGE_DIR / f"{page_id}.png"
            pix.save(image_path)
            gold = {
                "id": page_id,
                "text_excerpt": "",
                "equations_latex": [],
                "equation_types": [],
                "equation_boxes": [],
                "box_coordinate_system": "normalized_top_left_xyxy",
                "box_image_size": [pix.width, pix.height],
                "box_image_source": "new_143p_source_pdf_render",
                "box_source_page": {
                    "source_pdf": PDF_REL,
                    "source_sha256": pdf_hash,
                    "pdf_page_number_1based": page_no,
                    "render_dpi": 150,
                    "image_path": f"data/sample/images/{page_id}.png",
                },
                "box_status": "pending_human_review",
                "n_figures": 0,
                "figure_labels": [],
                "notes": "New Physics Part 1 edition; human gold entry pending.",
            }
            (GOLD_DIR / f"{page_id}.json").write_text(
                json.dumps(gold, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Append identifiers/provenance only. No page features or text are saved.
    fields = list(existing[0])
    with MANIFEST.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writerows(manifest_rows)

    # Mark the now-sampled edition active for future dev-row source checks.
    book_rows = list(csv.DictReader(BOOKS.open(encoding="utf-8-sig", newline="")))
    for book in book_rows:
        if book["pdf"] == PDF_REL:
            book["status"] = "active"
    with BOOKS.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(book_rows[0]))
        writer.writeheader()
        writer.writerows(book_rows)

    print("draw complete: 15 IDs; dev=10; test=5")
    print("dev IDs only:")
    for row in manifest_rows:
        if row["split"] == "dev":
            print(row["id"])


if __name__ == "__main__":
    main()
