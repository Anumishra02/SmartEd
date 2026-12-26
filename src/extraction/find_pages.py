"""Search a registered, unsampled Physics 11 Part 1 edition for old dev phrases.

This is a content-search aid only. It does not add manifest rows, create page
renders, carry over annotations, or inspect reader predictions.
"""
import argparse
import re
from pathlib import Path

import pymupdf

from pdf_source_guard import verify_source_pdf

ROOT = Path(__file__).resolve().parents[2]
DEV_QUERIES = {
    "11_Physics_1_p42": "total solar eclipse the disk of the moon almost completely covers the disk of the Sun",
    "11_Physics_1_p54": "historical scientific figure mentioned on the page",
    "11_Physics_1_p62": "Three different equal intervals of time are shown",
    "11_Physics_1_p170": "Find similarly the moment of inertia of a ring about any of its diameter. Will the theorem be applicable to a solid cylinder",
}


def normalize(text):
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", help="registered development source PDF")
    args = parser.parse_args()
    pdf = Path(args.pdf)
    if not pdf.is_absolute():
        pdf = ROOT / pdf
    verify_source_pdf(pdf, allowed_statuses=("registered_not_sampled",))
    queries = {k: normalize(v) for k, v in DEV_QUERIES.items()}
    hits = {k: [] for k in queries}
    with pymupdf.open(pdf) as doc:
        for page_no, page in enumerate(doc, start=1):
            text = normalize(page.get_text())
            for page_id, phrase in queries.items():
                if phrase in text:
                    hits[page_id].append(page_no)
    for page_id, pages in hits.items():
        print(f"{page_id}: " + ("PDF pages " + ", ".join(map(str, pages)) if pages else "no hit"))


if __name__ == "__main__":
    main()
