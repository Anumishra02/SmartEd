"""Evaluate query-independent page segmentation with pinned CPU encoders."""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np

from corpus.audit import CORPUS, review_catalog, verify_staged_map
from rag.retriever import iter_eligible_json_rows
from .contracts import sha256_file
from .m5_retrieval import MODEL_REVISIONS, describe_latency, evaluation_rows, measured, paired_interval, query_result, summarize
from .m6_review import write
from .m7_chunks import CONFIGS, passages, token_offsets
from .pcm_bench import private_path
from .research_retrieval import MODELS, rss, snapshot
from .silver_development import METHOD, verified_rows


def dev_inputs(dataset, page_map):
    receipt, rows = verified_rows(dataset)
    verify_staged_map(page_map)
    if sha256_file(page_map) != receipt["staged_map_sha256"]:
        raise ValueError("Use the fingerprinted staged map")
    questions = evaluation_rows(rows)
    chapters = {row["chapter_id"] for row in questions}
    catalog = review_catalog(page_map)
    scope = {page: (catalog.chapters[item["chapter_id"]]["grade"], catalog.chapters[item["chapter_id"]]["subject"])
             for page, item in catalog.pages.items() if item["chapter_id"] in chapters}
    with CORPUS.open("rb") as stream:
        texts = {item["page_id"]: item["text"] for _, item in iter_eligible_json_rows(stream, set(scope))}
    if texts.keys() != scope.keys():
        raise ValueError("A scoped page is missing its indexed text")
    return questions, scope, texts


def build_segments(tokenizer, texts, modes, max_length):
    sizes = {mode: (max_length if mode == "head_long" else 128) - tokenizer.num_special_tokens_to_add()
             for mode in modes}
    result = {mode: [] for mode in modes}
    for page, source in texts.items():
        offsets = token_offsets(tokenizer, source)
        for mode, capacity in sizes.items():
            result[mode].extend(passages(page, source, offsets, mode, capacity))
    return result


def encode_index(encoder, segments):
    # Padding length follows batch order, so group similar lengths within each index.
    unique = sorted({p.text for group in segments.values() for p in group}, key=lambda t: (len(t), t))
    vectors = encoder.encode(unique, batch_size=16, normalize_embeddings=True, show_progress_bar=True)
    if not np.isfinite(vectors).all() or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-4):
        raise ValueError("Expected finite unit-normalized passage vectors")
    return {text: vector for text, vector in zip(unique, vectors, strict=True)}


def score_index(questions, scope, encoder, segments, encoded, prefix):
    by_scope = defaultdict(list)
    for passage in segments:
        by_scope[scope[passage.page_id]].append(passage)
    allocations = {}
    for key, group in by_scope.items():
        pages = sorted({passage.page_id for passage in group})
        indices = {page: index for index, page in enumerate(pages)}
        allocations[key] = (pages, group, np.asarray([indices[p.page_id] for p in group]),
                            np.stack([encoded[p.text] for p in group]))
    index_bytes = sum(matrix.nbytes for _, _, _, matrix in allocations.values())
    result = []
    encoder.encode([prefix + "Synthetic warm up"], normalize_embeddings=True, show_progress_bar=False)
    for row in questions:
        pages, group, indices, matrix = allocations[row["grade"], row["subject"]]
        start = perf_counter()
        embedding = encoder.encode([prefix + row["query"]], normalize_embeddings=True, show_progress_bar=False)[0]
        similarities = matrix @ embedding
        maxima = np.full(len(pages), -np.inf, dtype=similarities.dtype)
        np.maximum.at(maxima, indices, similarities)
        leading = np.argsort(-maxima, kind="stable")[:10]
        ranking = [pages[i] for i in leading]
        elapsed = (perf_counter() - start) * 1000
        winners = {}
        for p, similarity in zip(group, similarities, strict=True):
            if p.page_id in ranking and (p.page_id not in winners or similarity > winners[p.page_id][0]):
                winners[p.page_id] = similarity, p
        result.append(query_result(row, ranking, elapsed) | {
            "best_passage_per_page": {page: [p.start, p.end] for page, (_, p) in winners.items()},
        })
    return {"segments": len(segments), "vectors_bytes": index_bytes, "process_rss_bytes": rss(),
            "latency_by_subject": {subject: describe_latency([r["query_latency_ms"] for r in result if r["subject"] == subject])
                                   for subject in sorted({r["subject"] for r in result})},
            "summary": summarize(result), "per_query": result}


def main():
    import torch
    from sentence_transformers import SentenceTransformer

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "map", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--model", choices=tuple(MODEL_REVISIONS), required=True)
    parser.add_argument("--mode", choices=CONFIGS, action="append",
                        help="Run only these passage modes. The default is the complete ablation.")
    args = parser.parse_args()
    try:
        dataset, output = map(private_path, (args.dataset, args.output))
        if output.exists():
            raise FileExistsError(output)
        queries, scope, texts = dev_inputs(dataset, args.map)
        model_id, prefix, _ = MODELS[args.model]
        torch.set_num_threads(4)
        encoder = SentenceTransformer(str(snapshot(model_id, MODEL_REVISIONS[args.model])),
                                      local_files_only=True, device="cpu").eval()
        max_length = encoder.max_seq_length
        segments = build_segments(encoder.tokenizer, texts, args.mode or CONFIGS, max_length)
        encoder.max_seq_length = 128
        short_indexes = {mode: chunks for mode, chunks in segments.items() if mode != "head_long"}
        short_vectors, short_ms = measured(lambda: encode_index(encoder, short_indexes)) if short_indexes else ({}, 0)
        encoder.max_seq_length = max_length
        long_vectors, long_ms = measured(lambda: encode_index(encoder, {"head_long": segments["head_long"]})) if "head_long" in segments else ({}, 0)
        arms = {}
        for mode, chunks in segments.items():
            encoder.max_seq_length = 128
            encoded = long_vectors if mode == "head_long" else short_vectors
            arms[mode] = score_index(queries, scope, encoder, chunks, encoded, prefix)
            print(f"Scored {args.model} {mode}", flush=True)
        if "head128" in arms:
            for arm in arms.values():
                arm["paired_ndcg_vs_head128"] = paired_interval(arms["head128"]["per_query"], arm["per_query"])
        write(output, {"annotation_method": METHOD, "dataset_sha256": sha256_file(dataset),
                       "map_sha256": sha256_file(args.map), "model_id": model_id,
                       "revision": MODEL_REVISIONS[args.model], "model_max_length": max_length,
                       "pages": len(texts), "queries": len(queries),
                       "strict_encoding_limits": True,
                       "unique_encoded_segments": len(short_vectors) + len(long_vectors),
                       "encode_ms_all_indexes": short_ms + long_ms, "arms": arms})
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
