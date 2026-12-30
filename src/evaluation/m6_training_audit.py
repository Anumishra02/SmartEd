"""Analyze saved weak-training checkpoints on CPU without updating parameters."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from random import Random

import numpy as np

from corpus.audit import CORPUS, review_catalog, verify_staged_map
from rag.retriever import iter_eligible_json_rows
from .contracts import sha256_file
from .m5_retrieval import MODEL_REVISIONS, paired_interval
from .m6_review import read, write
from .pcm_bench import private_path
from .research_retrieval import DENSE, snapshot
from .silver_development import METHOD, verified_rows
from .train_retriever import training_examples
from .weak_pilot import BASE, compare_encoder, training_batches
from .weak_training import prepare


def distribution(values):
    return {"n": len(values), "mean": float(np.mean(values)),
            "quantiles_10_50_90": np.quantile(values, [.1, .5, .9]).tolist()}


def audit_margins(queries, texts, encoder, max_length, temperature):
    passed = {}
    distinct_texts = list(dict.fromkeys([q for q, _, _ in queries] + list(texts.values())))
    vectors = dict(zip(distinct_texts, encoder.encode(distinct_texts, batch_size=16, normalize_embeddings=True,
                                                       show_progress_bar=False), strict=True))
    for q, positive, negative in queries:
        left, right = texts[positive], texts[negative]
        scores = [float(vectors[q] @ vectors[left]), float(vectors[q] @ vectors[right]), float(vectors[left] @ vectors[right])]
        margin = scores[0] - scores[1]
        passed[q, positive, negative] = {"positive_similarity": scores[0], "negative_similarity": scores[1],
                                         "positive_negative_similarity": scores[2], "margin": margin,
                                         "pair_loss": float(np.logaddexp(0, -margin / temperature))}
    lengths = {page: len(ids) for page, ids in zip(texts, encoder.tokenizer(
        list(texts.values()), truncation=False, verbose=False)["input_ids"], strict=True)}
    return passed, {
        "max_length": max_length, "unique_pages": len(texts),
        "unique_pages_truncated": sum(length > max_length for length in lengths.values()),
        "positive_rows_truncated": sum(lengths[pos] > max_length for _, pos, _ in queries),
        "negative_rows_truncated": sum(lengths[neg] > max_length for _, _, neg in queries),
    }


def main():
    import torch
    from sentence_transformers import SentenceTransformer

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "map", "pilot", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        dataset, pilot, output = map(private_path, (args.dataset, args.pilot, args.output))
        if output.exists():
            raise FileExistsError(output)
        verify_staged_map(args.map)
        receipt, rows = verified_rows(dataset)
        previous = read(pilot / "report.json")
        if (previous["annotation_method"] != METHOD or previous["dataset_sha256"] != sha256_file(dataset)
                or receipt["staged_map_sha256"] != sha256_file(args.map)
                or previous["page_map_sha256"] != receipt["staged_map_sha256"]
                or previous["base_revision"] != MODEL_REVISIONS["minilm"]):
            raise ValueError("Use the matching saved weak pilot and development release")
        groups, triplets, train_texts = prepare(rows)
        evaluation = groups["development_eval"]
        validation_examples = training_examples(evaluation)
        ids = {page for _, pos, neg in validation_examples for page in (pos, neg)}
        with CORPUS.open("rb") as src:
            eval_texts = {row["page_id"]: row["text"] for _, row in iter_eligible_json_rows(src, ids)}
        if eval_texts.keys() != ids or set(eval_texts) & set(train_texts):
            raise ValueError("Missing or overlapping passages in training and development")
        catalog = review_catalog(args.map)
        eval_chapters = {row["chapter_id"] for row in evaluation}
        pages = {page: (catalog.chapters[item["chapter_id"]]["grade"], catalog.chapters[item["chapter_id"]]["subject"])
                 for page, item in catalog.pages.items() if item["chapter_id"] in eval_chapters}
        with DENSE.open("rb") as src:
            chunks = [row for _, row in iter_eligible_json_rows(src, set(pages))]
        queries = {"weak_train": training_examples(groups["weak_train"]), "development_eval": validation_examples}
        by_query = {row["query"]: row for row in rows}
        hp = previous["hyperparameters"]
        rng = Random(hp["seed"])
        schedules = [[item for batch in training_batches(groups["weak_train"], rng) for item in batch]
                     for _ in previous["history"]]
        checkpoints = {"pretrained": snapshot(BASE, MODEL_REVISIONS["minilm"]),
                       **{f'epoch-{row["epoch"]}': pilot / f'epoch-{row["epoch"]}' for row in previous["history"]}}
        torch.set_num_threads(4)
        results = {}
        for name, path in checkpoints.items():
            model = SentenceTransformer(str(path), device="cpu", local_files_only=True).eval()
            model.max_seq_length = hp["model_max_length"]
            by_split = {}
            for split, texts in (("weak_train", train_texts), ("development_eval", eval_texts)):
                outcomes, truncation = audit_margins(queries[split], texts, model, model.max_seq_length,
                                                      hp["contrastive_temperature"])
                entries = [{"query_id": by_query[q]["query_id"], "chapter_id": by_query[q]["chapter_id"],
                            "subject": by_query[q]["subject"], "positive_page_id": pos, "negative_page_id": neg,
                            **metrics} for (q, pos, neg), metrics in outcomes.items()]
                by_split[split] = {
                    "distributions": {metric: distribution([r[metric] for r in entries])
                                      for metric in ("positive_similarity", "negative_similarity",
                                                     "positive_negative_similarity", "margin", "pair_loss")},
                    "nonpositive_margins": sum(r["margin"] <= 0 for r in entries),
                    "negative_page_reuse": Counter(r["negative_page_id"] for r in entries),
                    "truncation": truncation, "triplets": entries,
                }
            ranking = compare_encoder(model, chunks, pages, evaluation) if name == "epoch-2" else (
                previous["pretrained"] if name == "pretrained" else previous["adapted"])
            results[name] = {"triplet_audit": by_split, "ranking": ranking}
            print(f"Audited {name}", flush=True)
        baseline = results["pretrained"]["ranking"]["per_query"]
        write(output, {
            "annotation_method": METHOD, "optimizer_updates": 0, "pilot_sha256": sha256_file(pilot / "report.json"),
            "dataset_sha256": sha256_file(dataset), "triplets": len(triplets),
            "scheduled_per_epoch": [len(s) for s in schedules], "distinct_scheduled_triplets": len(set().union(*map(set, schedules))),
            "history": previous["history"], "checkpoints": results,
            "paired": {name: paired_interval(baseline, results[name]["ranking"]["per_query"])
                       for name in ("epoch-1", "epoch-2")},
            "split_composition": {split: {
                "chapters": Counter(row["chapter_id"] for row in items),
                "reasoning_types": Counter(row["reasoning_type"] for row in items),
                "families": len({row["question_family"] for row in items}),
            } for split, items in groups.items()},
        })
        print(output)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
