"""Measure candidate depth, CPU inference backends, and adaptive reranking."""
from __future__ import annotations

import argparse
from importlib.metadata import version
import json
from math import ceil
import os
from pathlib import Path
import platform
import re
from statistics import median
from time import perf_counter

from corpus.audit import BASE_MAP, CORPUS, RESEARCH_DIR, protected_pages
from .contracts import load_jsonl, sha256_file, validate_dataset
from .metrics import aggregate_metrics, evaluate_ranking
from .research_retrieval import (ExperimentAdapter, RERANKER, RERANKER_REVISION,
                                 research_pages, rss, snapshot, weighted_rrf)

SMALL = "cross-encoder/ms-marco-TinyBERT-L2-v2"
DEPTHS = (5, 10, 20, 50)


def uncertainty(sparse, dense, query):
    agreement = len(set(sparse[:5]) & set(dense[:5])) / 5
    same_first = bool(sparse and dense and sparse[0] == dense[0])
    tokens = re.findall(r"\w+", query)
    numerical = bool(re.search(r"\d|[=^+*/]", query))
    support = min(len(sparse), len(dense), 5) / 5
    # A heuristic priority score. Its magnitude has no probability interpretation.
    priority = (1 - agreement) + .25 * (not same_first) + .15 * numerical + .15 * (len(tokens) <= 5) + .2 * (1 - support)
    return {"score": priority, "agreement_at_5": agreement, "same_first": same_first,
            "query_terms": len(tokens), "numeric_or_formula": numerical, "candidate_coverage": support}


def timed(fn, *args):
    start = perf_counter()
    value = fn(*args)
    return value, (perf_counter() - start) * 1000


def percentiles(values):
    values = sorted(values)
    return {"n": len(values), "p50": median(values), "p95": values[ceil(.95 * len(values)) - 1]} if values else None


def pareto(variants):
    return [item["name"] for item in variants if not any(
        other["p50_ms"] <= item["p50_ms"] and other["ndcg_at_5"] >= item["ndcg_at_5"]
        and (other["p50_ms"] < item["p50_ms"] or other["ndcg_at_5"] > item["ndcg_at_5"])
        for other in variants)]


def quality(queries, rankings):
    return aggregate_metrics([evaluate_ranking(ranked, query["judgments"], (5,))
                              for query, ranked in zip(queries, rankings, strict=True)])


def choose_threshold(calibration, budget=.6):
    cutoffs = sorted({item["uncertainty"]["score"] for item in calibration})
    cutoffs.append(max(cutoffs) + 1)
    candidates = []
    for threshold in cutoffs:
        chosen = [item["uncertainty"]["score"] >= threshold for item in calibration]
        if sum(chosen) <= len(chosen) * budget:
            rankings = [item["reranked"] if use else item["base"] for item, use in zip(calibration, chosen)]
            score = quality([item["query"] for item in calibration], rankings)["metrics"]["ndcg_at_5"]["value"]
            candidates.append((score if score is not None else -1, -sum(chosen), threshold))
    return max(candidates)[2]


def policy_report(items):
    # Separate chapters across threshold selection and a small development check.
    groups = sorted({item["query"]["chapter_group"] for item in items})
    if len(groups) < 2:
        raise ValueError("Adaptive policy comparison needs at least two chapter groups")
    calibration = [item for item in items if groups.index(item["query"]["chapter_group"]) % 2 == 0]
    check = [item for item in items if groups.index(item["query"]["chapter_group"]) % 2]
    threshold = choose_threshold(calibration)
    outcomes = {}
    for choice in ("never", "always", "adaptive"):
        decisions = [choice == "always" or (choice == "adaptive" and item["uncertainty"]["score"] >= threshold)
                     for item in check]
        outcomes[choice] = {
            "reranked": sum(decisions),
            "quality": quality([item["query"] for item in check],
                               [item["reranked"] if flag else item["base"] for item, flag in zip(check, decisions)]),
            "replayed_rerank_overhead_ms": percentiles(
                [item["elapsed"] if flag else 0 for item, flag in zip(check, decisions)]),
        }
    return {"threshold": threshold, "calibration_n": len(calibration), "evaluation_n": len(check),
            "budget_fraction": .6, "policies": outcomes}


class Scorer:
    def __init__(self, model_id, revision, max_length):
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        local = snapshot(model_id, revision)
        self.revision = local.name
        self.tokenizer = AutoTokenizer.from_pretrained(local, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            local, local_files_only=True, attn_implementation="eager").eval()
        self.max_length = max_length
        self.input_names = ("input_ids", "attention_mask", "token_type_ids")

    def tokenize(self, query, texts):
        tokens = self.tokenizer([query] * len(texts), texts, padding=True,
                                truncation=True, max_length=self.max_length, return_tensors="pt")
        return {key: tokens[key] for key in self.input_names}

    def torch_scores(self, tokens):
        import torch

        with torch.inference_mode():
            return self.model(**tokens).logits.flatten().numpy()

    def onnx_sessions(self, directory, threads):
        import torch
        import onnxruntime as ort
        from onnxruntime.quantization import QuantType, quantize_dynamic

        class Logits(torch.nn.Module):
            def __init__(self, model):
                super().__init__()
                self.model = model

            def forward(self, input_ids, attention_mask, token_type_ids):
                return self.model(input_ids=input_ids, attention_mask=attention_mask,
                                  token_type_ids=token_type_ids).logits

        fp32, int8 = directory / "minilm-fp32.onnx", directory / "minilm-int8.onnx"
        inputs = self.tokenize("What is pressure?", ["Pressure is force divided by area."])
        torch.onnx.export(Logits(self.model), tuple(inputs.values()), str(fp32),
                          input_names=list(self.input_names), output_names=["logits"], opset_version=17,
                          dynamic_axes={key: {0: "batch", 1: "sequence"} for key in inputs}
                          | {"logits": {0: "batch"}}, dynamo=False)
        quantize_dynamic(str(fp32), str(int8), weight_type=QuantType.QInt8, op_types_to_quantize=["MatMul"])
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        for label, path in (("onnx-fp32", fp32), ("onnx-int8", int8)):
            session, load_ms = timed(ort.InferenceSession, str(path), options, ["CPUExecutionProvider"])
            yield label, session, load_ms, path.stat().st_size


def score_batch(scorer, inference, row, depth, batch_size):
    candidates, prep_ms = timed(lambda: [(page, row["documents"][page]) for page in row["base"][:depth]])
    scores = []
    token_ms = infer_ms = 0.0
    for offset in range(0, len(candidates), batch_size):
        subset = candidates[offset:offset + batch_size]
        tokens, elapsed = timed(scorer.tokenize, row["query"]["query"], [text for _, text in subset])
        token_ms += elapsed
        values, elapsed = timed(inference, tokens)
        infer_ms += elapsed
        scores.extend(map(float, values))
    ranking = [page for (page, _), score in sorted(zip(candidates, scores, strict=True), key=lambda pair: -pair[1])]
    ranking += row["base"][depth:]
    return ranking, {"candidate_preparation": prep_ms, "tokenization": token_ms, "inference": infer_ms}


def variant(name, scorer, inference, items, depth, batch_size, *, load_ms=0, stored_bytes=None):
    outcomes = [timed(score_batch, scorer, inference, row, depth, batch_size) for row in items]
    rankings = [result[0][0] for result in outcomes]
    timings = [result[1] for result in outcomes]
    warm = timings[1:] or timings
    stages = {stage: percentiles([result[0][1][stage] for result in outcomes[1:] or outcomes])
              for stage in outcomes[0][0][1]}
    metrics = quality([item["query"] for item in items], rankings)
    return {"name": name, "depth": depth, "attainable_depths": [min(depth, len(item["base"])) for item in items],
            "batch_size": batch_size, "model_load_ms": load_ms, "stored_bytes": stored_bytes,
            "first_ms": timings[0], "warm_ms": percentiles(warm), "p50_ms": median(warm),
            "ndcg_at_5": metrics["metrics"]["ndcg_at_5"]["value"], "quality": metrics, "stages": stages}


def main():
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--profile-queries", type=int, default=6)
    parser.add_argument("--max-length", type=int, default=256, choices=(128, 256, 512))
    parser.add_argument("--thread-study", type=int, nargs="+",
                        help="Measure only MiniLM depth 10 with the requested PyTorch thread counts")
    parser.add_argument("--small", action="store_true")
    parser.add_argument("--onnx", action="store_true")
    args = parser.parse_args()
    output = args.output_dir.resolve()
    dataset = args.dataset.resolve()
    if not output.is_relative_to(RESEARCH_DIR.resolve()) or output.exists():
        parser.error("Choose a new private research output directory")
    if (not dataset.is_relative_to((RESEARCH_DIR.parent / "evaluation/runs").resolve())
            or dataset.name != "queries.jsonl"):
        parser.error("Use a historical silver development replay export")
    if min([args.threads, args.profile_queries, *(args.thread_study or [])]) < 1:
        parser.error("Thread count and profile size must be positive")
    rows = load_jsonl(dataset)
    validate_dataset(rows)
    if not rows or any(row["split"] != "development" or row["adjudication_state"] != "silver"
                       or row["corpus_snapshot"] != "sha256:" + sha256_file(CORPUS) for row in rows):
        parser.error("Only the current corpus's silver development rows are supported")
    torch.set_num_threads(args.threads)
    output.mkdir(parents=True, exist_ok=False)
    available = research_pages(BASE_MAP, protected_pages())
    adapter = ExperimentAdapter(available, mode="hybrid", model="minilm", weights=(1, 1),
                                depth=50, max_results=50, rerank=False)
    from rag.retriever import iter_eligible_json_rows

    with CORPUS.open("rb") as stream:
        documents = {item["page_id"]: item["text"] for _, item in iter_eligible_json_rows(stream, set(available))}
    items = []
    for row in rows:
        (sparse, dense), retrieval_ms = timed(adapter.branches, row)
        ranked = weighted_rrf(sparse, dense, (1, 1), 50)[:50]
        items.append({"query": row, "base": ranked, "documents": documents, "retrieval_ms": retrieval_ms,
                      "uncertainty": uncertainty(sparse, dense, row["query"])})
    if args.profile_queries >= len(items):
        sample = items
    elif args.profile_queries == 1:
        sample = items[:1]
    else:
        sample = [items[round(index * (len(items) - 1) / (args.profile_queries - 1))]
                  for index in range(args.profile_queries)]
    memory_before = rss()
    scorer, load_ms = timed(Scorer, RERANKER, RERANKER_REVISION, args.max_length)
    if args.thread_study:
        variants = []
        for threads in args.thread_study:
            torch.set_num_threads(threads)
            name = f"torch-threads-{threads}"
            variants.append(variant(name, scorer, scorer.torch_scores, sample, 10, 16, load_ms=load_ms))
        path = output / "thread-study.json"
        path.write_text(json.dumps({
            "model_revision": scorer.revision, "dataset_sha256": sha256_file(dataset),
            "map_sha256": sha256_file(BASE_MAP), "max_sequence_length": args.max_length,
            "profile_query_ids": [item["query"]["query_id"] for item in sample], "variants": variants,
        }, indent=2) + "\n", encoding="utf-8")
        print(path)
        return
    variants = [variant(f"torch-batched-{depth}", scorer, scorer.torch_scores, sample, depth, 16,
                        load_ms=load_ms) for depth in DEPTHS]
    variants.append(variant("torch-individual-10", scorer, scorer.torch_scores, sample, 10, 1, load_ms=load_ms))
    failures = {}
    model_revisions = {RERANKER: scorer.revision}
    policy_scorer, policy_inference = scorer, scorer.torch_scores
    if args.small:
        try:
            tiny, tiny_load = timed(Scorer, SMALL, None, args.max_length)
            model_revisions[SMALL] = tiny.revision
            variants.append(variant("tinybert-batched-10", tiny, tiny.torch_scores, sample, 10, 16, load_ms=tiny_load))
        except (OSError, ValueError, ImportError) as exc:
            failures["small_model"] = str(exc)
    if args.onnx:
        try:
            for label, session, session_load, file_size in scorer.onnx_sessions(output, args.threads):
                def ort_scores(tokens, session=session):
                    return session.run(None, {key: value.numpy() for key, value in tokens.items()})[0].flatten()

                variants.append(variant(label + "-10", scorer, ort_scores, sample, 10, 16,
                                        load_ms=session_load, stored_bytes=file_size))
                if label == "onnx-int8":
                    policy_inference = ort_scores
        except (OSError, RuntimeError, ImportError, ValueError) as exc:
            failures["onnx"] = str(exc)
    for item in items:
        (item["reranked"], _), item["elapsed"] = timed(
            score_batch, policy_scorer, policy_inference, item, 10, 16)
    payload = {
        "dataset_sha256": sha256_file(dataset), "eligible_map_sha256": sha256_file(BASE_MAP),
        "environment": {"platform": platform.platform(), "cpu": platform.processor(),
                        "logical_cpus": os.cpu_count(),
                        "threads": args.threads, "torch": version("torch"), "transformers": version("transformers"),
                        "onnxruntime": version("onnxruntime") if args.onnx and "onnx" not in failures else None},
        "model_revisions": model_revisions, "max_sequence_length": scorer.max_length,
        "process_rss_before_bytes": memory_before, "process_rss_after_bytes": rss(),
        "candidate_retrieval_ms": percentiles([item["retrieval_ms"] for item in items[1:]]),
        "profile_query_ids": [item["query"]["query_id"] for item in sample],
        "baseline_on_profile_sample": quality([item["query"] for item in sample], [item["base"] for item in sample]),
        "variants": variants, "pareto": pareto(variants), "adaptive": policy_report(items),
        "report_status": "silver_development", "failures": failures,
        "cache_note": "Paired tokenization includes the current query. Document-only tokens were not cached.",
    }
    (output / "profile.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(output / "profile.json")


if __name__ == "__main__":
    main()
