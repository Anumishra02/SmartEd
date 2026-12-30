"""Build and validate AI-assisted development labels without human-review claims."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from corpus.audit import CORPUS, protected_pages, read_json, verify_staged_map
from extraction.pdf_source_guard import verify_source_pdf
from .contracts import load_jsonl, sha256_file, validate_dataset
from .pcm_bench import private_path, write_jsonl

METHOD = "ai_assisted_silver"
RESERVED = {"12-chemistry-4", "12-chemistry-5"}


def validate_silver(rows):
    validate_dataset(rows)
    if not rows:
        raise ValueError("A nonempty silver release is required")
    assignments, families, queries = {}, {}, set()
    for row in rows:
        partition = row["development_partition"]
        if (partition not in {"weak_train", "development_eval"} or row["split"] != "development"
                or row["adjudication_state"] != "silver" or row.get("annotation_method") != METHOD
                or row.get("reviewers")):
            raise ValueError("Silver data may be used only for declared weak training or development evaluation")
        chapter = row["chapter_id"]
        if row["chapter_group"] != chapter:
            raise ValueError("Silver chapter groups must use their canonical chapter ID")
        family = row["question_family"].strip().casefold()
        query = " ".join(row["query"].casefold().split())
        if not family or query in queries or families.setdefault(family, partition) != partition:
            raise ValueError("A question or question family is duplicated across development partitions")
        queries.add(query)
        if not row["expected_answer"].strip():
            raise ValueError("Silver rows require an answer or an abstention rationale")
        verified = row["verified_judgments"]
        if (len(verified) != len(row["judgments"])
                or {(j["page_id"], j["label"]) for j in verified}
                != {(j["page_id"], j["label"]) for j in row["judgments"]}):
            raise ValueError("Every silver label requires a matching source verification")
        for item in [{"chapter_id": chapter}, *verified]:
            key = item["chapter_id"]
            if not key.startswith(f"{row['grade']}-{row['subject'].lower()}-"):
                raise ValueError("Silver evidence must match the question class and subject")
            if key in RESERVED or assignments.setdefault(key, partition) != partition:
                raise ValueError("Reserved chapter or cross-partition evidence in silver release")
        ids = {j["page_id"]: j["label"] for j in row["judgments"]}
        if any(ids.get(page) != "irrelevant" for page in row["hard_negative_page_ids"]):
            raise ValueError("A hard negative must be explicitly judged irrelevant")
        if row["answerability"] != "answerable" and any(v in {"direct", "partial"} for v in ids.values()):
            raise ValueError("An abstention question cannot carry answer relevance")


def build_release(specs, source_rows, staged):
    import pymupdf
    from contextlib import ExitStack
    import re
    from corpus.audit import ROOT

    originals = {row["query_id"]: row for row in source_rows}
    restricted = protected_pages()
    snapshot = f"sha256:{sha256_file(CORPUS)}"
    pages = {}
    for chapter in staged["chapters"]:
        key = f"{chapter['class']}-{chapter['subject'].lower()}-{chapter['chapter_number']}"
        if key in RESERVED:
            continue
        for physical in chapter["mapped_physical_pages"]:
            if (chapter["source_sha256"], physical["physical_pdf_page"]) not in restricted:
                pages[key, physical["printed_page"]] = physical | {
                    "chapter_id": key, "source_pdf": chapter["source_pdf"], "source_sha256": chapter["source_sha256"]}
    rows = []
    with ExitStack() as stack:
        documents = {}
        for spec in specs:
            original = originals.get(spec["query_id"], {})
            row = {key: original[key] for key in ("query_id", "query", "chapter_id", "grade", "subject",
                                                  "question_family", "reasoning_type", "difficulty") if key in original}
            row.update({key: value for key, value in spec.items() if key != "labels"})
            row.update(split="development", chapter_group=row["chapter_id"], corpus_snapshot=snapshot,
                       adjudication_state="silver", annotation_method=METHOD, reviewers=[],
                       judgments=[], verified_judgments=[], hard_negative_page_ids=[])
            for label in spec["labels"]:
                page = pages[label.get("chapter_id", row["chapter_id"]), label["printed_page"]]
                key = page["source_pdf"]
                if key not in documents:
                    verify_source_pdf(ROOT / key, page["source_sha256"])
                    documents[key] = stack.enter_context(pymupdf.open(ROOT / key))
                text = " ".join(documents[key].load_page(page["physical_pdf_page"] - 1).get_text().split())
                if not label.get("locator") or not label.get("reason") or not re.search(label["anchor"], text, re.I):
                    raise ValueError(f"{row['query_id']}: source anchor or verification rationale missing for page {page['printed_page']}")
                row["judgments"].append({"page_id": page["page_id"], "label": label["label"], "reviewers": []})
                row["verified_judgments"].append(page | {
                    "label": label["label"], "locator": label["locator"], "reason": label["reason"],
                    "verification": "ai_assisted_verified_local_pdf",
                })
                if label.get("hard_negative"):
                    row["hard_negative_page_ids"].append(page["page_id"])
            rows.append(row)
    validate_silver(rows)
    return rows


def verified_rows(path):
    manifest = read_json(path.parent / "manifest.json")
    if (manifest.get("release_kind") != METHOD or manifest["dataset_sha256"] != sha256_file(path)
            or manifest["corpus_sha256"] != sha256_file(CORPUS)):
        raise ValueError("Invalid silver release fingerprint")
    rows = load_jsonl(path)
    if len(rows) != manifest["rows"]:
        raise ValueError("Silver manifest count differs from dataset")
    validate_silver(rows)
    return manifest, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("specs", "packet", "map", "archive", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        specs, packet, archive, destination = map(private_path, (args.specs, args.packet, args.archive, args.output_dir))
        staged = verify_staged_map(args.map)
        archived = read_json(archive)
        if archived.get("review_method") != "ai_assisted" or archived["source_packet_sha256"] != sha256_file(packet):
            raise ValueError("Source review archive does not match the original packet")
        for name, receipt in archived["files"].items():
            if sha256_file(archive.parent / name) != receipt["sha256"]:
                raise ValueError("Original AI-assisted export integrity check failed")
        rows = build_release(load_jsonl(specs), load_jsonl(packet), staged)
        destination.mkdir(parents=True, exist_ok=False)
        dataset = destination / "silver.jsonl"
        write_jsonl(dataset, rows)
        manifest = {"release_kind": METHOD, "version": destination.name, "rows": len(rows),
                    "corpus_sha256": sha256_file(CORPUS), "dataset_sha256": sha256_file(dataset),
                    "staged_map_sha256": sha256_file(args.map), "specs_sha256": sha256_file(specs),
                    "original_review_manifest_sha256": sha256_file(archive),
                    "original_packet_sha256": sha256_file(packet), "reserved_chapters": sorted(RESERVED)}
        (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(dataset)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
