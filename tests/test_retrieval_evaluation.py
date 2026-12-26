import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evaluation.adapters import ApplicationRetrievalAdapter, SavedRankingAdapter
from evaluation.contracts import validate_dataset
from evaluation.metrics import aggregate_metrics, deduplicate_ranking, evaluate_ranking


P1 = "1" * 64
P2 = "2" * 64
P3 = "3" * 64
P4 = "4" * 64


def judgment(page_id, label="direct"):
    return {"page_id": page_id, "label": label, "reviewers": ["reviewer-1"]}


def query(**overrides):
    row = {
        "query_id": "q-1", "query": "Explain a sample concept", "grade": 11,
        "subject": "Physics", "chapter_group": "physics-kinematics",
        "question_family": "conceptual-explanation", "split": "development",
        "answerability": "answerable", "adjudication_state": "single_review",
        "corpus_snapshot": "fixture-corpus-v1", "judgments": [judgment(P1), judgment(P2, "partial")],
    }
    row.update(overrides)
    return row


def test_deduplicate_ranking_preserves_first_seen_order():
    assert deduplicate_ranking([P2, P1, P2, P3]) == [P2, P1, P3]


def test_shared_metrics_grade_relevance_and_use_fixed_precision_denominator():
    result = evaluate_ranking([P3, P1, P2], [judgment(P1), judgment(P2, "partial")], (2, 5))
    assert result["metrics"]["recall_at_2"] == 0.5
    assert result["metrics"]["precision_at_2"] == 0.5
    assert result["metrics"]["mrr"] == 0.5
    assert result["metrics"]["ndcg_at_2"] is not None


def test_unjudged_results_are_reported_not_silently_counted_as_irrelevant():
    result = evaluate_ranking([P4, P1], [judgment(P1)], (5,))
    assert result["unjudged_retrieved_count"] == 1
    assert result["judged_coverage"] == 0.5


def test_duplicate_judgments_are_rejected():
    with pytest.raises(ValueError, match="duplicate judgment"):
        evaluate_ranking([P1], [judgment(P1), judgment(P1)], (5,))


def test_empty_ranking_and_unanswerable_query_have_defined_denominators():
    result = evaluate_ranking([], [], (5,))
    assert result["returned_count"] == 0
    assert result["metrics"]["recall_at_5"] is None
    assert result["metrics"]["precision_at_5"] == 0.0
    assert result["metrics"]["mrr"] is None


def test_macro_aggregation_exposes_metric_denominators():
    rows = [
        evaluate_ranking([P1], [judgment(P1)], (5,)),
        evaluate_ranking([], [], (5,)),
    ]
    summary = aggregate_metrics(rows)
    assert summary["query_count"] == 2
    assert summary["metrics"]["recall_at_5"]["n"] == 1
    assert summary["metrics"]["recall_at_5"]["undefined"] == 1


def test_dataset_rejects_chapter_group_leakage_across_splits():
    first = query()
    second = query(query_id="q-2", split="test")
    with pytest.raises(ValueError, match="leaks across splits"):
        validate_dataset([first, second])


def test_dataset_requires_reviewer_provenance_for_human_adjudicated_labels():
    row = query(judgments=[{"page_id": P1, "label": "direct", "reviewers": []}])
    with pytest.raises(ValueError, match="requires reviewer provenance"):
        validate_dataset([row])


def test_silver_labels_can_be_imported_without_fabricating_reviewers():
    row = query(adjudication_state="silver", judgments=[{"page_id": P1, "label": "direct", "reviewers": []}])
    validate_dataset([row])


def test_silver_labels_cannot_claim_human_reviewers():
    row = query(adjudication_state="silver")
    with pytest.raises(ValueError, match="must not claim human reviewers"):
        validate_dataset([row])


def test_application_adapter_rejects_unattainable_metric_cutoff():
    class FakeService:
        def retrieve(self, *args, **kwargs):
            return [{"page_id": P1}]
    adapter = ApplicationRetrievalAdapter(FakeService(), max_results=8)
    with pytest.raises(ValueError, match="exceeds adapter result limit"):
        from evaluation.adapters import evaluate_dataset
        evaluate_dataset([query()], adapter, cutoffs=(5, 10))


def test_saved_ranking_adapter_replays_exact_order():
    report = {"configurations": {"cfg": {"per_query_results": [
        {"query_id": "q-1", "ranked_pages": [{"page_id": P2}, {"page_id": P1}]}
    ]}}}
    adapter = SavedRankingAdapter(report, "cfg")
    assert adapter.rank(query()) == [P2, P1]


def test_application_adapter_calls_real_retrieval_contract_with_scope():
    class FakeService:
        def retrieve(self, query_text, *, subject=None, grade=None):
            assert query_text == "Explain a sample concept"
            assert subject == "Physics" and grade == 11
            return [{"page_id": P2}, {"page_id": P1}]
    adapter = ApplicationRetrievalAdapter(FakeService())
    assert adapter.rank(query()) == [P2, P1]


def test_application_adapter_rejects_malformed_results():
    class FakeService:
        def retrieve(self, *args, **kwargs):
            return [{"text": "missing page ID"}]
    with pytest.raises(ValueError, match="without page_id"):
        ApplicationRetrievalAdapter(FakeService()).rank(query())
