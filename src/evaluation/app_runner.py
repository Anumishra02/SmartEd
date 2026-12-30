"""Run the actual SmartEd retrieval service against a protected local dataset."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from math import ceil
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]

from api.curriculum import Curriculum
from api.main import Retrieval
from .adapters import (
    ApplicationRetrievalAdapter,
    SavedRankingAdapter,
    evaluate_dataset,
)
from .contracts import load_jsonl, validate_dataset, sha256_file
from .metrics import aggregate_metrics, aggregate_by
from .runner import _write_json


def compare_rankings(saved_results, results):
    saved_by_id = {row["query_id"]: row for row in saved_results}
    changed = []
    overlaps = []

    for row in results:
        qid = row["query_id"]

        if qid not in saved_by_id:
            continue

        saved = saved_by_id[qid]
        before = saved["ranked_page_ids"][:5]
        after = row["ranked_page_ids"][:5]

        overlaps.append(
            len(set(before).intersection(after)) / 5
        )

        if before != after:
            changed.append({
                "query_id": qid,
                "saved_only": [
                    pid for pid in before if pid not in after
                ],
                "served_only": [
                    pid for pid in after if pid not in before
                ],
                "shared_rank_changes": [
                    {
                        "page_id": pid,
                        "saved_rank": rank,
                        "served_rank": after.index(pid) + 1,
                    }
                    for rank, pid in enumerate(before, 1)
                    if pid in after and rank != after.index(pid) + 1
                ],
                "saved_recall_at_5": saved["metrics"].get("recall_at_5"),
                "served_recall_at_5": row["metrics"].get("recall_at_5"),
            })

    return {
        "common_query_count": len(overlaps),
        "top5_order_changed_count": len(changed),
        "top5_order_changed_query_ids": [
            row["query_id"] for row in changed
        ],
        "mean_top5_set_overlap": (
            sum(overlaps) / len(overlaps) if overlaps else None
        ),
        "changed_rankings": changed,
    }


def run_application_replay(
    dataset_path: Path,
    output_dir: Path,
    cutoffs: tuple[int, ...] = (5,),
    report_path: Path | None = None,
    configuration: str = "bm25_400_rrf_k_60",
    *,
    use_hybrid: bool = True,
    diagnose_scope: bool = False,
    dense_only: bool = False,
) -> Path:
    if dense_only and (not use_hybrid or diagnose_scope):
        raise ValueError("MiniLM-only mode cannot use BM25-only mode or hybrid scope diagnosis")

    queries = load_jsonl(dataset_path)
    validate_dataset(queries)

    selected = [
        row for row in queries
        if row["split"] == "development"
    ]

    if not selected:
        raise ValueError("No development queries to replay")

    if diagnose_scope and (
        report_path is None or not use_hybrid or 5 not in cutoffs
    ):
        raise ValueError(
            "Scope diagnosis requires a saved report, hybrid mode and cutoff 5"
        )

    corpus_hash = sha256_file(
        ROOT / "data/processed/pcm_pages_v1.jsonl"
    )

    if any(
        row["corpus_snapshot"] != f"sha256:{corpus_hash}"
        for row in selected
    ):
        raise ValueError(
            "Dataset corpus snapshot differs from the application corpus"
        )

    saved_results = []

    if report_path is not None:
        report = __import__("json").loads(
            report_path.read_text(encoding="utf-8")
        )

        saved_adapter = SavedRankingAdapter(
            report, configuration
        )

        saved_queries = [
            row for row in selected
            if row["query_id"] in saved_adapter.query_ids
        ]

        saved_results = evaluate_dataset(
            saved_queries,
            saved_adapter,
            (5,),
        )

    curriculum = Curriculum()
    retrieval = Retrieval(curriculum, use_hybrid, dense_only=True) if dense_only else Retrieval(curriculum, use_hybrid)

    adapter = ApplicationRetrievalAdapter(
        retrieval,
        max_results=8,
    )

    results = evaluate_dataset(
        selected,
        adapter,
        cutoffs,
    )

    summary = aggregate_metrics(results)
    cold_first_ms = results[0]["adapter_latency_ms"]
    subsequent_ms = sorted(row["adapter_latency_ms"] for row in results[1:])

    by_grade_subject = aggregate_by(
        results,
        ("grade", "subject"),
    )

    ranking_comparison = None

    if saved_results:
        ranking_comparison = {
            "configuration": configuration,
            **compare_rankings(saved_results, results),
        }

    if diagnose_scope:

        if retrieval.hybrid is None:
            raise ValueError(
                "The hybrid index must load for scope diagnosis"
            )

        queries_by_id = {
            row["query_id"]: row for row in selected
        }

        saved_by_id = {
            row["query_id"]: row for row in saved_results
        }

        served_by_id = {
            row["query_id"]: row for row in results
        }

        for change in ranking_comparison["changed_rankings"]:

            qid = change["query_id"]
            query = queries_by_id[qid]

            unscoped = retrieval.hybrid.retrieve(
                query["query"]
            )

            unscoped_ids = [
                page["page_id"] for page in unscoped[:5]
            ]

            change["unscoped_hybrid_top5"] = unscoped_ids

            change["unscoped_matches_saved"] = (
                unscoped_ids
                == saved_by_id[qid]["ranked_page_ids"][:5]
            )

            change["served_mode"] = (
                served_by_id[qid]["retrieval_trace"]["mode"]
            )

            change["out_of_scope_unscoped_pages"] = [
                page["page_id"]
                for page in unscoped[:5]
                if int(page["class"]) != query["grade"]
                or {
                    "Math": "Mathematics"
                }.get(page["subject"], page["subject"])
                != query["subject"]
            ]

    modes = Counter(
        row["retrieval_trace"]["mode"]
        for row in results
    )

    fallback_reasons = Counter(
        row["retrieval_trace"]["fallback_reason"]
        for row in results
        if row["retrieval_trace"]["mode"] == "bm25_fallback"
    )

    stamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%SZ"
    )

    mode = "minilm_dense" if dense_only else "hybrid" if use_hybrid else "bm25"

    output = (
        output_dir
        / f"application-replay-{mode}-{stamp}.json"
    )

    inputs = [
        "reports/pcm_chapter_page_map_v2.json",
        "src/api/main.py",
        "src/api/curriculum.py",
        "src/api/curriculum.tsv",
        "src/rag/retriever.py",
        "src/evaluation/metrics.py",
    ]

    if retrieval.hybrid is not None:
        inputs.extend([
            "data/processed/retrieval_chunks_v1/chunks_400.jsonl",
            "data/processed/retrieval_chunks_dense_v1/chunks_200.jsonl",
            "data/processed/dense_index_v1/index_manifest.json",
            "data/processed/dense_index_v1/embeddings.npy",
            "data/processed/dense_index_v1/chunk_ids.jsonl",
        ])

    payload = {
        "run_version": "1.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "adapter": "smarted-application-retrieval",
        "dataset_sha256": sha256_file(dataset_path),
        "corpus_sha256": corpus_hash,
        "input_sha256": {
            path: sha256_file(ROOT / path)
            for path in inputs
        },
        "saved_report_sha256": (
            sha256_file(report_path)
            if report_path else None
        ),
        "requested_mode": mode,
        "max_results": adapter.max_results,
        "cutoffs": list(cutoffs),
        "summary": summary,
        "adapter_latency_ms": {
            "first_query": cold_first_ms,
            "subsequent_count": len(subsequent_ms),
            "subsequent_p50": median(subsequent_ms) if subsequent_ms else None,
            "subsequent_p95_nearest_rank": subsequent_ms[ceil(.95 * len(subsequent_ms)) - 1] if subsequent_ms else None,
        },
        "by_grade_subject": by_grade_subject,
        "ranking_comparison": ranking_comparison,
        "retrieval_modes": modes,
        "fallback_reasons": fallback_reasons,
        "empty_ranking_count": sum(
            row["returned_count"] == 0
            for row in results
        ),
        "per_query": results,
    }

    _write_json(output, payload)

    return output


def main() -> None:

    parser = argparse.ArgumentParser(
        description=__doc__
    )

    parser.add_argument(
        "--dataset",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "data/evaluation/runs",
    )

    parser.add_argument(
        "--cutoffs",
        default="5",
    )

    parser.add_argument(
        "--report",
        type=Path,
        help="Optional historical report for top-five comparison",
    )

    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--bm25-only",
        action="store_true",
        help="Run the app with hybrid retrieval disabled",
    )
    modes.add_argument(
        "--minilm-only",
        action="store_true",
        help="Rank by MiniLM alone after the application scope and lexical gates",
    )

    parser.add_argument(
        "--diagnose-scope",
        action="store_true",
        help="Check changed top fives with an unscoped hybrid diagnostic",
    )

    parser.add_argument(
        "--configuration",
        default="bm25_400_rrf_k_60",
    )

    args = parser.parse_args()

    cutoffs = tuple(
        int(value)
        for value in args.cutoffs.split(",")
    )

    if not cutoffs or any(value < 1 for value in cutoffs):
        parser.error(
            "--cutoffs must be comma-separated positive integers"
        )

    try:
        path = run_application_replay(
            args.dataset,
            args.output_dir,
            cutoffs,
            args.report,
            args.configuration,
            use_hybrid=not args.bm25_only,
            diagnose_scope=args.diagnose_scope,
            dense_only=args.minilm_only,
        )

    except ValueError as exc:
        parser.error(str(exc))

    print(path)


if __name__ == "__main__":
    main()
