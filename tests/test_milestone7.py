from collections import Counter
import re

import pytest

from evaluation.m7_audit import anchored_span, retains, split_overlap
from evaluation.m7_chunks import CONFIGS, centered_passage, equation_regions, passages
from evaluation.m7_train import FAMILY_CAP, schedules


class WordTokenizer:
    def __call__(self, text, **kwargs):
        return {"offset_mapping": [match.span() for match in re.finditer(r"\S+", text)]}

    def num_special_tokens_to_add(self):
        return 2


def words(text):
    return WordTokenizer()(text)["offset_mapping"]


def test_centering_retains_late_evidence_that_head_truncation_loses():
    text = "Start with an introductory paragraph and several examples. V = I R is the relation."
    spans = words(text)
    evidence = anchored_span(text, "V = I\nR")
    head = passages("p", text, spans, "head128", 5)[0]
    centered = centered_passage("p", text, spans, evidence, 5)
    assert not retains(WordTokenizer(), head, dict(zip(("text_start", "text_end"), evidence)), 7)
    assert retains(WordTokenizer(), centered, dict(zip(("text_start", "text_end"), evidence)), 7)
    assert centered.text == text[centered.start:centered.end]
    with pytest.raises(ValueError, match="Expected one exact source span"):
        anchored_span("x + y and x + y", "x + y")


def test_non_oracle_sliding_windows_preserve_offsets_and_short_equation():
    text = "One little test before an equation.\nV = I R\nMore context about resistance. Another short sentence."
    offsets = words(text)
    math_bounds = equation_regions(text)
    assert math_bounds and text[math_bounds[0][0]:math_bounds[0][1]] == "V = I R"
    for mode in ("fixed128", "sentence128", "equation128"):
        windows = passages("p", text, offsets, mode, 7, overlap=2)
        assert all(w.text == text[w.start:w.end] and len(words(w.text)) <= 7 for w in windows)
        assert all(any(w.start <= a and b <= w.end for w in windows) for a, b in offsets)
    eq = passages("p", text, offsets, "equation128", 7, overlap=2)
    assert any("V = I R" in window.text for window in eq)
    assert "training_centered128" not in CONFIGS


def test_training_schedules_cap_merged_question_families():
    rows = [{"query_id": str(i), "reviewed_question_family": "same" if i < 6 else "other"} for i in range(9)]
    first = schedules(rows, 351)
    assert first == schedules(rows, 351)
    assert set(Counter(r["reviewed_question_family"] for batch in first for r in batch).values()) == {FAMILY_CAP}


def test_corrected_questions_cannot_duplicate_the_development_cohort():
    audited = [{"query": "A revised   question", "reviewed_question_family": "training"}]
    source = [{"query": "a revised question", "question_family": "evaluation", "development_partition": "development_eval"}]
    with pytest.raises(ValueError, match="overlap"):
        split_overlap(audited, source)
