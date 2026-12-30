"""Synthetic coverage of the Milestone 4 evaluation and review gates."""
import pytest

from evaluation.chemistry_comparison import check_planned_queries, evidence_availability
from evaluation.focus_review import select_validation
from evaluation.routing_audit import margin_signal
from evaluation.train_retriever import audit_negative_conflicts
from evaluation.tutor_outcomes import paired_outcomes


def validation_plan():
    return {"staged_map_sha256": "map", "splits": {
        "train": {"chapters": [{"chapter_id": "12-chemistry-1"}]},
        "validation": {"chapters": [{"chapter_id": "12-chemistry-3"}], "review_queue": [
            {"query_id": "q", "chapter_id": "12-chemistry-3"}]},
        "independent_test_reserve": {"chapters": [{"chapter_id": "12-chemistry-4"}]},
    }}


def test_focus_selects_only_validation_drafts_and_checks_frozen_comparison_cohort():
    plan = validation_plan()
    row = {"query_id": "q", "chapter_id": "12-chemistry-3", "grade": 12, "subject": "Chemistry",
           "split": "validation", "adjudication_state": "draft"}
    assert select_validation(plan, [row, row | {"query_id": "other", "chapter_id": "12-chemistry-4"}]) == [row]
    check_planned_queries([row], plan, "map")
    with pytest.raises(ValueError, match="requires every planned"):
        check_planned_queries([], plan, "map")
    plan["splits"]["independent_test_reserve"]["chapters"].append({"chapter_id": "12-chemistry-3"})
    with pytest.raises(ValueError, match="overlap"):
        select_validation(plan, [row])


def test_corpus_evidence_availability_retains_the_same_gold_denominator():
    rows = [{"answerability": "answerable", "judgments": [
        {"page_id": "a", "label": "direct"}, {"page_id": "b", "label": "partial"},
    ]}, {"answerability": "unanswerable", "judgments": []}]
    before, after = [{}, {}], [{}, {}]
    assert evidence_availability(rows, before, {"a"})["eligible_gold_pages"] == 1
    assert evidence_availability(rows, after, {"a", "b"})["eligible_gold_pages"] == 2
    assert before[0]["total_gold_pages"] == after[0]["total_gold_pages"] == 2
    assert before[1]["gold_available_fraction"] is None


def test_tutor_outcomes_distinguish_omitted_claims_wrong_answers_and_false_abstention():
    gold = [{"query_id": "q", "chapter_id": "k", "answerability": "answerable"},
            {"query_id": "u", "chapter_id": "k", "answerability": "unanswerable"}]
    reviewed = {"review_method": "independent_human", "reviewers": ["alice", "bob"],
                "available_evidence_ids": ["p1"], "response_latency_ms": 50, "run_config_sha256": "a" * 64}
    claim = {"claim_id": "c1", "support_status": "supported", "is_factual": True, "essential": True,
             "gold_evidence_ids": ["p1"], "cited_evidence_ids": ["p1"]}
    answer = reviewed | {"query_id": "q", "answerability": "answerable", "answer_status": "answered",
                         "scientifically_correct": True, "expected_essential_claim_ids": ["c1", "c2"],
                         "claims": [claim]}
    abstain = answer | {"answer_status": "abstained", "claims": [], "scientifically_correct": None}
    boundary = abstain | {"query_id": "u", "answerability": "unanswerable", "expected_essential_claim_ids": []}
    inappropriate = boundary | {"answer_status": "answered", "scientifically_correct": False}
    outcomes = [
        abstain | {"variant": "approved"}, boundary | {"variant": "approved"},
        answer | {"variant": "staged"}, inappropriate | {"variant": "staged"},
    ]
    results = paired_outcomes(gold, outcomes)
    assert results["approved"]["summary"]["false_abstention"] == {"n": 1, "value": 1}
    assert results["staged"]["summary"]["reference_essential_claim_coverage"] == {"n": 1, "value": .5}
    assert results["staged"]["summary"]["incorrect_answer_rate"] == {"n": 2, "value": .5}
    assert results["staged"]["summary"]["inappropriate_answer"] == {"n": 1, "value": 1}
    with pytest.raises(ValueError, match="every validation question"):
        paired_outcomes(gold, outcomes[:-1])
    with pytest.raises(ValueError, match="same essential-claim"):
        paired_outcomes(gold, outcomes[:2] + [outcomes[2] | {"expected_essential_claim_ids": ["c1"]}, outcomes[3]])
    with pytest.raises(ValueError, match="pinned generation"):
        paired_outcomes(gold, outcomes[:-1] + [outcomes[-1] | {"run_config_sha256": "b" * 64}])


def test_training_audit_rejects_positive_page_or_text_alias_within_question_family():
    rows = [{"query_id": "q1", "question_family": "rate law", "hard_negative_page_ids": [],
             "judgments": [{"page_id": "p", "label": "partial"}]},
            {"query_id": "q2", "question_family": "Rate Law", "hard_negative_page_ids": ["n"],
             "judgments": [{"page_id": "n", "label": "irrelevant"}]}]
    with pytest.raises(ValueError, match="duplicates positive evidence"):
        audit_negative_conflicts(rows, {"p": "rate   proportional", "n": " rate proportional "})
    audit_negative_conflicts(rows, {"p": "Co", "n": "CO"})


def test_routing_margin_is_an_ordering_signal_for_ties_and_agreement():
    assert margin_signal(["a", "b"], ["b", "a"], ["a", "b"]) == 0
    assert margin_signal(["a", "b"], ["a", "b"], ["a", "b"]) > 0
