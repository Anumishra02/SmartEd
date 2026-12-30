"""Human-adjudicated RAG answer and claim-to-evidence evaluation."""
from __future__ import annotations

from statistics import mean
from typing import Any

SUPPORT_STATES = {"supported", "contradicted", "unsupported", "not_checkable"}
ANSWERABILITY = {"answerable", "unanswerable", "out_of_scope"}
ANSWER_STATUSES = {"answered", "abstained"}


def evaluate_rag_answer(record: dict[str, Any]) -> dict[str, Any]:
    """Score one answer using human claim labels and evidence-link judgments.

    A factual claim is supported only when a reviewer labels it supported.
    Citation precision/recall compare generated evidence links with reviewer-
    adjudicated gold evidence links. Claims marked not_checkable are excluded
    from claim-support denominators but remain visible in the report.
    """
    required = {"query_id", "answerability", "answer_status", "claims"}
    missing = required - record.keys()
    if missing:
        raise ValueError(f"RAG record missing fields: {', '.join(sorted(missing))}")
    if record["answerability"] not in ANSWERABILITY:
        raise ValueError("unsupported answerability value")
    if record["answer_status"] not in ANSWER_STATUSES:
        raise ValueError("unsupported answer_status value")
    if not isinstance(record["claims"], list):
        raise ValueError("claims must be a list")

    claim_ids: set[str] = set()
    factual: list[dict[str, Any]] = []
    all_gold_links: set[tuple[str, str]] = set()
    all_cited_links: set[tuple[str, str]] = set()
    essential_count = 0
    essential_supported = 0
    not_checkable = 0

    for claim in record["claims"]:
        if not isinstance(claim, dict):
            raise ValueError("claim must be an object")
        claim_id = claim.get("claim_id")
        if not isinstance(claim_id, str) or not claim_id or claim_id in claim_ids:
            raise ValueError("claim_id must be unique and non-empty")
        claim_ids.add(claim_id)
        if not isinstance(claim.get("is_factual"), bool) or not isinstance(claim.get("essential"), bool):
            raise ValueError(f"claim {claim_id} requires boolean factual and essential flags")
        status = claim.get("support_status")
        if status not in SUPPORT_STATES:
            raise ValueError(f"claim {claim_id} has invalid support_status")
        gold = claim.get("gold_evidence_ids", [])
        cited = claim.get("cited_evidence_ids", [])
        if (not isinstance(gold, list) or not isinstance(cited, list)
                or any(not isinstance(x, str) or not x for x in gold + cited)):
            raise ValueError(f"claim {claim_id} evidence IDs must be arrays of non-empty strings")
        if len(gold) != len(set(gold)) or len(cited) != len(set(cited)):
            raise ValueError(f"claim {claim_id} contains duplicate evidence IDs")
        if not claim["is_factual"]:
            continue
        if status == "not_checkable":
            not_checkable += 1
            continue
        factual.append(claim)
        all_gold_links.update((claim_id, evidence_id) for evidence_id in gold)
        all_cited_links.update((claim_id, evidence_id) for evidence_id in cited)
        if claim["essential"]:
            essential_count += 1
            if status == "supported":
                essential_supported += 1
        if status == "supported" and not gold:
            raise ValueError(f"supported factual claim {claim_id} requires gold evidence")

    supported = sum(claim["support_status"] == "supported" for claim in factual)
    unsupported = sum(claim["support_status"] in {"unsupported", "contradicted"} for claim in factual)
    true_links = len(all_gold_links & all_cited_links)
    citation_precision = true_links / len(all_cited_links) if all_cited_links else None
    citation_recall = true_links / len(all_gold_links) if all_gold_links else None
    should_answer = record["answerability"] == "answerable"
    did_answer = record["answer_status"] == "answered"

    return {
        "query_id": record["query_id"],
        "answerability": record["answerability"],
        "answer_status": record["answer_status"],
        "factual_claim_count": len(factual),
        "unsupported_claim_count": unsupported,
        "not_checkable_claim_count": not_checkable,
        "essential_claim_count": essential_count,
        "gold_evidence_link_count": len(all_gold_links),
        "cited_evidence_link_count": len(all_cited_links),
        "correct_evidence_link_count": true_links,
        "metrics": {
            "supported_claim_rate": supported / len(factual) if factual else None,
            "unsupported_claim_rate": unsupported / len(factual) if factual else None,
            "essential_claim_coverage": essential_supported / essential_count if essential_count else None,
            "citation_precision": citation_precision,
            "citation_recall": citation_recall,
            "answerability_decision_accuracy": float(should_answer == did_answer),
        },
    }


def aggregate_rag_evaluations(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Macro-average defined per-answer metrics and expose denominators."""
    names = sorted({name for row in rows for name in row["metrics"]})
    summary: dict[str, Any] = {"answer_count": len(rows), "metrics": {}}
    for name in names:
        values = [row["metrics"][name] for row in rows if row["metrics"].get(name) is not None]
        summary["metrics"][name] = {
            "value": mean(values) if values else None,
            "n": len(values),
            "undefined": len(rows) - len(values),
        }
    summary["total_factual_claims"] = sum(row["factual_claim_count"] for row in rows)
    summary["total_not_checkable_claims"] = sum(row["not_checkable_claim_count"] for row in rows)
    summary["total_gold_evidence_links"] = sum(row["gold_evidence_link_count"] for row in rows)
    summary["total_cited_evidence_links"] = sum(row["cited_evidence_link_count"] for row in rows)
    return summary
