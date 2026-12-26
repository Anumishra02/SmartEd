"""Interactive one-page-at-a-time manual annotator for the final test gold.

This helper reads only gold_final template metadata and the source PDFs referenced
by those templates. It deliberately has no reader-output paths or imports.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

import pymupdf

from pdf_source_guard import ROOT, SourcePDFError, verify_source_pdf

TEMPLATES = ROOT / "data/sample/gold_final"
DPI = 150


def atomic_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    fd, temporary = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def templates() -> list[Path]:
    paths = sorted(TEMPLATES.glob("*.json"))
    if len(paths) != 15:
        raise RuntimeError(f"Expected 15 frozen test templates, found {len(paths)}")
    return paths


def choose(path_by_id: dict[str, Path], page_id: str | None) -> tuple[Path, dict]:
    if page_id:
        if page_id not in path_by_id:
            raise ValueError(f"Unknown final test page ID: {page_id}")
        path = path_by_id[page_id]
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("annotation_status") == "complete":
            raise ValueError(f"Gold already marked complete: {page_id}")
        return path, data
    for path in path_by_id.values():
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("annotation_status") != "complete":
            return path, data
    raise RuntimeError("All 15 gold templates are complete")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page-id", help="Resume a specific template; default is first incomplete page")
    parser.add_argument("--list", action="store_true", help="List IDs and annotation state only; render nothing")
    args = parser.parse_args()

    path_by_id = {p.stem: p for p in templates()}
    if args.list:
        for pid, path in path_by_id.items():
            row = json.loads(path.read_text(encoding="utf-8"))
            print(pid, row.get("annotation_status", "not_started"), len(row.get("equations", [])))
        return

    path, row = choose(path_by_id, args.page_id)
    if row.get("split") != "test" or row.get("page_id") != path.stem:
        raise RuntimeError(f"Refusing non-final or mismatched template: {path}")
    source = row["source_pdf"]
    verified = verify_source_pdf(source, row.get("source_sha256"), ("active",))
    pdf_path = Path(source)
    if not pdf_path.is_absolute():
        pdf_path = ROOT / pdf_path
    page_number = int(row["pdf_page_number_1based"])
    print(f"Source hash verified: {verified['source_sha256']}")

    # Only one source page is rendered per invocation. It is never opened here as
    # an image; Windows opens the PNG in the user's default image viewer.
    with pymupdf.open(pdf_path) as document:
        if page_number < 1 or page_number > document.page_count:
            raise RuntimeError(f"Page {page_number} outside source PDF bounds")
        pixmap = document[page_number - 1].get_pixmap(dpi=DPI, alpha=False)
        with tempfile.TemporaryDirectory(prefix="gold_final_page_") as tempdir:
            image_path = Path(tempdir) / f"{path.stem}_{DPI}dpi.png"
            pixmap.save(image_path)
            os.startfile(str(image_path))
            print(f"Opened {path.stem} at {DPI} dpi: {image_path}")
            print("Type LaTeX for an equation. Submit an empty line when this page has no more equations.")
            row.setdefault("equations", [])
            row["annotation_status"] = "in_progress"
            atomic_json(path, row)
            while True:
                try:
                    latex = input(f"Equation {len(row['equations']) + 1} LaTeX (blank = finish page): ")
                except (EOFError, KeyboardInterrupt):
                    print("\nSaved progress. Re-run this helper to resume the page.")
                    return
                if not latex.strip():
                    break
                while True:
                    equation_type = input("Type d (display) or i (inline): ").strip().casefold()
                    if equation_type in {"d", "i"}:
                        break
                    print("Enter d or i.")
                while True:
                    readable = input("Is this transcription readable? y/n: ").strip().casefold()
                    if readable in {"y", "n"}:
                        break
                    print("Enter y or n.")
                row["equations"].append({
                    "latex": latex,
                    "type": "display" if equation_type == "d" else "inline",
                    "readable": readable == "y",
                })
                row["annotation_status"] = "in_progress"
                atomic_json(path, row)
            row["annotation_status"] = "complete"
            row["annotation_completed_dpi"] = DPI
            atomic_json(path, row)
            print(f"Saved {len(row['equations'])} equations; annotation complete for {path.stem}.")
            input("Close the page image, then press Enter to finish this page: ")


if __name__ == "__main__":
    main()
