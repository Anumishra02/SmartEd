"""Simple evaluation utilities. Not a semantic equivalence judge."""
from collections import defaultdict
from .schema import Region


def strict_recall(gold_ids: list[str], correct_gold_ids: list[str]) -> float:
    gold = set(gold_ids)
    if not gold:
        raise ValueError("No gold items")
    return len(gold.intersection(correct_gold_ids)) / len(gold)


def report_by_type(gold: list[Region], correct_ids: list[str]) -> dict[str, dict]:
    grouped = defaultdict(list)
    for g in gold:
        grouped[g.type.value].append(g.id)
    return {kind: {"correct": len(set(ids) & set(correct_ids)), "total": len(ids),
                   "recall": strict_recall(ids, correct_ids)} for kind, ids in grouped.items()}
