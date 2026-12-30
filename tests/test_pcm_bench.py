"""Synthetic PCM benchmark validation and release regression tests."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from evaluation import pcm_bench

SNAPSHOT = "sha256:synthetic"
PAGES = [str(index) * 64 for index in range(1, 5)]


def chapter(number):
    return f"11-physics-{number}"


@pytest.fixture
def catalog():
    return SimpleNamespace(
        chapters={chapter(n): {"id": chapter(n), "grade": 11, "subject": "Physics"}
                  for n in range(1, 5)},
        pages={page: {"chapter_id": chapter(n)} for n, page in enumerate(PAGES, 1)},
        text=dict.fromkeys(PAGES, "Synthetic evidence"),
    )


def question(number, split):
    page_id = PAGES[number - 1]
    reviewers = ["reviewer-a", "reviewer-b"] if split == "test" else ["reviewer-a"]
    return {
        "query_id": f"q{number}", "query": f"Synthetic question {number}?",
        "grade": 11, "subject": "Physics", "chapter_id": chapter(number),
        "chapter_group": chapter(number), "question_family": f"family-{number}",
        "split": split, "corpus_snapshot": SNAPSHOT, "answerability": "answerable",
        "reasoning_type": "conceptual", "difficulty": "easy", "expected_answer": "Example",
        "adjudication_state": "double_review" if split == "test" else "single_review",
        "reviewers": reviewers, "judgments": [{"page_id": page_id, "label": "direct", "reviewers": reviewers}],
        "evidence": [{"page_id": page_id, "locator": "Example heading"}],
        "hard_negative_page_ids": [],
    }


def test_freeze_writes_hashed_separate_splits_and_refuses_overwrite(tmp_path, catalog, monkeypatch):
    rows = [question(index, split) for index, split in enumerate(pcm_bench.SPLITS, 1)]
    pcm_bench.validate_benchmark(rows, catalog, SNAPSHOT, reviewed=True)
    page_map = tmp_path / "map.json"
    page_map.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(pcm_bench, "PAGE_MAP", page_map)
    output = tmp_path / "v0.1"
    manifest = pcm_bench.freeze(rows, output, SNAPSHOT)
    assert manifest == json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    for split, record in manifest["splits"].items():
        path = output / f"{split}.jsonl"
        assert record == {"rows": 1, "sha256": pcm_bench.sha256_file(path)}
        assert pcm_bench.load_jsonl(path)[0]["split"] == split
    validation = output / "validation.jsonl"
    exported = tmp_path / "app-validation.jsonl"
    pcm_bench.export_validation([rows[1]], validation, exported, SNAPSHOT)
    assert pcm_bench.load_jsonl(exported)[0]["split"] == "development"
    with validation.open("a", encoding="utf-8") as stream:
        stream.write("\n")
    with pytest.raises(ValueError, match="differs from its frozen manifest"):
        pcm_bench.export_validation([rows[1]], validation, tmp_path / "tampered.jsonl", SNAPSHOT)
    with pytest.raises(FileExistsError):
        pcm_bench.freeze(rows, output, SNAPSHOT)


def test_no_family_or_judged_chapter_leakage(catalog):
    train = question(1, "train")
    test = question(2, "test")
    test["question_family"] = train["question_family"].upper()
    with pytest.raises(ValueError, match="question_family.*crosses splits"):
        pcm_bench.validate_benchmark([train, test], catalog, SNAPSHOT, reviewed=True)

    test = question(2, "test")
    train["judgments"].append({"page_id": PAGES[1], "label": "irrelevant", "reviewers": ["reviewer-a"]})
    train["hard_negative_page_ids"].append(PAGES[1])
    with pytest.raises(ValueError, match="chapter.*crosses splits"):
        pcm_bench.validate_benchmark([train, test], catalog, SNAPSHOT, reviewed=True)


def test_reviewed_export_requires_evidence_and_human_provenance(catalog):
    row = question(1, "validation")
    draft = deepcopy(row)
    draft.update(adjudication_state="draft", reviewers=[])
    pcm_bench.validate_benchmark([draft], catalog, SNAPSHOT, reviewed=False)
    with pytest.raises(ValueError, match="draft questions"):
        pcm_bench.validate_benchmark([draft], catalog, SNAPSHOT, reviewed=True)
    row["evidence"] = []
    with pytest.raises(ValueError, match="evidence locator"):
        pcm_bench.validate_benchmark([row], catalog, SNAPSHOT, reviewed=True)
    test_row = question(2, "test")
    test_row["adjudication_state"] = "single_review"
    with pytest.raises(ValueError, match="independent second review"):
        pcm_bench.validate_benchmark([test_row], catalog, SNAPSHOT, reviewed=True)


def test_independent_test_rejects_recycled_development_questions(catalog):
    row = question(2, "test")
    for metadata in ({"query_id": "PCM-M2-known"}, {"source_provenance": "SmartEd authored curriculum"}):
        with pytest.raises(ValueError, match="cannot enter the independent test"):
            pcm_bench.validate_benchmark([row | metadata], catalog, SNAPSHOT, reviewed=True)
