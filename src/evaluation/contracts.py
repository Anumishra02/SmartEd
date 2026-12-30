"""Versioned, privacy-safe dataset and run-manifest contracts."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
LABELS = {"direct": 2, "partial": 1, "abstention_support": 0, "irrelevant": 0, "unjudged": None}
ANSWERABILITY = {"answerable", "unanswerable", "out_of_scope"}
SPLITS = {"development", "test"}
ADJUDICATION_STATES = {"silver", "single_review", "double_review", "adjudicated"}
PAGE_ID_RE = re.compile(r"^[0-9a-f]{64}$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at {path}:{line_no}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"Expected an object at {path}:{line_no}")
            rows.append(row)
    return rows


def validate_dataset(rows: list[dict[str, Any]]) -> None:
    """Validate query metadata, page judgments, and group-disjoint splits."""
    seen_ids: set[str] = set()
    group_splits: dict[str, str] = {}
    for index, row in enumerate(rows):
        prefix = f"dataset row {index + 1}"
        required = ("query_id", "query", "grade", "subject", "chapter_group",
                    "question_family", "corpus_snapshot", "split", "answerability", "adjudication_state", "judgments")
        missing = [key for key in required if key not in row]
        if missing:
            raise ValueError(f"{prefix} missing fields: {', '.join(missing)}")
        query_id = row["query_id"]
        if not isinstance(query_id, str) or not query_id.strip() or query_id in seen_ids:
            raise ValueError(f"{prefix} has an empty or duplicate query_id")
        seen_ids.add(query_id)
        if not isinstance(row["query"], str) or not row["query"].strip():
            raise ValueError(f"{prefix} query must be non-empty")
        if row["grade"] not in (11, 12):
            raise ValueError(f"{prefix} grade must be 11 or 12")
        if row["subject"] not in {"Physics", "Chemistry", "Mathematics"}:
            raise ValueError(f"{prefix} has an unsupported subject")
        if row["split"] not in SPLITS:
            raise ValueError(f"{prefix} has an unsupported split")
        if row["answerability"] not in ANSWERABILITY:
            raise ValueError(f"{prefix} has an unsupported answerability")
        if row["adjudication_state"] not in ADJUDICATION_STATES:
            raise ValueError(f"{prefix} has an unsupported adjudication_state")
        if not isinstance(row["corpus_snapshot"], str) or not row["corpus_snapshot"].strip():
            raise ValueError(f"{prefix} corpus_snapshot must be non-empty")
        group = row["chapter_group"]
        if not isinstance(group, str) or not group.strip():
            raise ValueError(f"{prefix} chapter_group must be non-empty")
        previous = group_splits.setdefault(group, row["split"])
        if previous != row["split"]:
            raise ValueError(f"chapter_group {group!r} leaks across splits")
        if not isinstance(row["judgments"], list):
            raise ValueError(f"{prefix} judgments must be a list")
        judged_pages: set[str] = set()
        for judgment in row["judgments"]:
            if not isinstance(judgment, dict):
                raise ValueError(f"{prefix} contains a non-object judgment")
            page_id, label = judgment.get("page_id"), judgment.get("label")
            if not isinstance(page_id, str) or not PAGE_ID_RE.fullmatch(page_id):
                raise ValueError(f"{prefix} contains an invalid page_id")
            if page_id in judged_pages:
                raise ValueError(f"{prefix} contains duplicate page judgment {page_id}")
            judged_pages.add(page_id)
            if label not in LABELS:
                raise ValueError(f"{prefix} contains an invalid judgment label")
            reviewers = judgment.get("reviewers", [])
            if not isinstance(reviewers, list) or any(not isinstance(x, str) or not x for x in reviewers):
                raise ValueError(f"{prefix} has invalid reviewer metadata")
            if (row["adjudication_state"] != "silver"
                    and label != "unjudged" and not reviewers):
                raise ValueError(f"{prefix} judgment {page_id} requires reviewer provenance")
            if row["adjudication_state"] == "silver" and reviewers:
                raise ValueError(f"{prefix} silver judgments must not claim human reviewers")
            if label == "abstention_support" and row["answerability"] == "answerable":
                raise ValueError(f"{prefix} abstention evidence requires an abstention question")
        if row["answerability"] == "answerable" and not any(
            item["label"] in {"direct", "partial"} for item in row["judgments"]
        ):
            raise ValueError(f"{prefix} is answerable but has no relevant page judgment")


def build_run_manifest(*, dataset_path: Path, corpus_sha256: str,
                       index_sha256: str, model_revision: str,
                       code_revision: str, adapter: str, config: dict[str, Any],
                       metric_version: str = "1.0") -> dict[str, Any]:
    """Create a reproducibility manifest without embedding textbook content."""
    return {
        "manifest_version": "1.0",
        "dataset_sha256": sha256_file(dataset_path),
        "corpus_sha256": corpus_sha256,
        "index_sha256": index_sha256,
        "model_revision": model_revision,
        "code_revision": code_revision,
        "adapter": adapter,
        "config": config,
        "metric_version": metric_version,
    }
