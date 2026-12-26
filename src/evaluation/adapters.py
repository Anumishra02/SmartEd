"""Adapters that capture the ranking actually produced by SmartEd."""
from __future__ import annotations

from typing import Any, Callable


class SavedRankingAdapter:
    """Replay ranked page IDs from a historical hybrid_rrf_v1 JSON report."""
    def __init__(self, report: dict[str, Any], configuration: str):
        try:
            config = report["configurations"][configuration]
        except KeyError as exc:
            raise ValueError(f"unknown saved configuration: {configuration}") from exc
        self.configuration = configuration
        self._rankings: dict[str, list[str]] = {}
        for row in config.get("per_query_results", []):
            query_id = row.get("query_id")
            if not isinstance(query_id, str) or query_id in self._rankings:
                raise ValueError("saved report has missing or duplicate query IDs")
            ranked = row.get("ranked_pages")
            if not isinstance(ranked, list):
                raise ValueError(f"saved report has no ranked_pages for {query_id}")
            self._rankings[query_id] = [item["page_id"] for item in ranked]

    def rank(self, query: dict[str, Any]) -> list[str]:
        try:
            return list(self._rankings[query["query_id"]])
        except KeyError as exc:
            raise ValueError(f"query {query.get('query_id')} is absent from saved rankings") from exc


class ApplicationRetrievalAdapter:
    """Call the same retrieve(query, subject, grade) contract used by the app."""
    def __init__(self, retrieval_service: Any):
        self.retrieval_service = retrieval_service

    def rank(self, query: dict[str, Any]) -> list[str]:
        rows = self.retrieval_service.retrieve(
            query["query"], subject=query["subject"], grade=query["grade"]
        )
        if rows is None:
            raise ValueError("application retrieval returned None instead of a ranking")
        page_ids = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("page_id"), str):
                raise ValueError("application retrieval returned a row without page_id")
            page_ids.append(row["page_id"])
        return page_ids


def evaluate_dataset(queries: list[dict[str, Any]], adapter: Any,
                     cutoffs: tuple[int, ...] = (5, 10)) -> list[dict[str, Any]]:
    """Run an adapter and retain per-query ranking plus shared metrics."""
    from .metrics import evaluate_ranking

    output = []
    for query in queries:
        ranked = adapter.rank(query)
        result = evaluate_ranking(ranked, query["judgments"], cutoffs=cutoffs)
        output.append({
            "query_id": query["query_id"],
            "grade": query["grade"],
            "subject": query["subject"],
            "chapter_group": query["chapter_group"],
            "split": query["split"],
            "answerability": query["answerability"],
            **result,
        })
    return output
