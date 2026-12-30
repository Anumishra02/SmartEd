"""Regression tests for folio repair and private development-only research."""
from pathlib import Path

import pymupdf
import pytest

from corpus.audit import contiguous_ranges, covered_pages, folio_anchors, metadata
from evaluation import train_retriever
from evaluation import research_retrieval
from evaluation.research_retrieval import weighted_rrf


def test_footer_scan_uses_direct_folios_only_and_skips_protected_pages():
    with pymupdf.open() as document:
        for printed in range(1, 18):
            page = document.new_page(width=500, height=800)
            page.insert_text((60, 90), str(99 - printed))
            if printed != 6:
                page.insert_text((70, 730), str(printed))
        offset, found = folio_anchors(document, first=1, last=100, excluded={4}, contents={2})
    assert offset == 0
    assert found == {printed: printed for printed in range(1, 18) if printed not in (2, 4, 6)}
    assert [(span["printed_start"], span["printed_end"]) for span in contiguous_ranges(found)] == [
        (1, 1), (3, 3), (5, 5), (7, 17),
    ]


def test_folio_mapping_requires_exact_provenance_and_protects_review_assets():
    chapter = {
        "printed_page_range": {"start": 1, "end": 4}, "part": "Part I",
        "source_sha256": "verified", "source_pdf": "private/chemistry.pdf",
        "class": 12, "subject": "Chemistry", "edition": "fixture",
    }
    base = {**chapter, "class": "12", "part": "1"}
    records = {
        ("verified", page): {**base, "page_id": f"page-{page}"}
        for page in (33, 34, 36)
    }
    anchors = {1: 33, 2: 34, 3: 35, 4: 36}
    assert [r["physical_pdf_page"] for r in covered_pages(chapter, anchors, records, {("verified", 34)})] == [33, 36]
    records[("verified", 36)]["edition"] = "conflicting edition"
    with pytest.raises(ValueError, match="metadata disagrees"):
        covered_pages(chapter, anchors, records, {("verified", 34)})


def test_metadata_reader_keeps_body_out_of_the_decoded_record(tmp_path):
    path = tmp_path / "rows.jsonl"
    path.write_bytes(b'{"page_id":"a", "text":"\xff"}\n')
    (record, _), = metadata(path)
    assert record == {"page_id": "a"}


def test_weighted_rrf_uses_branch_depth_and_weights():
    assert weighted_rrf(["A", "B", "C"], ["B", "C", "D"], (1, 1), 2) == ["B", "A", "C"]
    assert weighted_rrf(["A", "B"], ["B", "C"], (0, 1), 1) == ["B"]


def test_lexical_shortlist_keeps_candidates_separate_for_each_query(monkeypatch):
    class Lexical:
        index_ms = 5

        def __init__(self, *args, **kwargs):
            assert kwargs["mode"] == "bm25"

        def rank(self, row):
            return {"x": ["a"], "y": ["b"]}[row["query_id"]]

    monkeypatch.setattr(research_retrieval, "ExperimentAdapter", Lexical)
    scope = {key: (11, "Physics") for key in ("a", "b", "c")}
    eligible, candidates, timing = research_retrieval.lexical_shortlist(
        [{"query_id": "x"}, {"query_id": "y"}], scope, 5)
    assert eligible.keys() == {"a", "b"}
    assert candidates == {"x": {"a"}, "y": {"b"}}
    assert timing["index_setup_ms"] == 5


def test_training_split_reader_never_opens_frozen_test(tmp_path, monkeypatch):
    manifest = {
        "dataset": "SmartEd-PCM-Bench", "corpus_snapshot": "sha256:fixture",
        "page_map_sha256": "fixture", "splits": {
            name: {"sha256": "fixture", "rows": 1} for name in ("train", "validation", "test")
        },
    }
    monkeypatch.setattr(train_retriever, "read_json", lambda _: manifest)
    monkeypatch.setattr(train_retriever, "sha256_file", lambda _: "fixture")
    monkeypatch.setattr(train_retriever, "review_catalog", lambda _: None)
    monkeypatch.setattr(train_retriever, "validate_benchmark", lambda *args, **kwargs: None)
    opened = []

    def load(path):
        opened.append(path.name)
        assert path.name != "test.jsonl"
        return [{"split": path.stem}]

    monkeypatch.setattr(train_retriever, "load_jsonl", load)
    result, _ = train_retriever.reviewed_splits(tmp_path, Path("map.json"))
    assert opened == ["train.jsonl", "validation.jsonl"]
    assert set(result) == {"train", "validation"}
