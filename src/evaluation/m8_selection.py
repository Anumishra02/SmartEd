"""Combine fingerprinted development rankings and score blinded source judgments."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from rank_bm25 import BM25Okapi

from corpus.audit import BM25, RESEARCH_DIR, verify_staged_map
from rag.retriever import iter_eligible_json_rows, tokenize
from .contracts import load_jsonl, sha256_file
from .m5_pool import pool_candidates
from .m5_retrieval import MODEL_REVISIONS
from .m6_review import ARMS, decisions, make_packet, read, score, write
from .m7_audit import source_catalog
from .m7_retrieval import dev_inputs
from .pcm_bench import private_path, write_jsonl
from .silver_development import METHOD

METHODS = (*ARMS, "minilm-equation", "bge-sentence")


def combined(args, config):
    path = args.hybrids.resolve()
    if not path.is_relative_to(RESEARCH_DIR.resolve()):
        raise ValueError("Use a private research ranking report")
    hybrid = read(path)
    models = {name: read(private_path(getattr(args, name))) for name in ("minilm", "bge")}
    for report in (hybrid, *models.values()):
        map_hash = report.get("map_sha256") or report.get("page_map_sha256")
        if (report["dataset_sha256"], map_hash) != (config["dataset_sha256"], config["map_sha256"]):
            raise ValueError("Ranking inputs have different dataset or page map fingerprints")
    arms = {key: hybrid["arms"][key] for key in ARMS}
    for raw, key, mode, alias in (("minilm", "minilm", "equation128", "minilm-equation"),
                                   ("bge", "bge-small", "sentence128", "bge-sentence")):
        report = models[raw]
        if not report["strict_encoding_limits"] or report["revision"] != MODEL_REVISIONS[key]:
            raise ValueError("Use the pinned encoder and strict passage limit")
        arms[alias] = report["arms"][mode]
    return arms, hybrid["indexes"]


def carry_decisions(old_bundle, packet):
    old_packet = load_jsonl(old_bundle / "review.jsonl")
    old_labels = load_jsonl(old_bundle / "judgments.jsonl")
    by_id = {item["candidate_id"]: item for item in old_labels}
    existing = {(row["query_id"], page["page_id"]): by_id[page["candidate_id"]]
                for row in old_packet for page in row["candidates"]}
    return [existing[row["query_id"], p["page_id"]] | {"candidate_id": p["candidate_id"],
                                                        "provenance": "milestone6_ai_assisted"}
            for row in packet for p in row["candidates"] if (row["query_id"], p["page_id"]) in existing]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("packet", "score"))
    for name in ("dataset", "map", "hybrids", "minilm", "bge", "bundle", "previous-review"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--score-name", default="results.json")
    args = parser.parse_args()
    try:
        dataset, bundle, previous = map(private_path, (args.dataset, args.bundle, args.previous_review))
        questions, scope, _ = dev_inputs(dataset, args.map)
        config = {"dataset_sha256": sha256_file(dataset), "map_sha256": sha256_file(args.map),
                  "annotation_method": METHOD}
        arms, indexes = combined(args, config)
        rankings = {key: arm["per_query"] for key, arm in arms.items()}
        pooled = {row["query_id"]: row for row in pool_candidates(questions, rankings)}
        previous_manifest = read(previous / "manifest.json")
        if (previous_manifest["dataset_sha256"] != config["dataset_sha256"]
                or previous_manifest["staged_map_sha256"] != config["map_sha256"]
                or previous_manifest["packet_sha256"] != sha256_file(previous / "review.jsonl")):
            raise ValueError("The prior review must match the declared sources")
        plan = [{**item, "depth": 5} for item in previous_manifest["plan"]]
        packet_path = bundle / "review.jsonl"
        if args.operation == "packet":
            catalog = source_catalog(verify_staged_map(args.map), args.map, {row["chapter_id"] for row in questions})
            sources = {p["page_id"]: p | {"grade": scope[p["page_id"]][0], "subject": scope[p["page_id"]][1]}
                       for p in catalog.values() if p["page_id"] in scope}
            packet = make_packet(questions, pooled, plan, sources)
            carried = carry_decisions(previous, packet)
            seen = {row["candidate_id"] for row in carried}
            bundle.mkdir(exist_ok=False)
            write_jsonl(packet_path, packet)
            write_jsonl(bundle / "carried.jsonl", carried)
            write_jsonl(bundle / "new-review.jsonl", [row | {"candidates": [
                p for p in row["candidates"] if p["candidate_id"] not in seen]} for row in packet])
            write(bundle / "manifest.json", config | {"packet_sha256": sha256_file(packet_path),
                "carried_sha256": sha256_file(bundle / "carried.jsonl"),
                "previous_judgments_sha256": sha256_file(previous / "judgments.jsonl"),
                "cohort": plan})
        else:
            if Path(args.score_name).name != args.score_name or not args.score_name.endswith(".json"):
                raise ValueError("Use a JSON filename within the private bundle")
            receipt = read(bundle / "manifest.json")
            if (any(receipt[k] != v for k, v in config.items())
                    or receipt["packet_sha256"] != sha256_file(packet_path)
                    or receipt["carried_sha256"] != sha256_file(bundle / "carried.jsonl")):
                raise ValueError("Review receipt changed")
            packet = load_jsonl(packet_path)
            for row in packet:
                expected = {p["page_id"] for p in pooled[row["query_id"]]["candidates"] if min(p["ranks"].values()) <= 5}
                if expected != {page["page_id"] for page in row["candidates"]}:
                    raise ValueError("Fresh top-five union differs from the reviewed packet")
            merged = load_jsonl(bundle / "carried.jsonl") + load_jsonl(bundle / "new-judgments.jsonl")
            reviewed = decisions(packet, load_jsonl(previous / "answers.jsonl"), merged)
            runs, paired = score({q["query_id"]: q for q in questions}, rankings, rankings, reviewed, pooled, METHODS)
            with BM25.open("rb") as stream:
                terms = [tokenize(row["text"]) for _, row in iter_eligible_json_rows(stream, set(scope))]
            lexical = BM25Okapi(terms)
            lexical_bytes = len(json.dumps({"idf": lexical.idf, "doc_freqs": lexical.doc_freqs,
                "doc_len": lexical.doc_len, "avgdl": lexical.avgdl}, ensure_ascii=False,
                separators=(",", ":")).encode())
            index = {"bm25": {"chunks": len(terms), "token_occurrences": sum(map(len, terms)),
                               "vocabulary": len(lexical.idf), "lexical_compact_json_bytes": lexical_bytes,
                               "rss_after_bytes": indexes["bm25"]["rss_after_bytes"]}}
            for name, dense in (("bm25-minilm-rrf", "minilm"), ("bm25-bge-rrf", "bge-small")):
                index[name] = {**index["bm25"], "dense_vector_bytes": indexes[dense]["vector_bytes"],
                               "rss_after_bytes": indexes[dense]["rss_after_bytes"]}
            for name in ("minilm-equation", "bge-sentence"):
                index[name] = {key: arms[name][key] for key in ("segments", "vectors_bytes", "process_rss_bytes")}
            write(bundle / args.score_name, config | {
                "input_rankings": {key: sha256_file(getattr(args, key)) for key in ("hybrids", "minilm", "bge")},
                "review_sha256": sha256_file(bundle / "new-judgments.jsonl"),
                "judgment_counts": Counter(x["label"] for x in merged),
                "new_judgments": len(load_jsonl(bundle / "new-judgments.jsonl")),
                "full_cohort_original": {key: arm["summary"] for key, arm in arms.items()},
                "index": index, "runs": runs, "paired": paired,
            })
        print(bundle)
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
