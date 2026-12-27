"""Convert the historical PCM silver labels into a local replay dataset."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from .contracts import load_jsonl, sha256_file, validate_dataset

ROOT = Path(__file__).resolve().parents[2]
LEGACY_LABELS = "data/evaluation/pcm_queries_silver_v1.jsonl"
PAGE_MAP = "reports/pcm_chapter_page_map_v2.json"
SUBJECTS = {"CHE": "Chemistry", "MAT": "Mathematics", "PHY": "Physics"}
QUERY_ID = re.compile(r"PCM(11|12)-(CHE|MAT|PHY)-[0-9]+")


def convert_silver(rows, chapter_map, corpus_sha256):
    pages = {}
    for chapter in chapter_map["chapters"]:
        scope = int(chapter["class"]), chapter["subject"]
        group = f"{scope[0]}-{scope[1].lower()}-{chapter['chapter_number']}"
        for page in chapter["mapped_physical_pages"]:
            pid = page["page_id"]
            if pid in pages:
                raise ValueError(f"Duplicate mapped page: {pid}")
            pages[pid] = scope, group

    converted, excluded, seen = [], [], set()
    for row in rows:
        qid = row.get("query_id")
        match = QUERY_ID.fullmatch(qid) if isinstance(qid, str) else None
        if not match or qid in seen:
            raise ValueError(f"Invalid or duplicate legacy query ID: {qid}")
        seen.add(qid)
        if row.get("review_status") != "silver_not_human_verified" or row.get("split", "development") != "development":
            raise ValueError(f"Expected development silver provenance for {qid}")
        if row["decision"] == "uncertain":
            excluded.append(qid)
            continue
        if row["decision"] != "relevant":
            raise ValueError(f"Unsupported legacy decision for {qid}")
        grade, subject = int(match[1]), SUBJECTS[match[2]]
        relevant = row["relevant_page_ids"]
        if not isinstance(relevant, list) or not relevant:
            raise ValueError(f"Missing relevant pages for {qid}")
        chapter_groups = set()
        for pid in relevant:
            if pid not in pages or pages[pid][0] != (grade, subject):
                raise ValueError(f"Unmapped or out-of-scope judgment for {qid}")
            chapter_groups.add(pages[pid][1])
        if len(chapter_groups) != 1:
            raise ValueError(f"Expected one mapped chapter group for {qid}")
        converted.append({
            "query_id": qid, "query": row["query"], "grade": grade, "subject": subject,
            "chapter_group": chapter_groups.pop(), "question_family": f"legacy:{qid}",
            "corpus_snapshot": f"sha256:{corpus_sha256}", "split": "development",
            "adjudication_state": "silver", "answerability": "answerable",
            "judgments": [{"page_id": pid, "label": "direct", "reviewers": []} for pid in relevant],
            "legacy_review_method": row["review_method"],
        })
    validate_dataset(converted)
    if not converted:
        raise ValueError("No eligible legacy queries")
    return converted, sorted(excluded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, default=ROOT / LEGACY_LABELS)
    parser.add_argument("--page-map", type=Path, default=ROOT / PAGE_MAP)
    parser.add_argument("--corpus", type=Path, default=ROOT / "data/processed/pcm_pages_v1.jsonl")
    parser.add_argument("--report", type=Path, default=ROOT / "reports/hybrid_rrf_v1.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    for path, recorded_name in ((args.labels, LEGACY_LABELS), (args.page_map, PAGE_MAP)):
        if sha256_file(path) != report["sha256"][recorded_name]:
            parser.error(f"{recorded_name} does not match the historical report digest")
    converted, excluded = convert_silver(load_jsonl(args.labels), json.loads(args.page_map.read_text(encoding="utf-8")),
                                         sha256_file(args.corpus))
    scope = report["evaluation_scope"]
    if len(converted) != scope["evaluable_queries"] or excluded != sorted(scope["excluded_query_ids"]):
        parser.error("Imported query coverage differs from the historical experiment")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        for row in converted:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Imported {len(converted)} development silver queries. Excluded {len(excluded)} uncertain queries.")


if __name__ == "__main__":
    main()
