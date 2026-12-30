"""Audit conditional reranking on chapter-disjoint silver development folds."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean

from corpus.audit import BASE_MAP, CORPUS, RESEARCH_DIR, protected_pages
from rag.retriever import iter_eligible_json_rows
from .contracts import load_jsonl, sha256_file, validate_dataset
from .rerank_profile import (RERANKER, RERANKER_REVISION, Scorer, choose_threshold,
                             pareto, percentiles, quality, score_batch, timed, uncertainty)
from .research_retrieval import ExperimentAdapter, research_pages, weighted_rrf


def margin_signal(sparse, dense, base, depth=50):
    if len(base) < 2:
        return 0.0
    scores = [{page: 1 / (60 + rank) for rank, page in enumerate(branch[:depth], 1)}
              for branch in (sparse, dense)]
    winner, second = (sum(channel.get(page, 0) for channel in scores) for page in base[:2])
    return max(0.0, (winner - second) / winner) if winner else 0.0


def audit_policy(name, calibrated, check, selector):
    queries = [item["query"] for item in check]
    choices = [selector(item) for item in check]
    outcomes = []
    for item, use in zip(check, choices, strict=True):
        q = item["query"]
        base_quality = quality([q], [item["base"]])["metrics"]["ndcg_at_5"]["value"]
        rerank_quality = quality([q], [item["reranked"]])["metrics"]["ndcg_at_5"]["value"]
        delta = rerank_quality - base_quality if None not in (base_quality, rerank_quality) else None
        if delta is None:
            classification = "undefined"
        elif not use and delta > 1e-12:
            classification = "missed_gain"
        elif use and delta < -1e-12:
            classification = "reranked_and_hurt"
        elif use and abs(delta) <= 1e-12:
            classification = "reranked_without_gain"
        else:
            classification = "other"
        outcomes.append({
            "query_id": q["query_id"], "chapter_group": q["chapter_group"],
            "reranked": use, "silver_ndcg_delta_if_reranked": delta, "routing_outcome": classification,
            "signals": item["signals"],
        })
    work = [item["elapsed"] if use else 0.0 for item, use in zip(check, choices, strict=True)]
    summary = quality(queries, [item["reranked"] if use else item["base"]
                                for item, use in zip(check, choices, strict=True)])
    return {"name": name, "threshold": calibrated, "reranked": sum(choices), "n": len(check),
            "ndcg_at_5": summary["metrics"]["ndcg_at_5"]["value"],
            "mean_rerank_ms": mean(work), "rerank_overhead_ms": percentiles(work),
            "routing_outcomes": dict(Counter(item["routing_outcome"] for item in outcomes)),
            "per_query": outcomes}


def main():
    import onnxruntime as ort
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("dataset", "onnx", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    dataset, onnx, output = (path.resolve() for path in (args.dataset, args.onnx, args.output))
    if (dataset.name != "queries.jsonl" or not dataset.is_relative_to((RESEARCH_DIR.parent / "evaluation/runs").resolve())
            or not onnx.is_relative_to(RESEARCH_DIR.resolve()) or not output.is_relative_to(RESEARCH_DIR.resolve())):
        parser.error("Use a silver replay file and private research model artifact and output")
    rows = load_jsonl(dataset)
    validate_dataset(rows)
    snapshot = f"sha256:{sha256_file(CORPUS)}"
    if not rows or any(row["split"] != "development" or row["adjudication_state"] != "silver"
                       or row["corpus_snapshot"] != snapshot for row in rows):
        parser.error("Use a silver development replay for the current corpus")
    groups = sorted({row["chapter_group"] for row in rows})
    if len(groups) < 2 or output.exists():
        parser.error("Use two or more chapter groups and a new output file")
    calibration_groups = set(groups[::2])
    torch.set_num_threads(4)
    options = ort.SessionOptions()
    options.intra_op_num_threads, options.inter_op_num_threads = 4, 1
    session = ort.InferenceSession(str(onnx), options, ["CPUExecutionProvider"])
    scorer = Scorer(RERANKER, RERANKER_REVISION, 256)

    def inference(tokens):
        return session.run(None, {key: value.numpy() for key, value in tokens.items()})[0].flatten()

    pages = research_pages(BASE_MAP, protected_pages())
    adapter = ExperimentAdapter(pages, mode="hybrid", model="minilm", weights=(1, 1),
                                depth=50, max_results=50, rerank=False)
    with CORPUS.open("rb") as stream:
        documents = {row["page_id"]: row["text"] for _, row in iter_eligible_json_rows(stream, set(pages))}
    items = []
    for query in rows:
        sparse, dense = adapter.branches(query)
        base = weighted_rrf(sparse, dense, (1, 1), 50)[:50]
        signals = uncertainty(sparse, dense, query["query"])
        signals["relative_rrf_margin"] = margin_signal(sparse, dense, base)
        items.append({"query": query, "base": base, "documents": documents, "signals": signals})
    audits = []
    for depth in (5, 10):
        for item in items:
            (item["reranked"], _), item["elapsed"] = timed(score_batch, scorer, inference, item, depth, 16)
        calibration = [item for item in items if item["query"]["chapter_group"] in calibration_groups]
        check = [item for item in items if item["query"]["chapter_group"] not in calibration_groups]
        if depth == 5:
            audits.append(audit_policy("never", None, check, lambda _: False))
        audits.append(audit_policy(f"always-depth-{depth}", None, check, lambda _: True))
        for use_margin in (False, True):
            def score(item):
                signals = item["signals"]
                return signals["score"] + .25 * (1 - signals["relative_rrf_margin"]) if use_margin else signals["score"]

            threshold = choose_threshold([item | {"uncertainty": {"score": score(item)}} for item in calibration])
            name = ("margin" if use_margin else "agreement") + f"-adaptive-depth-{depth}"
            audits.append(audit_policy(name, threshold, check, lambda item: score(item) >= threshold))
    for audit in audits:
        # Pareto helper accepts a latency field named p50_ms. Here the objective
        # is expected reranker work averaged over the same development queries.
        audit["frontier_latency_ms"] = audit["mean_rerank_ms"]
    frontier = pareto([audit | {"p50_ms": audit["frontier_latency_ms"]} for audit in audits])
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump({
            "dataset_sha256": sha256_file(dataset), "onnx_sha256": sha256_file(onnx),
            "page_map_sha256": sha256_file(BASE_MAP), "calibration_chapter_groups": sorted(calibration_groups),
            "development_check_chapter_groups": sorted(set(groups) - calibration_groups),
            "threshold_budget": .6, "cpu_threads": 4, "max_pair_length": 256,
            "calibration_count": len(calibration), "development_check_count": len(check),
            "pareto_mean_rerank_overhead": frontier, "policies": audits,
        }, stream, indent=2, allow_nan=False)
    print(output)


if __name__ == "__main__":
    main()
