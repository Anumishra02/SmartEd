"""Author, validate, and freeze local SmartEd-PCM-Bench datasets."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import unicodedata

from api.curriculum import Curriculum

from .adapters import ApplicationRetrievalAdapter
from .contracts import ANSWERABILITY, load_jsonl, sha256_file, validate_dataset

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data" / "evaluation" / "pcm-bench"
CORPUS = ROOT / "data" / "processed" / "pcm_pages_v1.jsonl"
PAGE_MAP = ROOT / "reports" / "pcm_chapter_page_map_v2.json"
SPLITS = ("train", "validation", "test")
FAMILIES = {"conceptual", "numerical", "formula", "diagram", "multi_concept", "boundary"}
REVIEW_COUNTS = {"single_review": 1, "double_review": 2, "adjudicated": 2}
RETRIEVAL_FIELDS = ("query_id", "query", "grade", "subject", "chapter_group",
                    "question_family", "corpus_snapshot", "answerability", "adjudication_state", "judgments")


def private_path(path: Path) -> Path:
    path = path.resolve()
    if not path.is_relative_to(PRIVATE.resolve()):
        raise ValueError(f"PCM-Bench artifacts must be under {PRIVATE.relative_to(ROOT)}")
    return path


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def review_ids(value: object) -> set[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError("reviewers must be a list of non-empty reviewer IDs")
    ids = {item.strip().casefold() for item in value}
    if len(ids) != len(value):
        raise ValueError("reviewer IDs must be distinct")
    return ids


def retrieval_row(row: dict, split: str) -> dict:
    return {key: row[key] for key in RETRIEVAL_FIELDS} | {
        "split": split, "reasoning_type": row["reasoning_type"],
    }


def validate_benchmark(rows: list[dict], curriculum: Curriculum, snapshot: str, *, reviewed: bool) -> None:
    if not rows:
        raise ValueError("PCM-Bench requires at least one question")
    assignments = {}
    seen_queries = set()
    seen_ids = set()
    projections = {split: [] for split in SPLITS}

    def assign(kind: str, value: str, split: str) -> None:
        if assignments.setdefault((kind, value), split) != split:
            raise ValueError(f"{kind} {value!r} crosses splits")

    for row in rows:
        query_id = row.get("query_id")
        try:
            chapter = curriculum.chapters[row["chapter_id"]]
            split = row["split"]
            if split not in SPLITS or row["corpus_snapshot"] != snapshot:
                raise ValueError("invalid split or corpus snapshot")
            if (row["grade"], row["subject"]) != (chapter["grade"], chapter["subject"]):
                raise ValueError("chapter eligibility does not match grade and subject")
            if not isinstance(query_id, str) or not query_id.strip() or query_id in seen_ids:
                raise ValueError("empty or duplicate query ID")
            seen_ids.add(query_id)
            query = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", row["query"]).strip()).casefold()
            if not query or query in seen_queries:
                raise ValueError("empty or duplicate question")
            seen_queries.add(query)
            for field in ("chapter_group", "question_family"):
                value = row[field].strip().casefold()
                if not value:
                    raise ValueError(f"{field} is required")
                assign(field, value, split)
            assign("chapter", chapter["id"], split)
            if row["reasoning_type"] not in FAMILIES or row["difficulty"] not in {"easy", "medium", "hard"}:
                raise ValueError("invalid reasoning type or difficulty")
            if row["answerability"] not in ANSWERABILITY:
                raise ValueError("invalid answerability")

            state = row["adjudication_state"]
            reviewers = review_ids(row["reviewers"])
            if state == "draft":
                if reviewed or reviewers:
                    raise ValueError("draft questions cannot claim review or be released")
                continue
            minimum_reviewers = REVIEW_COUNTS.get(state)
            if minimum_reviewers is None or len(reviewers) < minimum_reviewers:
                raise ValueError("human review state requires reviewer provenance")
            if split == "test" and state not in {"double_review", "adjudicated"}:
                raise ValueError("test questions require independent second review")
            if split == "test" and (query_id.startswith(("PCM-M2-", "PCM-PILOT-"))
                                    or row.get("source_provenance") == "SmartEd authored curriculum"):
                raise ValueError("published curriculum and development drafts cannot enter the independent test")
            if not row["expected_answer"].strip():
                raise ValueError("reviewed questions require an expected answer or abstention rationale")
            if row["reasoning_type"] == "diagram" and not row.get("image_path"):
                raise ValueError("diagram questions require a private image reference")

            judgments = row["judgments"]
            labels = {item["page_id"]: item["label"] for item in judgments}
            for item in judgments:
                page_id = item["page_id"]
                if page_id not in curriculum.text:
                    raise ValueError(f"unmapped or ineligible page ID {page_id}")
                page_chapter = curriculum.chapters[curriculum.pages[page_id]["chapter_id"]]
                if (page_chapter["grade"], page_chapter["subject"]) != (row["grade"], row["subject"]):
                    raise ValueError("judgment falls outside the question's class and subject")
                assign("chapter", page_chapter["id"], split)
                if item["label"] != "unjudged" and not review_ids(item.get("reviewers")) <= reviewers:
                    raise ValueError("page reviewers must be declared on the question")

            positives = {page_id for page_id, label in labels.items() if label in {"direct", "partial"}}
            evidence = row["evidence"]
            evidence_pages = {item["page_id"] for item in evidence}
            if positives != evidence_pages or any(not item["locator"].strip() for item in evidence):
                raise ValueError("every relevant page needs an evidence locator")
            if row["answerability"] != "answerable" and positives:
                raise ValueError("an abstention question cannot have relevant answer evidence")
            abstention_pages = {page_id for page_id, label in labels.items() if label == "abstention_support"}
            abstention_evidence = row.get("abstention_evidence", [])
            if (abstention_pages != {item["page_id"] for item in abstention_evidence}
                    or any(not item["locator"].strip() for item in abstention_evidence)):
                raise ValueError("every abstention-supporting page needs a separate evidence locator")
            negatives = row["hard_negative_page_ids"]
            if len(set(negatives)) != len(negatives) or any(labels.get(page) != "irrelevant" for page in negatives):
                raise ValueError("hard negatives must be distinct, explicitly judged irrelevant pages")
            projections[split].append(retrieval_row(row, "test" if split == "test" else "development"))
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            raise ValueError(f"{query_id or 'unnamed question'}: {exc}") from exc

    for group in projections.values():
        validate_dataset(group)


def draft_pool(path: Path, curriculum: Curriculum, snapshot: str) -> list[dict]:
    from api.main import Retrieval

    rows = load_jsonl(path)
    if any(row.get("split") == "test" or row.get("adjudication_state") != "draft" for row in rows):
        raise ValueError("candidate pooling accepts only train or validation drafts")
    validate_benchmark(rows, curriculum, snapshot, reviewed=False)
    adapters = [ApplicationRetrievalAdapter(Retrieval(curriculum, mode)) for mode in (False, True)]
    for row in rows:
        # Sort by page ID so the review packet conceals model identity and rank.
        pages = sorted({page for adapter in adapters for page in adapter.rank(row)})
        row["review_candidates"] = [
            {"page_id": page, **{key: curriculum.pages[page][key]
             for key in ("chapter_id", "printed_page", "physical_pdf_page")}}
            for page in pages
        ]
        row["judgments"] = [{"page_id": page, "label": "unjudged", "reviewers": []} for page in pages]
    return rows


def freeze(rows: list[dict], output: Path, snapshot: str, *, page_map: Path | None = None) -> dict:
    counts = Counter(row["split"] for row in rows)
    if set(counts) != set(SPLITS):
        raise ValueError("freezing a benchmark requires train, validation, and test questions")
    output.mkdir(parents=True, exist_ok=False)
    files = {}
    for split in SPLITS:
        path = output / f"{split}.jsonl"
        selected = sorted((row for row in rows if row["split"] == split), key=lambda row: row["query_id"])
        write_jsonl(path, selected)
        files[split] = {"rows": len(selected), "sha256": sha256_file(path)}
    manifest = {
        "dataset": "SmartEd-PCM-Bench", "schema_version": "1.0", "version": output.name,
        "corpus_snapshot": snapshot, "page_map_sha256": sha256_file(page_map or PAGE_MAP), "splits": files,
    }
    with (output / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2)
        stream.write("\n")
    return manifest


def export_validation(rows: list[dict], dataset: Path, output: Path, snapshot: str,
                      *, page_map: Path | None = None) -> None:
    if any(row["split"] != "validation" for row in rows):
        raise ValueError("export requires a validation-only file")
    manifest_path = dataset.parent / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected = {"rows": len(rows), "sha256": sha256_file(dataset)}
        if (manifest.get("corpus_snapshot") != snapshot
                or manifest.get("page_map_sha256") != sha256_file(page_map or PAGE_MAP)
                or manifest.get("splits", {}).get("validation") != expected):
            raise ValueError("validation file differs from its frozen manifest")
    write_jsonl(output, [retrieval_row(row, "development") for row in rows])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("pool", "validate", "freeze", "export-validation"))
    parser.add_argument("--dataset", type=Path, required=True, help="JSONL input under the private PCM-Bench directory")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--map", type=Path, help="Optional staged corpus intelligence page map")
    args = parser.parse_args()
    try:
        dataset = private_path(args.dataset)
        if args.command != "validate" and args.output is None:
            raise ValueError("--output is required")
        output = private_path(args.output) if args.output else None
        snapshot = f"sha256:{sha256_file(CORPUS)}"
        page_map = PAGE_MAP
        if args.map:
            from corpus.audit import verify_staged_map

            page_map = args.map.resolve()
            verify_staged_map(page_map)
        if args.command == "pool":
            curriculum = Curriculum(page_map=page_map)
            rows = draft_pool(dataset, curriculum, snapshot)
            write_jsonl(output, rows)
        else:
            from corpus.audit import review_catalog

            rows = load_jsonl(dataset)
            validate_benchmark(rows, review_catalog(page_map), snapshot, reviewed=args.command != "validate")
            if args.command == "freeze":
                freeze(rows, output, snapshot, page_map=page_map)
            elif args.command == "export-validation":
                export_validation(rows, dataset, output, snapshot, page_map=page_map)
        print(f"{args.command}: {len(rows)} questions | {dict(Counter(row['adjudication_state'] for row in rows))}")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
