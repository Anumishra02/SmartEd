"""Run a small, separately governed CPU weak-supervision bi-encoder experiment."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import platform
from random import Random
from time import perf_counter

import numpy as np

from corpus.audit import CORPUS, review_catalog, verify_staged_map
from rag.retriever import iter_eligible_json_rows
from .contracts import sha256_file
from .m5_retrieval import MODEL_REVISIONS, measured, paired_interval, query_result, summarize
from .pcm_bench import private_path
from .research_retrieval import DENSE, ranked_pages, rss, snapshot
from .silver_development import METHOD, verified_rows
from .train_retriever import embed_training_batch, training_examples
from .weak_training import prepare

BASE = "sentence-transformers/all-MiniLM-L6-v2"
SEED = 351
BATCH = 4
EPOCHS = 2
LEARNING_RATE = 1e-5
MAX_LENGTH = 128
FAMILY_CAP = 2


def supervision_gate(groups, triplets):
    supported = {item["query_id"] for item in triplets}
    rows = [row for row in groups["weak_train"] if row["query_id"] in supported]
    if supported != {row["query_id"] for row in rows}:
        raise ValueError("Weak supervision includes a question outside the training split")
    families = {row["question_family"] for row in rows if row["query_id"].startswith("M5-")}
    coverage = {row["chapter_id"] for row in rows}
    subjects = {row["subject"] for row in rows}
    if (len(supported) < 36 or len(families) < 12 or len(coverage) < 6
            or subjects != {"Physics", "Chemistry", "Mathematics"}):
        raise ValueError("Weak supervision pilot needs 36 verified questions, 12 new families, six chapters, and all subjects")
    return {"verified_training_queries": len(supported), "new_question_families": len(families),
            "training_chapters": len(coverage), "verified_triplets": len(triplets)}


def training_batches(rows, rng):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["question_family"].casefold()].extend(training_examples([row]))
    selected = []
    for examples in grouped.values():
        rng.shuffle(examples)
        selected.extend(examples[:FAMILY_CAP])
    rng.shuffle(selected)
    return [selected[offset:offset+BATCH] for offset in range(0, len(selected), BATCH)]


def compare_encoder(model, chunks, pages, questions):
    model.eval()
    before = rss()
    vectors, elapsed = measured(lambda: model.encode(
        [chunk["text"] for chunk in chunks], batch_size=32, normalize_embeddings=True,
        convert_to_numpy=True, show_progress_bar=False))
    after = rss()
    if not np.isfinite(vectors).all() or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-4):
        raise ValueError("Passage embeddings must be finite and unit-normalized")
    outcomes = []
    # Exclude one model warmup from the per-query times.
    model.encode(["synthetic warmup"], normalize_embeddings=True, show_progress_bar=False)
    for row in questions:
        scope = {key for key, value in pages.items() if value == (row["grade"], row["subject"])}

        def rank():
            query = model.encode([row["query"]], normalize_embeddings=True, show_progress_bar=False)[0]
            return ranked_pages(chunks, vectors @ query, scope)

        result, latency = measured(rank)
        outcomes.append(query_result(row, result, latency))
    return {"index_encode_ms": elapsed, "vectors_bytes": vectors.nbytes, "rss_before_bytes": before,
            "rss_after_bytes": after, "summary": summarize(outcomes), "per_query": outcomes}


def main():
    import torch
    from sentence_transformers import SentenceTransformer

    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("dataset", "map", "output-dir"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--execute-weak-pilot", action="store_true", required=True,
                        help="Authorize the separate weak-supervision CPU pilot")
    args = parser.parse_args()
    try:
        dataset, output = map(private_path, (args.dataset, args.output_dir))
        if output.exists():
            raise FileExistsError(output)
        verify_staged_map(args.map)
        manifest, rows = verified_rows(dataset)
        if manifest["staged_map_sha256"] != sha256_file(args.map):
            raise ValueError("The dataset must use the fingerprinted staged map")
        groups, triplets, texts = prepare(rows)
        gate = supervision_gate(groups, triplets)
        torch.set_num_threads(4)
        torch.manual_seed(SEED)
        rng = Random(SEED)
        local = snapshot(BASE, MODEL_REVISIONS["minilm"])
        pretrained = SentenceTransformer(str(local), device="cpu", local_files_only=True)
        pretrained.max_seq_length = MAX_LENGTH
        model = SentenceTransformer(str(local), device="cpu", local_files_only=True)
        model.max_seq_length = MAX_LENGTH
        optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE)

        catalog = review_catalog(args.map)
        questions = groups["development_eval"]
        evaluation_chapters = {q["chapter_id"] for q in questions}
        pages = {key: (catalog.chapters[item["chapter_id"]]["grade"], catalog.chapters[item["chapter_id"]]["subject"])
                 for key, item in catalog.pages.items() if item["chapter_id"] in evaluation_chapters}
        evaluation_triplets = training_examples(questions)
        if not evaluation_triplets:
            raise ValueError("Predeclare an independent development monitoring set")
        validation_ids = {key for _, pos, neg in evaluation_triplets for key in (pos, neg)}
        if not validation_ids <= pages.keys() or set(texts).intersection(pages):
            raise ValueError("Training and evaluation evidence must be physically disjoint")
        with CORPUS.open("rb") as source:
            validation_text = {row["page_id"]: row["text"]
                               for _, row in iter_eligible_json_rows(source, validation_ids)}
        with DENSE.open("rb") as source:
            chunks = [row for _, row in iter_eligible_json_rows(source, set(pages))]
        if not chunks:
            raise ValueError("No eligible development chunks")
        output.mkdir(parents=True, exist_ok=False)
        history, best, best_path, steps = [], float("inf"), None, 0

        def pack(batch, passage_texts):
            return [(q, passage_texts[pos], passage_texts[neg]) for q, pos, neg in batch]

        def val_loss():
            model.eval()
            with torch.no_grad():
                values = []
                for offset in range(0, len(evaluation_triplets), BATCH):
                    batch = evaluation_triplets[offset:offset+BATCH]
                    loss = float(embed_training_batch(model, pack(batch, validation_text), "", ""))
                    values.extend([loss] * len(batch))
            return float(np.mean(values))

        initial = val_loss()
        for i in range(1, EPOCHS + 1):
            model.train()
            values = []
            started = perf_counter()
            for batch in training_batches(groups["weak_train"], rng):
                optimizer.zero_grad()
                loss = embed_training_batch(model, pack(batch, texts), "", "")
                if not torch.isfinite(loss):
                    raise ValueError("Nonfinite training loss")
                loss.backward()
                optimizer.step()
                steps += 1
                values.extend([float(loss.detach())] * len(batch))
            training_time = perf_counter() - started
            valid = val_loss()
            if not np.isfinite(valid):
                raise ValueError("Nonfinite validation loss")
            candidate = output / f"epoch-{i}"
            model.save_pretrained(str(candidate))
            history.append({"epoch": i, "optimization_seconds": training_time, "train_loss": float(np.mean(values)),
                            "validation_loss": valid, "optimizer_steps_cumulative": steps})
            if valid < best:
                best, best_path = valid, candidate
            else:
                print("Stopped after one non-improving validation epoch.", flush=True)
                break
            print(f"Weak pilot epoch {i}: {steps} optimizer steps, dev loss {valid:.5f}", flush=True)
        trained = SentenceTransformer(str(best_path), device="cpu", local_files_only=True)
        trained.max_seq_length = MAX_LENGTH
        before = compare_encoder(pretrained, chunks, pages, questions)
        print("Matched pretrained evaluation complete", flush=True)
        after = compare_encoder(trained, chunks, pages, questions)
        payload = {
            "workflow": "weakly_supervised_exploratory", "annotation_method": METHOD,
            "gold_release_eligible": False, "dataset_sha256": sha256_file(dataset),
            "page_map_sha256": sha256_file(args.map), "base_model": BASE, "base_revision": local.name,
            "hardware": {"platform": platform.platform(), "processor": platform.processor(), "device": "cpu", "threads": 4},
            "hyperparameters": {"seed": SEED, "batch": BATCH, "learning_rate": LEARNING_RATE,
                                "epoch_limit": EPOCHS, "model_max_length": MAX_LENGTH, "family_cap_per_epoch": FAMILY_CAP,
                                "contrastive_temperature": .05, "optimizer": "AdamW"},
            "readiness": gate, "optimizer_steps": steps, "validation_triplet_count": len(evaluation_triplets),
            "initial_validation_loss": initial, "history": history, "selected_checkpoint": best_path.name,
            "checkpoint_bytes": sum(p.stat().st_size for p in best_path.rglob("*") if p.is_file()),
            "pretrained": before, "adapted": after,
            "paired_ndcg_delta": paired_interval(before["per_query"], after["per_query"]),
        }
        (output / "report.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(output / "report.json")
    except (OSError, ValueError, KeyError, ImportError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
