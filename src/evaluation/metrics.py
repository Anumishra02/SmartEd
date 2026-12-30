"""Single source of truth for page-level retrieval metrics."""
from __future__ import annotations

import math
from collections import defaultdict
from statistics import mean
from typing import Any, Iterable
from .contracts import LABELS

LABEL_GAIN = {"direct": 2.0, "partial": 1.0, "irrelevant": 0.0}


def deduplicate_ranking(ranked_ids: Iterable[str]) -> list[str]:
    """Preserve first occurrence; a page can contribute at most once."""
    output: list[str] = []
    seen: set[str] = set()
    for page_id in ranked_ids:
        if not isinstance(page_id, str) or not page_id:
            raise ValueError("ranked page IDs must be non-empty strings")
        if page_id not in seen:
            seen.add(page_id)
            output.append(page_id)
    return output


def _dcg(gains: list[float]) -> float:
    return sum(gain / math.log2(rank + 2)
               for rank, gain in enumerate(gains))


def evaluate_ranking(ranked_ids: Iterable[str], judgments: list[dict[str, Any]],
                     cutoffs: tuple[int, ...] = (5, 10)) -> dict[str, Any]:
    """Evaluate a ranking against adjudicated page labels.

    Precision@k uses k as its denominator (short result lists are penalized).
    Recall/MRR use direct + partial pages as relevant. nDCG uses gains 2/1/0.
    Unjudged retrieved pages are reported separately, never silently treated as
    irrelevant. Ranking is deduplicated before all calculations.
    """
    if not cutoffs or any(not isinstance(k, int) or k < 1 for k in cutoffs):
        raise ValueError("cutoffs must contain positive integers")
    ranking = deduplicate_ranking(ranked_ids)
    labels: dict[str, str] = {}
    for item in judgments:
        page_id, label = item.get("page_id"), item.get("label")
        if not isinstance(page_id, str) or not page_id:
            raise ValueError("judgments require non-empty page IDs")
        if page_id in labels:
            raise ValueError(f"duplicate judgment for page {page_id}")
        if label not in LABELS:
            raise ValueError(f"unsupported judgment label: {label}")
        labels[page_id] = label

    relevant = {pid for pid, label in labels.items() if label in {"direct", "partial"}}
    abstention = {pid for pid, label in labels.items() if label == "abstention_support"}
    retrieved_relevant_ranks = [i + 1 for i, pid in enumerate(ranking) if pid in relevant]
    judged_retrieved = sum(pid in labels and labels[pid] != "unjudged" for pid in ranking)
    unjudged_retrieved = sum(pid not in labels or labels[pid] == "unjudged" for pid in ranking)
    result: dict[str, Any] = {
        "returned_count": len(ranking),
        "relevant_count": len(relevant),
        "judged_retrieved_count": judged_retrieved,
        "unjudged_retrieved_count": unjudged_retrieved,
        "judged_coverage": judged_retrieved / len(ranking) if ranking else 0.0,
        "has_relevance_judgments": bool(relevant),
        "metrics": {},
        "ranked_page_ids": ranking,
        "relevant_ranks": retrieved_relevant_ranks,
        "abstention_support_count": len(abstention),
    }
    for k in cutoffs:
        prefix = ranking[:k]
        gains = [LABEL_GAIN.get(labels.get(pid), 0.0) for pid in prefix]
        ideal = sorted((LABEL_GAIN[label] for label in labels.values()
                        if label in LABEL_GAIN), reverse=True)[:k]
        dcg = _dcg(gains)
        idcg = _dcg(ideal)
        result["metrics"][f"precision_at_{k}"] = sum(pid in relevant for pid in prefix) / k
        result["metrics"][f"abstention_support_recall_at_{k}"] = (
            sum(pid in abstention for pid in prefix) / len(abstention) if abstention else None
        )
        result["metrics"][f"recall_at_{k}"] = (
            sum(pid in relevant for pid in prefix) / len(relevant) if relevant else None
        )
        result["metrics"][f"ndcg_at_{k}"] = dcg / idcg if idcg else None
        first = next((rank for rank in retrieved_relevant_ranks if rank <= k), None)
        result["metrics"][f"mrr_at_{k}"] = 1.0 / first if first else 0.0 if relevant else None
    result["metrics"]["mrr"] = 1.0 / retrieved_relevant_ranks[0] if retrieved_relevant_ranks else (
        0.0 if relevant else None
    )
    return result


def aggregate_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Macro-average defined per-query metrics; expose each denominator."""
    metric_names = sorted({name for row in rows for name in row["metrics"]})
    summary: dict[str, Any] = {"query_count": len(rows), "metrics": {}}
    for name in metric_names:
        values = [row["metrics"][name] for row in rows if row["metrics"].get(name) is not None]
        summary["metrics"][name] = {
            "value": mean(values) if values else None,
            "n": len(values),
            "undefined": len(rows) - len(values),
        }
    summary["queries_with_relevance"] = sum(bool(row["has_relevance_judgments"]) for row in rows)
    summary["queries_without_relevance"] = len(rows) - summary["queries_with_relevance"]
    return summary



def aggregate_by(rows: list[dict[str, Any]], fields: tuple[str, ...]) -> dict[str, Any]:
    """Return macro metric summaries grouped by explicit query metadata."""
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        key = tuple(row.get(field) for field in fields)
        grouped[key].append(row)
    output = {}
    for key, group_rows in sorted(grouped.items(), key=lambda item: tuple(str(x) for x in item[0])):
        label = "|".join(f"{field}={value}" for field, value in zip(fields, key))
        output[label] = aggregate_metrics(group_rows)
    return output
