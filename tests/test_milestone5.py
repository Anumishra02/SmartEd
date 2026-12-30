import pytest

from evaluation.m5_pool import pool_candidates, rerank_audit
from evaluation.m5_retrieval import evaluation_rows, paired_interval
from evaluation.scientific_verify import verify_structure
from evaluation.weak_pilot import supervision_gate


def outcome(query, chapter, ndcg, ranks):
    return {"query_id": query, "chapter_id": chapter, "subject": "Physics",
            "answerability": "answerable", "metrics": {"ndcg_at_5": ndcg},
            "relevant_ranks": ranks, "ranked_page_ids": ["known", "unseen"]}


def test_pool_keeps_unseen_candidates_unjudged_and_limits_to_evaluation():
    rows = [{"query_id": "train", "development_partition": "weak_train"},
            {"query_id": "dev", "development_partition": "development_eval",
             "subject": "Physics", "question_family": "test",
             "judgments": [{"page_id": "known", "label": "direct"}]}]
    results = [outcome("dev", "chapter", 1, [1])]
    pool = pool_candidates(evaluation_rows(rows), {"a": results, "b": results})
    assert pool[0]["candidates"] == [
        {"page_id": "known", "label": "direct", "ranks": {"a": 1, "b": 1}},
        {"page_id": "unseen", "label": "unjudged", "ranks": {"a": 2, "b": 2}},
    ]
    with pytest.raises(ValueError, match="exactly once"):
        pool_candidates(evaluation_rows(rows), {"a": results * 2})


def test_paired_chapter_bootstrap_and_reranker_candidate_ceiling():
    before = [outcome("q1", "a", 1, [1]), outcome("q2", "a", 0, [9]), outcome("q3", "b", 0, [])]
    after = [outcome("q1", "a", .5, [3]), before[1], before[2]]
    estimate = paired_interval(before, after, iterations=30)
    assert estimate == paired_interval(before, after, iterations=30)
    assert estimate["chapter_clusters"] == 2
    assert estimate["mean_delta"] == pytest.approx(-1 / 6)
    comparison = rerank_audit(before, after, 5)["per_question"]
    assert comparison[0]["ndcg_at_5_delta"] == -.5
    assert not comparison[1]["known_evidence_in_candidate_prefix"]
    with pytest.raises(ValueError, match="query orders"):
        paired_interval(before, list(reversed(after)))


def test_weak_readiness_counts_only_verified_training_questions():
    rows = [{"query_id": f"M5-{index}", "question_family": f"family-{index % 12}",
             "chapter_id": f"chapter-{index % 6}",
             "subject": ("Chemistry", "Physics", "Mathematics")[index % 3]}
            for index in range(36)]
    triplets = [{"query_id": row["query_id"]} for row in rows]
    groups = {"weak_train": rows, "development_eval": [{"query_id": "held-out"}]}
    assert supervision_gate(groups, triplets)["verified_training_queries"] == 36
    with pytest.raises(ValueError, match="36 verified questions"):
        supervision_gate(groups, triplets[:-1])
    with pytest.raises(ValueError, match="outside the training split"):
        supervision_gate(groups, triplets + [{"query_id": "held-out"}])


def test_structure_checker_rejects_unstructured_input():
    assert verify_structure("a molecule in the diagram", "CC")["status"] == "inconclusive"


def test_structure_checker_distinguishes_protonation():
    pytest.importorskip("rdkit")
    assert verify_structure("Nc1ccccc1", "c1ccccc1N")["status"] == "match"
    assert verify_structure("c1ccccc1[NH3+]", "Nc1ccccc1")["status"] == "mismatch"
