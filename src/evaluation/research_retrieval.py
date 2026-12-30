"""Run development-only page retrieval ablations with local model snapshots."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
from rank_bm25 import BM25Okapi

from corpus.audit import (BASE_MAP, BM25, CORPUS, DENSE, INDEX, RESEARCH_DIR,
                          metadata, protected_pages, read_json, verify_staged_map)
from rag.retriever import iter_eligible_json_rows, tokenize

from .adapters import evaluate_dataset
from .contracts import load_jsonl, sha256_file, validate_dataset
from .metrics import aggregate_by, aggregate_metrics

MODELS = {
    "minilm": ("sentence-transformers/all-MiniLM-L6-v2", "", ""),
    "bge-small": ("BAAI/bge-small-en-v1.5", "Represent this sentence for searching relevant passages: ", ""),
    "e5-base": ("intfloat/e5-base-v2", "query: ", "passage: "),
}
RERANKER = "cross-encoder/ms-marco-MiniLM-L6-v2"
RERANKER_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
TORCH_SNAPSHOT_FILES = (
    "model.safetensors", "config.json", "tokenizer.json", "tokenizer_config.json",
    "special_tokens_map.json", "vocab.txt", "modules.json", "config_sentence_transformers.json",
    "sentence_bert_config.json", "1_Pooling/config.json", "2_Normalize/config.json",
)


def snapshot(model: str, revision: str | None = None) -> Path:
    from huggingface_hub import snapshot_download

    local_models = RESEARCH_DIR / "model-cache"
    if (local_models / ("models--" + model.replace("/", "--"))).is_dir():
        return Path(snapshot_download(model, revision=revision, cache_dir=local_models, local_files_only=True,
                                      allow_patterns=TORCH_SNAPSHOT_FILES))
    return Path(snapshot_download(model, revision=revision, local_files_only=True))


def weighted_rrf(sparse, dense, weights, depth, k=60):
    scores = defaultdict(float)
    for ranking, weight in zip((sparse, dense), weights):
        if weight:
            for rank, page_id in enumerate(ranking[:depth], 1):
                scores[page_id] += weight / (k + rank)
    return sorted(scores, key=lambda page: (-scores[page], page))


def ranked_pages(chunks, scores, scope, *, positive_only=False):
    maxima = {}
    for chunk, score in zip(chunks, scores, strict=True):
        page = chunk["page_id"]
        if page in scope and (not positive_only or score > 0):
            maxima[page] = max(maxima.get(page, -float("inf")), float(score))
    return sorted(maxima, key=lambda page: (-maxima[page], page))


def rss():
    try:
        from psutil import Process
    except ImportError:
        return None
    return Process().memory_info().rss


class ExperimentAdapter:
    def __init__(self, pages, *, mode, model, weights, depth, max_results, rerank, revision=None,
                 query_candidates=None):
        self.pages = pages
        self.mode = mode
        self.model_key = model
        self.weights = weights
        self.depth = depth
        self.max_results = max_results
        self.rerank = rerank
        self.revision = revision
        self.query_candidates = query_candidates
        self.sparse = self.model = self.cross = None
        self.index_ms = None
        self.model_revisions = {}
        self.vector_bytes = 0

    def initialize(self):
        start = perf_counter()
        allowed = set(self.pages)
        self.sparse_chunks = []
        if self.mode != "dense":
            with BM25.open("rb") as stream:
                self.sparse_chunks = [item for _, item in iter_eligible_json_rows(stream, allowed)]
            self.sparse = BM25Okapi([tokenize(row["text"]) for row in self.sparse_chunks])
        if self.mode != "bm25":
            from sentence_transformers import SentenceTransformer

            model_id, self.query_prefix, passage_prefix = MODELS[self.model_key]
            local = snapshot(model_id, self.revision)
            self.model_revisions[model_id] = local.name
            self.model = SentenceTransformer(str(local), local_files_only=True)
            # Use a shared chunk file across dense models to isolate encoding.
            with DENSE.open("rb") as stream:
                self.dense_chunks = [item for _, item in iter_eligible_json_rows(stream, allowed)]
            if self.model_key == "minilm" and not self.revision:
                manifest = read_json(INDEX / "index_manifest.json")
                if manifest["model"] != model_id or sha256_file(DENSE) != manifest["chunk_file_sha256"]:
                    raise ValueError("Existing MiniLM index does not match the shared dense chunks")
                indices = {row["chunk_id"]: index for index, (row, _) in
                           enumerate(metadata(INDEX / manifest["chunk_ids_file"]))}
                all_vectors = np.load(INDEX / manifest["embeddings_file"], mmap_mode="r", allow_pickle=False)
                if all_vectors.shape != (len(indices), manifest["dimensions"]):
                    raise ValueError("MiniLM vectors and chunk registry disagree")
                self.vectors = np.asarray(all_vectors[[indices[row["chunk_id"]] for row in self.dense_chunks]])
                self.index_source = "existing_minilm_vectors_checkpoint_revision_unrecorded"
            else:
                self.vectors = self.model.encode(
                    [passage_prefix + row["text"] for row in self.dense_chunks], batch_size=32,
                    normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
                self.index_source = "encoded_for_run"
            if not np.isfinite(self.vectors).all() or not np.allclose(
                np.linalg.norm(self.vectors, axis=1), 1, atol=1e-4
            ):
                raise ValueError("Expected finite unit-normalized document vectors")
            self.vector_bytes = self.vectors.nbytes
        else:
            self.index_source = "bm25_in_memory"

        if self.rerank:
            from sentence_transformers import CrossEncoder

            local = snapshot(RERANKER, RERANKER_REVISION)
            self.model_revisions[RERANKER] = local.name
            self.cross = CrossEncoder(str(local), local_files_only=True, max_length=512)
            with CORPUS.open("rb") as stream:
                self.page_text = {row["page_id"]: row["text"]
                                  for _, row in iter_eligible_json_rows(stream, allowed)}
        self.index_ms = (perf_counter() - start) * 1000

    def branches(self, row):
        if self.index_ms is None:
            self.initialize()
        query = row["query"]
        scope = {page for page, assignment in self.pages.items() if assignment == (row["grade"], row["subject"])}
        if self.query_candidates is not None:
            scope.intersection_update(self.query_candidates[row["query_id"]])
        sparse = ranked_pages(self.sparse_chunks, self.sparse.get_scores(tokenize(query)), scope,
                              positive_only=True) if self.sparse is not None else []
        dense = []
        if self.model is not None:
            vector = self.model.encode([self.query_prefix + query], normalize_embeddings=True,
                                       convert_to_numpy=True, show_progress_bar=False)[0]
            dense = ranked_pages(self.dense_chunks, self.vectors @ vector, scope)
        return sparse, dense

    def rank(self, row):
        sparse, dense = self.branches(row)
        query = row["query"]
        if self.mode == "hybrid":
            ranking = weighted_rrf(sparse, dense, self.weights, self.depth)
        else:
            ranking = (sparse if self.mode == "bm25" else dense)[:self.depth]
        if self.cross is not None and ranking:
            candidates = ranking[:self.depth]
            scores = self.cross.predict([(query, self.page_text[page]) for page in candidates],
                                        show_progress_bar=False)
            ranking = [page for page, _ in sorted(zip(candidates, scores, strict=True),
                                                 key=lambda entry: -float(entry[1]))]
        return ranking[:self.max_results]


def research_pages(path, restricted):
    pages = {}
    for chapter in read_json(path)["chapters"]:
        for row in chapter["mapped_physical_pages"]:
            if (chapter["source_sha256"], row["physical_pdf_page"]) in restricted:
                continue
            if row["page_id"] in pages:
                raise ValueError("Research page map has a duplicate eligible member")
            pages[row["page_id"]] = (chapter["class"], chapter["subject"])
    return pages


def report(queries, adapter, cutoffs):
    before = rss()
    results = evaluate_dataset(queries, adapter, cutoffs)
    after = rss()
    for query, result in zip(queries, results, strict=True):
        result["reasoning_type"] = query.get("reasoning_type", "unavailable")
    subsequent = sorted(row["adapter_latency_ms"] for row in results[1:])
    return {
        "summary": aggregate_metrics(results),
        "review_states": dict(Counter(row["adjudication_state"] for row in queries)),
        "by_subject": aggregate_by(results, ("subject",)),
        "by_reasoning_type": aggregate_by(results, ("reasoning_type",)),
        "latency_ms": {
            "cold_first": results[0]["adapter_latency_ms"], "warm_count": len(subsequent),
            "warm_p50": median(subsequent) if subsequent else None,
            "warm_p95": subsequent[ceil(.95 * len(subsequent)) - 1] if subsequent else None,
        },
        "index_setup_ms": adapter.index_ms, "index_source": adapter.index_source,
        "model_revisions": adapter.model_revisions, "vector_bytes": adapter.vector_bytes,
        "process_rss_before_bytes": before, "process_rss_after_bytes": after,
        "per_query": results,
    }


def lexical_shortlist(queries, pages, depth):
    """Preselect candidates without using labels, then retain query-level scopes."""
    adapter = ExperimentAdapter(pages, mode="bm25", model="minilm", weights=(1, 1),
                                depth=depth, max_results=depth, rerank=False)
    ranks, latency = {}, []
    for row in queries:
        start = perf_counter()
        ranks[row["query_id"]] = set(adapter.rank(row))
        latency.append((perf_counter() - start) * 1000)
    selected = {page for ranking in ranks.values() for page in ranking}
    if not selected:
        raise ValueError("BM25 shortlist is empty across the selected queries")
    return ({page: scope for page, scope in pages.items() if page in selected}, ranks,
            {"cold_first": latency[0], "warm_p50": median(latency[1:]) if len(latency) > 1 else None,
             "index_setup_ms": adapter.index_ms})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--map", type=Path, default=BASE_MAP)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("bm25", "dense", "hybrid"), required=True)
    parser.add_argument("--model", choices=tuple(MODELS), default="minilm")
    parser.add_argument("--revision")
    parser.add_argument("--depth", type=int, default=30)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--weights", type=float, nargs=2, default=(1.0, 1.0))
    parser.add_argument("--rerank", action="store_true")
    parser.add_argument("--grade", type=int, choices=(11, 12))
    parser.add_argument("--subject", choices=("Physics", "Chemistry", "Mathematics"))
    parser.add_argument("--cpu-threads", type=int, help="Limit PyTorch CPU threads for a measured run")
    parser.add_argument("--lexical-shortlist", type=int,
                        help="Encode only the union of each query's top BM25 pages for a separate dense reranking pilot")
    args = parser.parse_args()
    if not args.output.resolve().is_relative_to(RESEARCH_DIR.resolve()) or args.output.exists():
        parser.error("Use a new output path under data/corpus-intelligence/")
    dataset = args.dataset.resolve()
    if (not dataset.is_relative_to((RESEARCH_DIR.parent / "evaluation").resolve())
            or "test" in dataset.stem.casefold()):
        parser.error("Use an explicit development dataset under data/evaluation/")
    if not 5 <= args.top_k <= args.depth or any(not isfinite(w) or w < 0 for w in args.weights) or not any(args.weights):
        parser.error("Require top-k >= 5, depth >= top-k, and at least one positive finite fusion weight")
    if args.cpu_threads is not None and args.cpu_threads < 1:
        parser.error("CPU threads must be positive")
    if args.lexical_shortlist is not None and (args.mode != "dense" or args.lexical_shortlist < args.top_k):
        parser.error("Lexical shortlisting requires dense mode and a shortlist at least as large as top-k")
    try:
        rows = load_jsonl(dataset)
        if not rows or any(row.get("split") != "development" for row in rows):
            raise ValueError("A development-only dataset is required")
        validate_dataset(rows)
        rows = [row for row in rows if (args.grade is None or row["grade"] == args.grade)
                and (args.subject is None or row["subject"] == args.subject)]
        if not rows:
            raise ValueError("No development queries match the requested stratum")
        corpus_hash = sha256_file(CORPUS)
        if any(row["corpus_snapshot"] != f"sha256:{corpus_hash}" for row in rows):
            raise ValueError("Dataset and corpus fingerprints differ")
        if args.map.resolve() != BASE_MAP.resolve():
            verify_staged_map(args.map)
        pages = research_pages(args.map, protected_pages())
        strata = {(row["grade"], row["subject"]) for row in rows}
        pages = {page: scope for page, scope in pages.items() if scope in strata}
        if any(judgment["page_id"] not in pages for row in rows for judgment in row["judgments"]):
            raise ValueError("Dataset contains judgments outside the research allowlist")
        if args.cpu_threads is not None:
            import torch

            torch.set_num_threads(args.cpu_threads)
        shortlist = shortlist_timing = None
        if args.lexical_shortlist is not None:
            pages, shortlist, shortlist_timing = lexical_shortlist(rows, pages, args.lexical_shortlist)
        adapter = ExperimentAdapter(pages, mode=args.mode, model=args.model, weights=args.weights,
                                    depth=args.depth, max_results=args.top_k, rerank=args.rerank,
                                    revision=args.revision, query_candidates=shortlist)
        cutoffs = (5, 10) if args.top_k >= 10 else (5,)
        payload = report(rows, adapter, cutoffs) | {
            "cutoffs": cutoffs, "dataset_sha256": sha256_file(dataset), "corpus_sha256": corpus_hash,
            "map_sha256": sha256_file(args.map),
            "lexical_prefilter_latency_ms": shortlist_timing,
            "config": {"mode": args.mode, "dense_model": args.model if args.mode != "bm25" else None,
                       "candidate_depth": args.depth, "rrf_weights": args.weights,
                       "reranker": RERANKER if args.rerank else None, "top_k": args.top_k,
                       "grade": args.grade, "subject": args.subject, "cpu_threads": args.cpu_threads,
                       "eligible_pages": len(pages), "lexical_shortlist": args.lexical_shortlist},
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, allow_nan=False)
    except (ValueError, OSError, ImportError) as exc:
        parser.error(str(exc))
    print(args.output)


if __name__ == "__main__":
    main()
