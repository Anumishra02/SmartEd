"""Fail-closed, local-only extraction for the frozen 15-page final test set.

Run from the repository with ``venv\\Scripts\\python.exe
src\\extraction\\run_final_test_extraction_v2.py``. All source and freeze
guards complete before any source PDF is opened. Outputs are exclusive.
"""
from __future__ import annotations

import csv
import argparse
import hashlib
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import final_formula_evaluation_v2 as evaluation  # noqa: E402
from pdf_source_guard import verify_source_pdf  # noqa: E402

MANIFEST = ROOT / "data/sample/manifest.csv"
BOOKS = ROOT / "data/manifest_books.csv"
FREEZE = ROOT / "reports/gold_final_freeze_2026-11-20.json"
DRAW = ROOT / "reports/final_protocol_v2.0_test_draw.json"
GOLD = ROOT / "data/sample/gold_final"
IMAGE_DIR = ROOT / "data/sample/images"
PREDICTIONS = ROOT / "data/final_test_predictions_v2"
RUN_RECORD = PREDICTIONS / "extraction_run.json"
FAILURES = PREDICTIONS / "failures.json"
DOC_VERSION = "final-test-extraction-v2.0.0"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_write_json(path: Path, value: Any, *, refuse_existing: bool = False) -> None:
    """Write a complete JSON file atomically, optionally preserving old output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if refuse_existing and path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {path}")
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as stream:
            temp_path = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
        if refuse_existing and path.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {path}")
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def existing_prediction_state(
    reader: str, page_ids: list[str], prediction_root: Path,
) -> tuple[list[str], dict[str, str], list[str]]:
    """Validate and inventory on-disk predictions; never rewrites an existing file."""
    folder = prediction_root / reader
    present: list[str] = []
    hashes: dict[str, str] = {}
    missing: list[str] = []
    for page_id in page_ids:
        path = folder / f"{page_id}.formulas.json"
        if not path.exists():
            missing.append(page_id)
            continue
        value = read_json(path)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"Existing prediction has invalid list-of-strings format: {path}")
        present.append(page_id)
        hashes[page_id] = sha256(path)
    return present, hashes, missing


def pending_prediction_ids(page_ids: list[str], existing: list[str]) -> list[str]:
    existing_ids = set(existing)
    return [page_id for page_id in page_ids if page_id not in existing_ids]


def checkpoint_run_status(records: dict[str, Any], prediction_root: Path) -> None:
    """Refresh the partial status from validated files, then replace it atomically."""
    missing_total = 0
    for reader, metadata in records["readers"].items():
        present, hashes, missing = existing_prediction_state(
            reader, records["page_ids"], prediction_root
        )
        metadata["processed"] = present
        metadata["prediction_sha256"] = hashes
        metadata["missing"] = missing
        missing_total += len(missing)
    records["status"] = "complete" if missing_total == 0 and records.get("failure_count", 0) == 0 else "in_progress"
    atomic_write_json(prediction_root / "partial_run_status.json", records)


def norm_path(value: str) -> str:
    return value.replace("\\", "/").casefold().removeprefix("./")


def validate_before_content() -> tuple[list[str], dict[str, dict[str, str]], dict[str, str]]:
    protocol_sha = sha256(evaluation.PROTOCOL)
    recorded = evaluation.PROTOCOL_HASH_RECORD.read_text(encoding="ascii").split()[0]
    if protocol_sha != recorded:
        raise ValueError("Frozen protocol hash record mismatch; refusing extraction")
    scorer_sha = sha256(Path(evaluation.formula_scoring_v2.__file__).resolve())
    if scorer_sha != evaluation.FROZEN_SCORER_SHA256:
        raise ValueError("Frozen scorer hash mismatch; refusing extraction")
    frozen = read_json(FREEZE)
    if frozen.get("protocol_sha256") != protocol_sha:
        raise ValueError("Gold freeze protocol hash mismatch; refusing extraction")
    draw = read_json(DRAW)
    groups = draw.get("selected_page_ids_by_stratum")
    if not isinstance(groups, dict):
        raise ValueError("Frozen test draw has invalid selected_page_ids_by_stratum")
    ids = sorted({pid for group in groups.values() for pid in group})
    if len(ids) != 15 or ids != frozen.get("page_ids"):
        raise ValueError("Frozen draw IDs do not exactly match the 15 gold freeze IDs")
    frozen_gold = frozen.get("gold_sha256", {})
    if set(frozen_gold) != set(ids):
        raise ValueError("Gold freeze hashes do not exactly cover the frozen page IDs")
    for pid in ids:
        path = GOLD / f"{pid}.json"
        if not path.is_file() or sha256(path) != frozen_gold[pid]:
            raise ValueError(f"Gold freeze hash mismatch or missing gold file: {pid}")
    gold_files = {p.stem for p in GOLD.glob("*.json")}
    if gold_files != set(ids):
        raise ValueError("gold_final contains IDs outside the frozen test draw")

    with MANIFEST.open(encoding="utf-8-sig", newline="") as stream:
        sample_rows = list(csv.DictReader(stream))
    with BOOKS.open(encoding="utf-8-sig", newline="") as stream:
        book_rows = list(csv.DictReader(stream))
    sample_by_id = {row["id"]: row for row in sample_rows}
    active = {norm_path(row["pdf"]): row for row in book_rows if row.get("status") == "active"}
    sources: dict[str, dict[str, str]] = {}
    for pid in ids:
        row = sample_by_id.get(pid)
        if not row or row.get("split") != "test" or row.get("status") != "not_inspected_test":
            raise ValueError(f"{pid}: requires split=test and status=not_inspected_test")
        path_key = norm_path(row.get("pdf", ""))
        book = active.get(path_key)
        if not book:
            raise ValueError(f"{pid}: sample source is not active in source registry")
        expected = frozen.get("source_hashes", {}).get(pid, "").casefold()
        if not expected or row.get("source_sha256", "").casefold() != expected or book.get("source_sha256", "").casefold() != expected:
            raise ValueError(f"{pid}: freeze, sample manifest, and active registry hashes differ")
        sources[pid] = {"source_pdf": row["pdf"], "source_sha256": expected, "page": row["page"]}

    # Verify every selected source hash before opening even one PDF.
    verified_paths: dict[str, str] = {}
    for pid in ids:
        source = sources[pid]
        record = verify_source_pdf(ROOT / source["source_pdf"], source["source_sha256"], ("active",))
        if record.get("status") != "active":
            raise ValueError(f"{pid}: source registry status is no longer active")
        verified_paths[pid] = str((ROOT / source["source_pdf"]).resolve())
    return ids, sources, {"protocol": protocol_sha, "scorer": scorer_sha, **{f"source:{k}": v for k, v in ((pid, sources[pid]["source_sha256"]) for pid in ids)}}


def render_missing_images(ids: list[str], sources: dict[str, dict[str, str]], verified_hashes: dict[str, str]) -> list[str]:
    import pymupdf

    missing = [pid for pid in ids if not (IMAGE_DIR / f"{pid}.png").exists()]
    for pid in missing:
        source = ROOT / sources[pid]["source_pdf"]
        if sha256(source) != verified_hashes[f"source:{pid}"]:
            raise ValueError(f"{pid}: source hash changed before image rendering")
        target = IMAGE_DIR / f"{pid}.png"
        IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        with pymupdf.open(source) as pdf:
            page_no = int(sources[pid]["page"])
            if page_no < 1 or page_no > len(pdf):
                raise ValueError(f"{pid}: manifest page is outside source PDF")
            pix = pdf[page_no - 1].get_pixmap(dpi=150, alpha=False)
            pix.save(target)
    return missing


def make_page_pdf(source: Path, page_no: int, target: Path) -> None:
    import pymupdf

    with pymupdf.open(source) as document:
        if not 1 <= page_no <= len(document):
            raise ValueError(f"page {page_no} outside {source.name}")
        single = pymupdf.open()
        single.insert_pdf(document, from_page=page_no - 1, to_page=page_no - 1)
        single.save(target)
        single.close()


def package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def make_docling_converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling_core.types.doc import FormulaItem

    options = PdfPipelineOptions()
    options.do_formula_enrichment = True
    options.do_table_structure = False
    options.do_ocr = False
    converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
    return converter


def docling_formulas(single_pdf: Path, converter: Any) -> tuple[list[str], str]:
    from docling_core.types.doc import FormulaItem

    document = converter.convert(str(single_pdf), page_range=(1, 1)).document
    formulas = [item.text.strip() for item, _ in document.iterate_items() if isinstance(item, FormulaItem) and item.text.strip()]
    return formulas, "Docling PdfPipelineOptions(do_formula_enrichment=True, do_table_structure=False, do_ocr=False)"


def mineru_formulas(single_pdf: Path, temp_root: Path) -> tuple[list[str], str]:
    out = temp_root / "mineru"
    out.mkdir()
    exe = ROOT / "venv/Scripts/mineru-kit.exe"
    command = [str(exe), "parse", str(single_pdf), "--output", str(out), "--format", "middle_json", "--tier", "basic", "--ocr-mode", "auto"]
    proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    if proc.returncode:
        raise RuntimeError(f"mineru-kit exit={proc.returncode}: {proc.stderr[-3000:]}")
    files = list(out.rglob("*.json"))
    if len(files) != 1:
        raise RuntimeError(f"mineru-kit produced {len(files)} middle JSON files; expected exactly one")
    parsed = read_json(files[0])
    formulas = [str(block.get("content", "")).strip() for page in parsed.get("pages", []) for block in page.get("blocks", []) if block.get("type") == "equation" and str(block.get("content", "")).strip()]
    return formulas, "mineru-kit parse --format middle_json --tier basic --ocr-mode auto (local; no remote flags)"


def mineru_batch_formulas(page_pdfs: dict[str, Path], temp_root: Path) -> dict[str, list[str]]:
    out = temp_root / "mineru"
    out.mkdir()
    exe = ROOT / "venv/Scripts/mineru-kit.exe"
    command = [str(exe), "parse", *(str(page_pdfs[pid]) for pid in page_pdfs), "--output", str(out), "--format", "middle_json", "--tier", "basic", "--ocr-mode", "auto"]
    proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=7200)
    if proc.returncode:
        raise RuntimeError(f"mineru-kit batch exit={proc.returncode}: {proc.stderr[-4000:]}")
    files = list(out.rglob("*.json"))
    by_stem = {path.stem: path for path in files}
    if len(files) != len(page_pdfs) or set(by_stem) != set(page_pdfs):
        raise RuntimeError(f"mineru-kit produced JSON stems {sorted(by_stem)}; expected {sorted(page_pdfs)}")
    results: dict[str, list[str]] = {}
    for pid, path in by_stem.items():
        parsed = read_json(path)
        results[pid] = [
            str(block.get("content", "")).strip()
            for page in parsed.get("pages", []) for block in page.get("blocks", [])
            if block.get("type") == "equation" and str(block.get("content", "")).strip()
        ]
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader", choices=evaluation.READERS, help="run only this reader; omit to run both")
    parser.add_argument("--run-id", help="optional safe suffix for exclusive run and failure records")
    args = parser.parse_args()
    readers = [args.reader] if args.reader else list(evaluation.READERS)
    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise ValueError("--run-id may contain only letters, digits, underscores, and hyphens")
    ids, sources, verified = validate_before_content()
    if PREDICTIONS.exists():
        allowed = {
            (PREDICTIONS / reader / f"{pid}.formulas.json").resolve()
            for reader in evaluation.READERS for pid in ids
        }
        allowed.add((PREDICTIONS / "partial_run_status.json").resolve())
        allowed.update({RUN_RECORD.resolve(), FAILURES.resolve()})
        for path in PREDICTIONS.rglob("*"):
            if path.is_file() and path.resolve() not in allowed:
                if path.parent.resolve() == PREDICTIONS.resolve() and path.suffix == ".json" and path.name.startswith(("extraction_run_", "failures_")):
                    continue
                raise FileExistsError(f"Unexpected existing file in prediction root: {path}")

    # Gold JSON is read only after all freeze, ID, split, registry, and source hashes pass.
    for pid in ids:
        gold = read_json(GOLD / f"{pid}.json")
        if gold.get("page_id") != pid or gold.get("split") != "test" or gold.get("annotation_status") != "complete":
            raise ValueError(f"{pid}: final gold metadata mismatch")
        if norm_path(gold.get("source_pdf", "")) != norm_path(sources[pid]["source_pdf"]):
            raise ValueError(f"{pid}: final gold source mapping differs from active manifest")
        if gold.get("source_sha256", "").casefold() != sources[pid]["source_sha256"]:
            raise ValueError(f"{pid}: final gold source hash differs from active manifest")

    created_images = render_missing_images(ids, sources, verified)
    PREDICTIONS.mkdir(parents=True, exist_ok=True)
    reader_tag = args.reader or "both"
    run_record = PREDICTIONS / f"extraction_run_{reader_tag}_{run_id}.json"
    failures_file = PREDICTIONS / f"failures_{reader_tag}_{run_id}.json"
    for record_path in (run_record, failures_file):
        if record_path.exists():
            raise FileExistsError(f"Refusing to overwrite existing run record: {record_path}")
    failures: list[dict[str, str]] = []
    records: dict[str, Any] = {
        "run_version": DOC_VERSION,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "page_ids": ids,
        "readers": {},
        "source_hashes": {pid: sources[pid]["source_sha256"] for pid in ids},
        "protocol_sha256": verified["protocol"],
        "scorer_sha256": verified["scorer"],
        "created_missing_images": created_images,
        "failures_file": str(failures_file.relative_to(ROOT)),
        "reader_selection": readers,
        "status": "in_progress",
    }
    for reader in readers:
        folder = PREDICTIONS / reader
        folder.mkdir(exist_ok=True)
        config = "Docling PdfPipelineOptions(do_formula_enrichment=True, do_table_structure=False, do_ocr=False)" if reader == "docling" else "mineru-kit parse --format middle_json --tier basic --ocr-mode auto (local; no remote flags)"
        metadata: dict[str, Any] = {"version": package_version("docling" if reader == "docling" else "mineru"), "configuration": config, "prediction_sha256": {}, "processed": [], "resumed_existing": [], "failures": []}
        existing, existing_hashes, missing = existing_prediction_state(reader, ids, PREDICTIONS)
        metadata["processed"] = list(existing)
        metadata["resumed_existing"] = list(existing)
        metadata["prediction_sha256"] = existing_hashes
        metadata["missing"] = missing
        records["readers"][reader] = metadata
        checkpoint_run_status(records, PREDICTIONS)
        if reader == "mineru_kit_local_vlm":
            version_proc = subprocess.run([str(ROOT / "venv/Scripts/mineru-kit.exe"), "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
            metadata["version"] = version_proc.stdout.strip()
        pending = pending_prediction_ids(ids, existing)
        docling_converter = make_docling_converter() if reader == "docling" and pending else None
        if reader == "mineru_kit_local_vlm":
            try:
                with tempfile.TemporaryDirectory(prefix="final-test-mineru-batch-") as td:
                    temp = Path(td)
                    page_pdfs: dict[str, Path] = {}
                    for pid in pending:
                        source = ROOT / sources[pid]["source_pdf"]
                        if sha256(source) != sources[pid]["source_sha256"]:
                            raise ValueError(f"{pid}: source hash changed after preflight")
                        one_page = temp / f"{pid}.pdf"
                        make_page_pdf(source, int(sources[pid]["page"]), one_page)
                        page_pdfs[pid] = one_page
                    extracted = mineru_batch_formulas(page_pdfs, temp) if page_pdfs else {}
                for pid in pending:
                    target = folder / f"{pid}.formulas.json"
                    atomic_write_json(target, extracted[pid], refuse_existing=True)
                    records["readers"][reader] = metadata
                    checkpoint_run_status(records, PREDICTIONS)
            except Exception as exc:
                for pid in pending:
                    entry = {"reader": reader, "page_id": pid, "error": f"{type(exc).__name__}: {exc}"}
                    failures.append(entry)
                    metadata["failures"].append(entry)
            records["readers"][reader] = metadata
            checkpoint_run_status(records, PREDICTIONS)
            continue
        for pid in pending:
            target = folder / f"{pid}.formulas.json"
            try:
                # Recheck immediately before source PDF parsing.
                source = ROOT / sources[pid]["source_pdf"]
                if sha256(source) != sources[pid]["source_sha256"]:
                    raise ValueError(f"{pid}: source hash changed after preflight")
                with tempfile.TemporaryDirectory(prefix="final-test-page-") as td:
                    temp = Path(td)
                    single = temp / f"{pid}.pdf"
                    make_page_pdf(source, int(sources[pid]["page"]), single)
                    if reader == "docling":
                        formulas, config = docling_formulas(single, docling_converter)
                    else:
                        formulas, config = mineru_formulas(single, temp)
                atomic_write_json(target, formulas, refuse_existing=True)
            except Exception as exc:  # record page failure; do not fabricate an empty result
                entry = {"reader": reader, "page_id": pid, "error": f"{type(exc).__name__}: {exc}"}
                failures.append(entry)
                metadata["failures"].append(entry)
            records["readers"][reader] = metadata
            checkpoint_run_status(records, PREDICTIONS)
        records["readers"][reader] = metadata
    records["failure_count"] = len(failures)
    checkpoint_run_status(records, PREDICTIONS)
    atomic_write_json(failures_file, failures, refuse_existing=True)
    atomic_write_json(run_record, records, refuse_existing=True)
    print(f"extraction pages={len(ids)} readers={len(readers)} failures={len(failures)}")
    print(f"predictions={PREDICTIONS}")
    print(f"record={run_record}")
    return 0 if not failures else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, FileExistsError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
