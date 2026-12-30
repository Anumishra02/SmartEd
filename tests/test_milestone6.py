import pytest

from evaluation.m6_review import decisions, make_packet, recall_envelope
from evaluation.m6_tutor import score_reviews
from evaluation.silver_development import METHOD


def test_blinded_pool_omits_prior_judgments_ranks_and_model_names():
    queries = [{"query_id": "q", "question_family": "family", "query": "Question", "grade": 11,
                "subject": "Physics", "difficulty": "medium", "expected_answer": "prior answer"}]
    pooled = {"q": {"candidates": [
        {"page_id": "a", "label": "direct", "ranks": {"bm25": 4, "hybrid": 2}},
        {"page_id": "b", "label": "unjudged", "ranks": {"bm25": 6}},
    ]}}
    sources = {page: {"grade": 11, "subject": "Physics"} for page in ("a", "b")}
    packet = make_packet(queries, pooled, [{"query_id": "q", "depth": 5}], sources)
    assert len(packet[0]["candidates"]) == 1
    candidate = packet[0]["candidates"][0]
    assert candidate.keys() == {"candidate_id", "page_id", "subject", "grade"}
    assert "expected_answer" not in packet[0]
    answer = [{"query_id": "q", "reference_answer": "answer", "verification": "source locator",
               "status": "verified", "annotation_method": METHOD}]
    with pytest.raises(ValueError, match="decision for every candidate"):
        decisions(packet, answer, [])
    judgment = [{"candidate_id": candidate["candidate_id"], "label": "unjudged",
                 "reason": "ambiguous formula", "locator": "figure", "annotation_method": METHOD}]
    assert decisions(packet, answer, judgment) == {"q": {"a": "unjudged"}}


def test_recall_envelope_accounts_for_unknown_items_on_each_side_of_cutoff():
    ranking = ["known", "unknown_inside", "negative"]
    judgments = {"known": "direct", "outside_positive": "partial", "negative": "irrelevant"}
    universe = {"known", "unknown_inside", "unknown_outside", "negative"}
    assert recall_envelope(ranking, judgments, universe, 2) == pytest.approx([1 / 3, 2 / 3])
    assert recall_envelope(ranking, {"known": "abstention_support"}, universe, 2) is None


def test_offline_or_incomplete_tutor_results_cannot_be_scored_as_live():
    with pytest.raises(ValueError, match="authorized live"):
        score_reviews({"mode": "offline"}, [], {})
    with pytest.raises(ValueError, match="every scorable"):
        score_reviews({"mode": "live", "cases": [{"query_id": "q", "status": "provider_error"}]}, [], {})
