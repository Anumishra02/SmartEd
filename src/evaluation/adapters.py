"""Adapters that capture the ranking actually produced by SmartEd."""
from __future__ import annotations

from time import perf_counter
from typing import Any


class SavedRankingAdapter:
    """Replay ranked page IDs from a historical hybrid_rrf_v1 JSON report."""

    def __init__(self, report: dict[str, Any], configuration: str):
        try:
            config = report["configurations"][configuration]
        except KeyError as exc:
            raise ValueError(
                f"unknown saved configuration: {configuration}"
            ) from exc

        self.configuration = configuration
        self.max_results = 0
        self._rankings: dict[str, list[str]] = {}

        for row in config.get("per_query_results", []):
            query_id = row.get("query_id")

            if not isinstance(query_id, str) or query_id in self._rankings:
                raise ValueError(
                    "saved report has missing or duplicate query IDs"
                )

            ranked = row.get("ranked_pages")

            if not isinstance(ranked, list):
                raise ValueError(
                    f"saved report has no ranked_pages for {query_id}"
                )

            self._rankings[query_id] = [
                item["page_id"] for item in ranked
            ]

            self.max_results = max(
                self.max_results,
                len(self._rankings[query_id])
            )

    @property
    def query_ids(self) -> set[str]:
        """Return query IDs available in the historical ranking."""
        return set(self._rankings)

    def rank(self, query: dict[str, Any]) -> list[str]:
        try:
            return list(self._rankings[query["query_id"]])
        except KeyError as exc:
            raise ValueError(
                f"query {query.get('query_id')} is absent from saved rankings"
            ) from exc


class ApplicationRetrievalAdapter:
    """Call the same retrieve(query, subject, grade) contract used by the app."""

    def __init__(self, retrieval_service: Any, *, max_results: int = 8):
        if max_results < 1:
            raise ValueError("max_results must be positive")

        self.retrieval_service = retrieval_service
        self.max_results = max_results
        self.last_trace: dict[str, Any] = {}

    def rank(self, query: dict[str, Any]) -> list[str]:
        rows = self.retrieval_service.retrieve(
            query["query"],
            subject=query["subject"],
            grade=query["grade"]
        )

        if rows is None:
            raise ValueError(
                "application retrieval returned None instead of a ranking"
            )

        trace = getattr(self.retrieval_service, "last_trace", None)

        self.last_trace = (
            dict(trace)
            if isinstance(trace, dict)
            else {
                "mode": "unknown",
                "fallback_reason": None
            }
        )

        if len(rows) > self.max_results:
            raise ValueError(
                "application retrieval exceeded its declared result limit"
            )

        page_ids = []

        for row in rows:
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("page_id"), str)
            ):
                raise ValueError(
                    "application retrieval returned a row without page_id"
                )

            page_ids.append(row["page_id"])

        return page_ids


def evaluate_dataset(
    queries: list[dict[str, Any]],
    adapter: Any,
    cutoffs: tuple[int, ...] = (5, 10)
) -> list[dict[str, Any]]:
    """Run an adapter and retain per-query ranking plus shared metrics."""

    from .metrics import evaluate_ranking

    if (
        hasattr(adapter, "max_results")
        and any(k > adapter.max_results for k in cutoffs)
    ):
        raise ValueError(
            f"requested cutoff exceeds adapter result limit "
            f"({adapter.max_results}); "
            "use an attainable cutoff or a retrieval adapter "
            "configured for a larger result set"
        )

    output = []

    for query in queries:
        start = perf_counter()

        ranked = adapter.rank(query)

        latency_ms = (perf_counter() - start) * 1000

        result = evaluate_ranking(
            ranked,
            query["judgments"],
            cutoffs=cutoffs
        )

        output.append({
            "query_id": query["query_id"],
            "grade": query["grade"],
            "subject": query["subject"],
            "chapter_group": query["chapter_group"],
            "question_family": query["question_family"],
            "corpus_snapshot": query["corpus_snapshot"],
            "adjudication_state": query["adjudication_state"],
            "split": query["split"],
            "answerability": query["answerability"],
            **result,
            "retrieval_trace": dict(
                getattr(adapter, "last_trace", {})
            ),
            "adapter_latency_ms": latency_ms,
        })

    return output
