"""Pool measured candidates without promoting missing judgments to negatives."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from corpus.audit import RESEARCH_DIR
from .contracts import sha256_file
from .m5_retrieval import evaluation_rows, paired_interval
from .pcm_bench import private_path
from .silver_development import METHOD, verified_rows


def pool_candidates(rows, arms):
    rankings = {name: {item["query_id"]: item for item in items} for name, items in arms.items()}
    expected = {row["query_id"] for row in rows}
    if any(set(rankings[name]) != expected or len(items) != len(expected) for name, items in arms.items()):
        raise ValueError("Measured rankings must cover the evaluation queries exactly once")
    result = []
    for row in rows:
        query_id = row["query_id"]
        known = {item["page_id"]: item["label"] for item in row["judgments"]}
        candidates = {}
        for name, by_query in rankings.items():
            for rank, page in enumerate(by_query[query_id]["ranked_page_ids"], 1):
                candidates.setdefault(page, {})[name] = rank
        result.append({"query_id": query_id, "subject": row["subject"], "question_family": row["question_family"],
                       "candidates": [{"page_id": page, "label": known.get(page, "unjudged"), "ranks": ranks}
                                      for page, ranks in candidates.items()]})
    return result


def rerank_audit(baseline, reranked, depth):
    outcomes = []
    for before, after in zip(baseline, reranked, strict=True):
        if before["query_id"] != after["query_id"]:
            raise ValueError("Reranking comparison requires identical query order")
        if before["answerability"] != "answerable":
            continue
        ranks = before["relevant_ranks"]
        delta = after["metrics"]["ndcg_at_5"] - before["metrics"]["ndcg_at_5"]
        outcomes.append({
            "query_id": before["query_id"], "subject": before["subject"],
            "known_evidence_in_candidate_prefix": any(rank <= depth for rank in ranks),
            "before_relevant_ranks": ranks, "after_relevant_ranks": after["relevant_ranks"],
            "ndcg_at_5_delta": delta,
        })
    return {"paired_ndcg": paired_interval(baseline, reranked), "per_question": outcomes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "retrieval", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        dataset = private_path(args.dataset)
        research = RESEARCH_DIR.resolve()
        retrieval, output = args.retrieval.resolve(), args.output.resolve()
        if not all(path.is_relative_to(research) for path in (retrieval, output)):
            raise ValueError("Use private retrieval and pool paths")
        receipt, rows = verified_rows(dataset)
        measured = json.loads(retrieval.read_text(encoding="utf-8"))
        if (measured["dataset_sha256"] != sha256_file(dataset)
                or measured["page_map_sha256"] != receipt["staged_map_sha256"]):
            raise ValueError("Measured rankings have different inputs")
        arms = {name: arm["per_query"] for name, arm in measured["arms"].items()}
        pooled = pool_candidates(evaluation_rows(rows), arms)
        payload = {
            "retrieval_sha256": sha256_file(retrieval), "annotation_method": METHOD,
            "query_page_pairs_by_label": Counter(c["label"] for item in pooled for c in item["candidates"]),
            "questions": pooled,
            "reranking": {depth: rerank_audit(arms["bm25-minilm-rrf"], arms[f"minilm-rrf-int8-{depth}"], depth)
                          for depth in (5, 10)},
        }
        with output.open("x", encoding="utf-8") as file:
            json.dump(payload, file, indent=2, allow_nan=False)
        print(output)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
