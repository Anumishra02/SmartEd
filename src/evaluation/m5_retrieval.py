"""Compare CPU retrieval arms on the chapter-disjoint AI-assisted evaluation split."""
from __future__ import annotations

import argparse
import json
from math import ceil
from pathlib import Path
import platform
from statistics import median
from time import perf_counter

import numpy as np

from corpus.audit import CORPUS, RESEARCH_DIR, review_catalog, verify_staged_map
from rag.retriever import iter_eligible_json_rows
from .contracts import sha256_file
from .metrics import aggregate_by, aggregate_metrics, evaluate_ranking
from .pcm_bench import private_path
from .rerank_profile import Scorer, RERANKER, RERANKER_REVISION, score_batch
from .research_retrieval import ExperimentAdapter, rss, weighted_rrf
from .silver_development import METHOD, verified_rows

MODEL_REVISIONS = {
    "minilm": "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
    "bge-small": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
}


def evaluation_rows(rows):
    return [row for row in rows if row["development_partition"] == "development_eval"]


def measured(function):
    started = perf_counter()
    output = function()
    return output, (perf_counter() - started) * 1000


def describe_latency(values):
    values = sorted(values)
    return {"n": len(values), "p50_ms": median(values), "p95_ms": values[ceil(.95 * len(values)) - 1]}


def summarize(rows):
    answerable = [row for row in rows if row["answerability"] == "answerable"]
    return {
        "answerable": aggregate_metrics(answerable),
        "by_subject": aggregate_by(answerable, ("subject",)),
        "latency": describe_latency([row["query_latency_ms"] for row in rows]),
        "judged_at_5": sum(row["judged_top_five"] for row in rows),
        "returned_at_5": sum(row["returned_top_five"] for row in rows),
        "abstention": aggregate_metrics([row for row in rows if row["answerability"] != "answerable"]),
    }


def paired_interval(baseline, alternative, metric="ndcg_at_5", iterations=2000):
    groups = {}
    for a, b in zip(baseline, alternative, strict=True):
        if a["query_id"] != b["query_id"]:
            raise ValueError("Paired rankings contain different query orders")
        left, right = a["metrics"][metric], b["metrics"][metric]
        if left is not None and right is not None:
            groups.setdefault(a["chapter_id"], []).append(right - left)
    if not groups:
        return None
    grouped = list(groups.values())
    rng = np.random.default_rng(307)
    trials = []
    for selection in rng.integers(0, len(grouped), size=(iterations, len(grouped))):
        trials.append(float(np.mean([delta for index in selection for delta in grouped[index]])))
    return {"mean_delta": float(np.mean([delta for values in grouped for delta in values])),
            "chapter_clusters": len(grouped), "bootstrap_95": np.quantile(trials, [.025, .975]).tolist()}


def query_result(row, ranked, elapsed):
    judgments = {item["page_id"]: item["label"] for item in row["judgments"]}
    ranked = ranked[:10]
    return {"query_id": row["query_id"], "chapter_id": row["chapter_id"], "question_family": row["question_family"],
            "grade": row["grade"], "subject": row["subject"], "reasoning_type": row["reasoning_type"],
            "answerability": row["answerability"], "query_latency_ms": elapsed,
            "judged_top_five": sum(judgments.get(page, "unjudged") != "unjudged" for page in ranked[:5]),
            "returned_top_five": len(ranked[:5]),
            **evaluate_ranking(ranked, row["judgments"], (5, 10))}


def init_index(pages, mode, key):
    def initialize():
        adapter = ExperimentAdapter(pages, mode=mode, model=key, weights=(1, 1),
                                    depth=50, max_results=50, rerank=False, revision=MODEL_REVISIONS.get(key))
        adapter.initialize()
        return adapter

    before = rss()
    adapter, build = measured(initialize)
    return adapter, {"setup_ms": build, "rss_before_bytes": before, "rss_after_bytes": rss(),
                     "vector_bytes": adapter.vector_bytes, "model_revisions": adapter.model_revisions,
                     "index_source": adapter.index_source}


def main():
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("dataset", "map", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    run_mode = parser.add_mutually_exclusive_group(required=True)
    run_mode.add_argument("--onnx", type=Path)
    run_mode.add_argument("--pretrained-hybrids-only", action="store_true")
    args = parser.parse_args()
    dataset = private_path(args.dataset)
    output = args.output.resolve()
    if not output.is_relative_to(RESEARCH_DIR.resolve()) or output.exists():
        parser.error("Choose a new private research report path")
    if args.onnx and not args.onnx.resolve().is_relative_to(RESEARCH_DIR.resolve()):
        parser.error("Use a local private ONNX checkpoint")
    try:
        manifest, rows = verified_rows(dataset)
        verify_staged_map(args.map)
        if manifest["staged_map_sha256"] != sha256_file(args.map):
            raise ValueError("Dataset and staged map fingerprints differ")
        queries = evaluation_rows(rows)
        chapters = {row["chapter_id"] for row in queries}
        catalog = review_catalog(args.map)
        pages = {page: (catalog.chapters[item["chapter_id"]]["grade"], catalog.chapters[item["chapter_id"]]["subject"])
                 for page, item in catalog.pages.items() if item["chapter_id"] in chapters}
        if any(item["page_id"] not in pages for row in queries for item in row["verified_judgments"]):
            raise ValueError("A labelled evaluation page is outside the evaluation corpus")
        torch.set_num_threads(4)
        sparse, sparse_index = init_index(pages, "bm25", "minilm")
        print("BM25 index ready", flush=True)
        dense, dense_index = init_index(pages, "dense", "minilm")
        print("MiniLM index ready", flush=True)
        bge, bge_index = init_index(pages, "dense", "bge-small")
        print("BGE-small index ready", flush=True)
        indexes = {"bm25": sparse_index, "minilm": dense_index, "bge-small": bge_index}
        methods = {name: [] for name in ("bm25", "bm25-minilm-rrf", "bm25-bge-rrf")}
        if args.onnx:
            import onnxruntime as ort

            rerank_before = rss()
            options = ort.SessionOptions()
            options.intra_op_num_threads, options.inter_op_num_threads = 4, 1
            session, ort_ms = measured(lambda: ort.InferenceSession(
                str(args.onnx), options, ["CPUExecutionProvider"]))
            scorer, tokenizer_ms = measured(lambda: Scorer(RERANKER, RERANKER_REVISION, 256))
            with CORPUS.open("rb") as stream:
                documents = {item["page_id"]: item["text"] for _, item in iter_eligible_json_rows(stream, set(pages))}
            indexes["reranker"] = {"session_ms": ort_ms, "scorer_load_ms": tokenizer_ms,
                                   "rss_before_bytes": rerank_before}
            methods.update({name: [] for name in ("minilm", "bge-small", "minilm-rrf-int8-5", "minilm-rrf-int8-10")})

            def infer(tokens):
                return session.run(None, {key: value.numpy() for key, value in tokens.items()})[0].flatten()

        for index, row in enumerate(queries):
            sparse_rank, sl = measured(lambda: sparse.rank(row))
            minilm_rank, ml = measured(lambda: dense.rank(row))
            bge_rank, bl = measured(lambda: bge.rank(row))
            fused_m, fm = measured(lambda: weighted_rrf(sparse_rank, minilm_rank, (1, 1), 30))
            fused_b, fb = measured(lambda: weighted_rrf(sparse_rank, bge_rank, (1, 1), 30))
            ordered = {
                "bm25": (sparse_rank, sl), "minilm": (minilm_rank, ml), "bge-small": (bge_rank, bl),
                "bm25-minilm-rrf": (fused_m, sl + ml + fm), "bm25-bge-rrf": (fused_b, sl + bl + fb),
            }
            for depth in (5, 10) if args.onnx else ():
                (reranked, _), latency = measured(lambda: score_batch(scorer, infer, {
                    "base": fused_m, "documents": documents, "query": row,
                }, depth, 16))
                ordered[f"minilm-rrf-int8-{depth}"] = (reranked, sl + ml + fm + latency)
            for name in methods:
                ranked, elapsed = ordered[name]
                methods[name].append(query_result(row, ranked, elapsed))
            if (index + 1) % 10 == 0:
                print(f"Scored {index + 1}/{len(queries)} evaluation questions", flush=True)
        if args.onnx:
            indexes["reranker"]["process_rss_after_bytes"] = rss()
        payload = {"annotation_method": METHOD, "dataset_sha256": sha256_file(dataset),
                   "page_map_sha256": sha256_file(args.map), "onnx_sha256": sha256_file(args.onnx) if args.onnx else None,
                   "evaluation_chapters": sorted(chapters), "eligible_pages": len(pages), "queries": len(queries),
                   "environment": {"platform": platform.platform(), "threads": 4},
                   "indexes": indexes,
                   "arms": {name: {"summary": summarize(items), "per_query": items,
                                   "paired_ndcg_vs_bm25": paired_interval(methods["bm25"], items)}
                            for name, items in methods.items()}}
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as file:
            json.dump(payload, file, indent=2, allow_nan=False)
        print(output)
    except (OSError, ValueError, KeyError, ImportError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
