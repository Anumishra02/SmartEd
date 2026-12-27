import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evaluation.rag_metrics import aggregate_rag_evaluations, evaluate_rag_answer


def claim(claim_id, status="supported", *, essential=True, gold=None, cited=None):
    return {
        "claim_id": claim_id,
        "is_factual": True,
        "essential": essential,
        "support_status": status,
        "gold_evidence_ids": gold if gold is not None else ["page-a"],
        "cited_evidence_ids": cited if cited is not None else ["page-a"],
    }


def answer(**overrides):
    record = {
        "query_id": "rag-1",
        "answerability": "answerable",
        "answer_status": "answered",
        "claims": [claim("c1"), claim("c2", "unsupported", essential=False)],
    }
    record.update(overrides)
    return record


def test_claim_support_and_citation_metrics():
    result = evaluate_rag_answer(answer())
    assert result["metrics"]["supported_claim_rate"] == 0.5
    assert result["metrics"]["unsupported_claim_rate"] == 0.5
    assert result["metrics"]["essential_claim_coverage"] == 1.0
    assert result["metrics"]["citation_precision"] == 1.0
    assert result["metrics"]["citation_recall"] == 1.0


def test_wrong_citation_is_not_counted_as_supporting_evidence():
    result = evaluate_rag_answer(answer(claims=[
        claim("c1", gold=["page-a"], cited=["page-b"])
    ]))
    assert result["metrics"]["citation_precision"] == 0.0
    assert result["metrics"]["citation_recall"] == 0.0


def test_correct_abstention_for_unanswerable_question():
    result = evaluate_rag_answer(answer(
        answerability="unanswerable", answer_status="abstained", claims=[]
    ))
    assert result["metrics"]["answerability_decision_accuracy"] == 1.0
    assert result["metrics"]["supported_claim_rate"] is None


def test_abstaining_on_answerable_question_is_a_decision_error():
    result = evaluate_rag_answer(answer(answer_status="abstained", claims=[]))
    assert result["metrics"]["answerability_decision_accuracy"] == 0.0


def test_not_checkable_claims_are_reported_but_excluded_from_support_denominator():
    result = evaluate_rag_answer(answer(claims=[
        claim("c1", "not_checkable", gold=[], cited=[])
    ]))
    assert result["not_checkable_claim_count"] == 1
    assert result["factual_claim_count"] == 0
    assert result["metrics"]["supported_claim_rate"] is None


def test_duplicate_claim_ids_and_duplicate_evidence_links_are_rejected():
    with pytest.raises(ValueError, match="claim_id must be unique"):
        evaluate_rag_answer(answer(claims=[claim("same"), claim("same")]))
    with pytest.raises(ValueError, match="duplicate evidence IDs"):
        evaluate_rag_answer(answer(claims=[claim("c1", gold=["page-a", "page-a"])]))


def test_supported_claim_requires_gold_evidence():
    with pytest.raises(ValueError, match="requires gold evidence"):
        evaluate_rag_answer(answer(claims=[claim("c1", gold=[])]))


def test_aggregate_exposes_denominators_for_undefined_metrics():
    rows = [
        evaluate_rag_answer(answer()),
        evaluate_rag_answer(answer(query_id="rag-2", answerability="unanswerable",
                                   answer_status="abstained", claims=[])),
    ]
    summary = aggregate_rag_evaluations(rows)
    assert summary["answer_count"] == 2
    assert summary["metrics"]["supported_claim_rate"]["n"] == 1
    assert summary["metrics"]["supported_claim_rate"]["undefined"] == 1
