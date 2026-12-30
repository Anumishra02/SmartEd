"""Tests for separate AI-assisted development and weak-training provenance."""
from copy import deepcopy

import pytest

from evaluation.pcm_bench import validate_benchmark
from evaluation.silver_development import METHOD, validate_silver


def fixture_row(query, chapter, partition="weak_train"):
    page = "a" * 64 if query == "q" else "b" * 64
    return {
        "query_id": query, "query": "Fixture " + query, "grade": 12, "subject": "Chemistry",
        "chapter_id": chapter, "chapter_group": chapter, "question_family": "family-" + query,
        "corpus_snapshot": "fixture", "split": "development", "development_partition": partition,
        "adjudication_state": "silver", "annotation_method": METHOD, "answerability": "answerable",
        "expected_answer": "Illustrative answer", "reviewers": [], "source_provenance": "synthetic",
        "judgments": [{"page_id": page, "label": "direct", "reviewers": []}],
        "verified_judgments": [{"page_id": page, "label": "direct", "chapter_id": chapter}],
        "hard_negative_page_ids": [],
    }


def test_silver_train_and_development_fail_closed_on_reserved_and_shared_chapters():
    train = fixture_row("q", "12-chemistry-1")
    dev = fixture_row("r", "12-chemistry-3", "development_eval")
    validate_silver([train, dev])
    dev["verified_judgments"][0]["chapter_id"] = train["chapter_id"]
    with pytest.raises(ValueError, match="cross-partition evidence"):
        validate_silver([train, dev])
    dev["verified_judgments"][0]["chapter_id"] = "12-chemistry-5"
    with pytest.raises(ValueError, match="Reserved chapter"):
        validate_silver([train, dev])


def test_silver_labels_cannot_claim_reviewers_or_reclassify_support_as_hard_negative():
    row = fixture_row("q", "12-chemistry-3", "development_eval")
    validate_silver([row])
    with pytest.raises(ValueError, match="declared weak training"):
        validate_silver([row | {"reviewers": ["not-a-real-reviewer"]}])
    support = deepcopy(row)
    support["answerability"] = "unanswerable"
    support["judgments"][0]["label"] = support["verified_judgments"][0]["label"] = "abstention_support"
    validate_silver([support])
    support["hard_negative_page_ids"] = [support["judgments"][0]["page_id"]]
    with pytest.raises(ValueError, match="explicitly judged irrelevant"):
        validate_silver([support])
    mismatched = deepcopy(row)
    mismatched["verified_judgments"] = []
    with pytest.raises(ValueError, match="matching source verification"):
        validate_silver([mismatched])


def test_gold_release_rejects_silver_even_if_split_name_is_changed():
    from types import SimpleNamespace

    row = fixture_row("q", "12-chemistry-3") | {"split": "train", "reasoning_type": "conceptual", "difficulty": "easy"}
    catalog = SimpleNamespace(chapters={"12-chemistry-3": {"grade": 12, "subject": "Chemistry", "id": "12-chemistry-3"}})
    with pytest.raises(ValueError, match="human review state"):
        validate_benchmark([row], catalog, "fixture", reviewed=True)
