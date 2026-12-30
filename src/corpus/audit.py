"""Audit the PCM corpus and stage folio-verified Class 12 Chemistry mappings."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
from types import SimpleNamespace

from evaluation.contracts import sha256_file
from extraction.pdf_source_guard import verify_source_pdf

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
BASE_MAP = ROOT / "reports/pcm_chapter_page_map_v2.json"
CORPUS = DATA / "processed/pcm_pages_v1.jsonl"
EXTRACTION = DATA / "extracted/pages_manifest_v1.jsonl"
BM25 = DATA / "processed/retrieval_chunks_v1/chunks_400.jsonl"
DENSE = DATA / "processed/retrieval_chunks_dense_v1/chunks_200.jsonl"
INDEX = DATA / "processed/dense_index_v1"
SAMPLE = DATA / "sample/manifest.csv"
BOOKS = DATA / "manifest_books.csv"
RESEARCH_DIR = DATA / "corpus-intelligence"
TEXT_FIELD = re.compile(rb',\s*"text"\s*:')
PARTS = {"Part I": "1", "Part II": "2"}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_staged_map(path: Path):
    if not path.resolve().is_relative_to(RESEARCH_DIR.resolve()):
        raise ValueError("Use a staged map under data/corpus-intelligence/")
    info = read_json(path)
    if (info.get("schema_version") != "staged-1" or info.get("corpus_sha256") != sha256_file(CORPUS)
            or info.get("base_map_sha256") != sha256_file(BASE_MAP)
            or info.get("protected_manifest_sha256") != sha256_file(SAMPLE)):
        raise ValueError("Staged map provenance differs from the corpus, approved map or protected inventory")
    restricted = protected_pages()
    if any((chapter["source_sha256"], page["physical_pdf_page"]) in restricted
           for chapter in info["chapters"] for page in chapter["mapped_physical_pages"]):
        raise ValueError("Staged map contains a protected source page")
    return info


def review_catalog(path: Path):
    """Build the PCM-Bench validation catalog without loading page bodies."""
    restricted = protected_pages()
    canonical = {physical_key(row): row for row, _ in metadata(CORPUS)}
    chapters, pages = {}, {}
    for chapter in read_json(path)["chapters"]:
        grade, subject = chapter["class"], chapter["subject"]
        key = f"{grade}-{subject.lower()}-{chapter['chapter_number']}"
        chapters[key] = {"id": key, "grade": grade, "subject": subject}
        for page in chapter["mapped_physical_pages"]:
            physical = chapter["source_sha256"], page["physical_pdf_page"]
            if physical in restricted:
                continue
            row = canonical.get(physical)
            page_id = page["page_id"]
            if (not row or row["page_id"] != page_id or row["source_pdf"] != chapter["source_pdf"]
                    or str(row["class"]) != str(grade)
                    or {"Math": "Mathematics"}.get(row["subject"], row["subject"]) != subject
                    or row["edition"] != chapter["edition"]
                    or str(row["part"]) != PARTS.get(chapter["part"], "1") or page_id in pages):
                raise ValueError("Review catalog contains a duplicate or invalid canonical page mapping")
            pages[page_id] = {"chapter_id": key}
    return SimpleNamespace(chapters=chapters, pages=pages, text=pages.keys())


def csv_rows(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def metadata(path: Path):
    """Read provenance preceding the text field in SmartEd-built JSONL."""
    with path.open("rb") as stream:
        for raw in stream:
            if raw.strip():
                field = TEXT_FIELD.search(raw)
                yield json.loads(raw[:field.start()] + b"}" if field else raw), raw


def existing_metadata(path: Path):
    if path.is_file():
        yield from metadata(path)


def physical_key(row):
    return row["source_sha256"], int(row.get("pdf_page", row.get("page")))


def protected_pages():
    return {physical_key(row) for row in csv_rows(SAMPLE)
            if row["split"] == "test" or row["status"] != "active"}


def folio_anchors(document, *, first, last, excluded, contents):
    """Accept observations from a dominant footer offset, never extrapolate."""
    observations = defaultdict(set)
    for physical, page in enumerate(document, 1):
        if physical in excluded or physical in contents:
            continue
        band = page.rect.height
        footer = type(page.rect)(0, band * .88, page.rect.width, band * .94)
        for word in page.get_text("words", clip=footer):
            token = word[4]
            if token.isascii() and token.isdecimal():
                printed = int(token)
                if first <= printed <= last:
                    observations[printed - physical].add((printed, physical))

    counts = Counter({offset: len(pairs) for offset, pairs in observations.items()})
    if not counts:
        raise ValueError("No usable printed-page observations")
    offset, count = counts.most_common(1)[0]
    second = counts.most_common(2)[1][1] if len(counts) > 1 else 0
    if count < 10 or count < 4 * max(second, 1):
        raise ValueError("Printed-page observations do not establish a dominant offset")
    return offset, dict(sorted(observations[offset]))


def contiguous_ranges(pairs):
    ranges = []
    for printed, physical in sorted(pairs.items()):
        if ranges and ranges[-1]["printed_end"] == printed - 1 and ranges[-1]["physical_end"] == physical - 1:
            ranges[-1].update(printed_end=printed, physical_end=physical)
        else:
            ranges.append({"printed_start": printed, "printed_end": printed,
                           "physical_start": physical, "physical_end": physical,
                           "segment": "direct_footer_observation"})
    return ranges


def covered_pages(chapter, anchors, records, restricted):
    """Join only directly observed folios to exact, nonrestricted corpus rows."""
    bounds = chapter["printed_page_range"]
    source = chapter["source_sha256"]
    result = []
    for printed, physical in anchors.items():
        if not bounds["start"] <= printed <= bounds["end"] or (source, physical) in restricted:
            continue
        row = records.get((source, physical))
        if row is None:
            continue
        if (row["source_pdf"], str(row["class"]), row["subject"], str(row["part"]), row["edition"]) != (
            chapter["source_pdf"], str(chapter["class"]), chapter["subject"],
            PARTS[chapter["part"]], chapter["edition"],
        ):
            raise ValueError("Chemistry canonical page metadata disagrees with source mapping")
        result.append({"printed_page": printed, "physical_pdf_page": physical, "page_id": row["page_id"]})
    return result


def stage_chemistry(base, records, restricted):
    import pymupdf

    target = [chapter for chapter in base["chapters"]
              if chapter["class"] == 12 and chapter["subject"] == "Chemistry"]
    calibrations = read_json(ROOT / "reports/pcm_pagination_calibration_v1.json")["sources"]
    calibration_by_pdf = {row["source"]["source_pdf"]: row for row in calibrations}
    observations = {}
    for path in sorted({chapter["source_pdf"] for chapter in target}):
        chapters = [chapter for chapter in target if chapter["source_pdf"] == path]
        source = chapters[0]["source_sha256"]
        registry = verify_source_pdf(ROOT / path, source)
        calibration = calibration_by_pdf[path]
        contents = set(calibration["toc_evidence"]["physical_pdf_pages"])
        excluded = {page for sha, page in restricted if sha == source}
        with pymupdf.open(ROOT / path) as document:
            if len(document) != int(registry["page_count"]):
                raise ValueError("Chemistry source page count differs from its registered copy")
            offset, anchors = folio_anchors(
                document, first=min(c["printed_page_range"]["start"] for c in chapters),
                last=max(c["printed_page_range"]["end"] for c in chapters),
                excluded=excluded, contents=contents,
            )
        observations[path] = {"printed_minus_physical": offset, "direct_anchor_count": len(anchors)}
        for chapter in chapters:
            for page in chapter["mapped_physical_pages"]:
                if offset != page["printed_page"] - page["physical_pdf_page"]:
                    raise ValueError("New folio evidence disagrees with an existing mapped page")
            pages = covered_pages(chapter, anchors, records, restricted)
            # Keep existing approved pages when the fresh scan lacks their marker.
            by_print = {page["printed_page"]: page for page in chapter["mapped_physical_pages"]
                        if (source, page["physical_pdf_page"]) not in restricted}
            by_print.update({page["printed_page"]: page for page in pages})
            pages = [by_print[number] for number in sorted(by_print)]
            chapter["mapped_physical_pages"] = pages
            chapter["mapped_canonical_page_ids"] = [page["page_id"] for page in pages]
            chapter["mapped_page_count"] = len(pages)
            chapter["supported_physical_subranges"] = contiguous_ranges(
                {page["printed_page"]: page["physical_pdf_page"] for page in pages})
            bounds = chapter["printed_page_range"]
            missing = sorted(set(range(bounds["start"], bounds["end"] + 1)) - by_print.keys())
            chapter["unmapped_printed_ranges"] = [
                [span["printed_start"], span["printed_end"]]
                for span in contiguous_ranges({number: number for number in missing})
            ]
            chapter.update(mapping_status="staged_partial" if missing else "staged_complete",
                           calibration_status="direct_footer_evidence",
                           evidence_type="direct_footer_and_existing_approved_pages",
                           calibration_rule=f"printed minus physical = {offset}",
                           ambiguity_notes=[])
            chapter["missing_canonical_record_count"] = sum(
                (source, physical) not in records
                for printed, physical in anchors.items()
                if bounds["start"] <= printed <= bounds["end"] and (source, physical) not in restricted)
    return observations


def inventory(chapters):
    import pymupdf

    books = {row["pdf"]: row for row in csv_rows(BOOKS)}
    expected = {row["source_pdf"]: row["source_sha256"] for row in chapters}
    paths = set(expected)
    for directory in ("raw_pdfs", "raw_pdfs_new", "raw_pdfs_old"):
        paths.update(p.relative_to(ROOT).as_posix() for p in (DATA / directory).glob("*.pdf")
                     if "Biology" not in p.name)
    assets = {}
    hashes = defaultdict(list)
    for key in sorted(paths):
        path = ROOT / key
        registry = books.get(key, {})
        row = {
            "available": path.is_file(), "expected_sha256": expected.get(key, registry.get("source_sha256")),
            "expected_pages": int(registry["page_count"]) if registry.get("page_count") else None,
            "registry_status": registry.get("status"), "sha256": None, "actual_pages": None,
        }
        if not row["available"]:
            row["state"] = "missing"
        else:
            row["sha256"] = sha256_file(path)
            hashes[row["sha256"]].append(key)
            if row["sha256"] != row["expected_sha256"]:
                row["state"] = "hash_mismatch_or_unregistered"
            elif registry.get("status") != "active":
                row["state"] = "archive_or_frozen"
            else:
                try:
                    with pymupdf.open(path) as source:
                        row["actual_pages"] = len(source)
                        row["state"] = ("verified" if row["actual_pages"] == row["expected_pages"]
                                        else "page_count_mismatch")
                except (OSError, ValueError, RuntimeError):
                    row["state"] = "unreadable"
        assets[key] = row
    return assets, [files for files in hashes.values() if len(files) > 1]


def audit(chapters, assets, records, restricted):
    source_extracted = Counter()
    for row, _ in existing_metadata(EXTRACTION):
        source_extracted[row["source_pdf"]] += 1

    index_ids = {row["chunk_id"] for row, _ in existing_metadata(INDEX / "chunk_ids.jsonl")}
    sparse, dense, vector = Counter(), Counter(), Counter()
    for row, _ in existing_metadata(BM25):
        sparse[row["page_id"]] += 1
    for row, _ in existing_metadata(DENSE):
        dense[row["page_id"]] += 1
        if row["chunk_id"] in index_ids:
            vector[row["page_id"]] += 1

    sparse_text = {}
    known = {page["page_id"] for chapter in chapters for page in chapter["mapped_physical_pages"]
             if (chapter["source_sha256"], page["physical_pdf_page"]) not in restricted}
    for row, raw in existing_metadata(CORPUS):
        if row["page_id"] in known:
            text = json.loads(raw)["text"].strip()
            sparse_text[row["page_id"]] = (not text, len(text.split()) < 30 or "\ufffd" in text)

    formula_pages = set()
    formula_audit = DATA / "extracted/scientific-formulas-dev-v1/audit.json"
    if formula_audit.exists():
        # Match only development artifact keys to already eligible physical pages.
        formula_pages = set(read_json(formula_audit)["pages"])

    output = []
    for chapter in chapters:
        source = chapter["source_pdf"]
        file = assets[source]
        mapped = chapter["mapped_physical_pages"]
        pages = [page for page in mapped if page["page_id"] in known]
        valid = []
        for page in pages:
            record = records.get((chapter["source_sha256"], page["physical_pdf_page"]))
            if (record and record["page_id"] == page["page_id"] and record["source_pdf"] == source
                    and str(record["class"]) == str(chapter["class"]) and record["edition"] == chapter["edition"]
                    and {"Math": "Mathematics"}.get(record["subject"], record["subject"]) == chapter["subject"]
                    and str(record["part"]) == PARTS.get(chapter["part"], "1")):
                valid.append(page["page_id"])
        printed = chapter["printed_page_range"]
        expected = printed["end"] - printed["start"] + 1 if printed else None
        eligible = [pid for pid in valid if pid in sparse_text and not sparse_text[pid][0]]
        part = PARTS.get(chapter["part"], "1")
        covered_formulas = sum(
            f"{chapter['class']}_{chapter['subject'].replace('Mathematics', 'Math')}_{part}_p{page['physical_pdf_page']}"
            in formula_pages for page in pages)
        output.append({
            "grade": chapter["class"], "subject": chapter["subject"], "chapter": chapter["chapter_number"],
            "title": chapter["chapter_title"], "source": source, "source_status": file["state"],
            "source_sha256": file["sha256"], "source_expected_pages": file["expected_pages"],
            "source_actual_pages": file["actual_pages"], "source_extracted_pages": source_extracted[source],
            "expected_printed_pages": expected, "mapping_status": chapter["mapping_status"],
            "mapped_pages": len(mapped), "verified_eligible_pages": len(eligible),
            "excluded": {
                "unmapped_printed_pages": expected - len(mapped) if expected is not None else None,
                "historical_restricted_exclusions": chapter.get("restricted_page_exclusions_count", 0),
                "mapped_protected": len(mapped) - len(pages),
                "mapped_provenance_failures": len(pages) - len(valid),
                "mapped_empty_text": len(valid) - len(eligible),
            },
            "mapped_text_coverage": round(len(eligible) / expected, 4) if expected else None,
            "suspect_eligible_text_pages": sum(sparse_text[pid][1] for pid in eligible),
            "formula_development_artifact_pages": covered_formulas,
            "diagram_annotation_pages": None,
            "bm25_chunks": sum(sparse[pid] for pid in eligible),
            "dense_chunks": sum(dense[pid] for pid in eligible),
            "dense_indexed_chunks": sum(vector[pid] for pid in eligible),
            "lexical_retrieval_eligible": file["state"] == "verified" and bool(eligible),
            "has_dense_indexed_evidence": file["state"] == "verified" and any(vector[pid] for pid in eligible),
        })
    return output


def index_health():
    import numpy as np

    manifest = INDEX / "index_manifest.json"
    ids = INDEX / "chunk_ids.jsonl"
    vectors = INDEX / "embeddings.npy"
    absent = [path.relative_to(ROOT).as_posix() for path in (manifest, ids, vectors, DENSE) if not path.is_file()]
    if absent:
        return {"status": "incomplete", "missing_files": absent}
    try:
        config = read_json(manifest)
        indexed = [row["chunk_id"] for row, _ in metadata(ids)]
        source = [row["chunk_id"] for row, _ in metadata(DENSE)]
        data = np.load(vectors, mmap_mode="r", allow_pickle=False)
        checks = {
            "same_manifest_chunk_hash": config["chunk_file_sha256"] == sha256_file(DENSE),
            "same_chunk_order": indexed == source,
            "unique_chunk_ids": len(set(indexed)) == len(indexed),
            "valid_shape": list(data.shape) == [len(indexed), config["dimensions"]],
            "valid_values": bool(np.isfinite(data).all() and
                                 np.allclose(np.linalg.norm(data, axis=1), 1.0, atol=1e-4)),
        }
    except (ValueError, OSError, KeyError) as exc:
        return {"status": "invalid", "failure": type(exc).__name__}
    return {"status": "verified" if all(checks.values()) else "invalid", "checks": checks,
            "vector_count": len(indexed), "model": config.get("model"), "vector_file_sha256": sha256_file(vectors)}


def markdown(payload):
    lines = [
        "# PCM corpus intelligence audit", "",
        "Results use registered file hashes, physical page provenance, page maps and existing index membership.",
        "Text quality flags are diagnostic. They do not change eligibility thresholds. Diagram annotations have not been inventoried.",
        "Formula counts reflect the available development artifact only.", "",
        "| Grade | Subject | Chapter | Mapping | Expected | Eligible | Suspect text | Formula refs | BM25 chunks | Dense indexed |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in payload["chapters"]:
        fields = ("grade", "subject", "title", "mapping_status", "expected_printed_pages", "verified_eligible_pages",
                  "suspect_eligible_text_pages", "formula_development_artifact_pages", "bm25_chunks", "dense_indexed_chunks")
        lines.append("| " + " | ".join(str(row[field]).replace("|", "/") for field in fields) + " |")
    if "staged_chemistry" in payload:
        lines.extend(["", "## Staged Class 12 Chemistry repair", "",
                      "| Chapter | Expected printed pages | Eligible staged pages | Dense indexed chunks |",
                      "| --- | ---: | ---: | ---: |"])
        for row in payload["staged_chemistry"]["chapters"]:
            lines.append(f"| {row['title']} | {row['expected_printed_pages']} | "
                         f"{row['verified_eligible_pages']} | {row['dense_indexed_chunks']} |")
    lines.extend(["", "See the JSON report for asset hashes, source page counts, duplicate files, "
                  "individual rejection categories, and audit input fingerprints."])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--stage-chemistry", action="store_true")
    args = parser.parse_args()

    output = args.output_dir.resolve()
    if not output.is_relative_to(RESEARCH_DIR.resolve()):
        parser.error("Write local corpus reports under data/corpus-intelligence/")
    base = read_json(BASE_MAP)
    restricted = protected_pages()
    records = {}
    for row, _ in existing_metadata(CORPUS):
        key = physical_key(row)
        if key in records:
            raise ValueError("Canonical corpus contains duplicate physical provenance")
        records[key] = row
    assets, duplicate_groups = inventory(base["chapters"])
    payload = {
        "inputs_sha256": {path.relative_to(ROOT).as_posix(): sha256_file(path) if path.is_file() else None
                          for path in (BASE_MAP, CORPUS, EXTRACTION, BM25, DENSE, SAMPLE, BOOKS,
                                       INDEX / "index_manifest.json", INDEX / "chunk_ids.jsonl")},
        "assets": assets, "duplicate_asset_groups": duplicate_groups,
        "chapters": audit(base["chapters"], assets, records, restricted),
        "dense_index_integrity": index_health(),
    }
    missing = [{"expected_asset": path, **assets[path]} for path in
               sorted({row["source_pdf"] for row in base["chapters"]}) if assets[path]["state"] != "verified"]
    staged = None
    if args.stage_chemistry:
        if not records:
            parser.error("Canonical corpus is required for staged repair")
        folios = stage_chemistry(base, records, restricted)
        staged_chapters = []
        total = set()
        for chapter in base["chapters"]:
            pages = [p for p in chapter["mapped_physical_pages"]
                     if (chapter["source_sha256"], p["physical_pdf_page"]) not in restricted]
            ids = {p["page_id"] for p in pages}
            if total & ids or len(ids) != len(pages):
                raise ValueError("Staged map has duplicate page assignments")
            total.update(ids)
            staged_chapters.append({
                **chapter, "mapped_physical_pages": pages, "mapped_page_count": len(pages),
                "mapped_canonical_page_ids": [p["page_id"] for p in pages],
            })
        staged = {"schema_version": "staged-1", "base_map_sha256": sha256_file(BASE_MAP),
                  "protected_manifest_sha256": sha256_file(SAMPLE),
                  "corpus_sha256": sha256_file(CORPUS), "folio_observations": folios,
                  "unique_mapped_canonical_page_ids": len(total), "chapters": staged_chapters}
        payload["staged_chemistry"] = {
            "folio_observations": folios,
            "chapters": [row for row in audit(staged_chapters, assets, records, restricted)
                         if row["grade"] == 12 and row["subject"] == "Chemistry"],
        }
    output.mkdir(parents=True, exist_ok=False)
    (output / "audit.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (output / "audit.md").write_text(markdown(payload), encoding="utf-8")
    (output / "missing-assets.json").write_text(json.dumps(missing, indent=2), encoding="utf-8")
    if staged:
        (output / "staged-map.json").write_text(json.dumps(staged, indent=2), encoding="utf-8")
    print(f"Audited {len(payload['chapters'])} chapters; output: {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
