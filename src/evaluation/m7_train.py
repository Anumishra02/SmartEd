"""Run paired, CPU-only weak supervision on a versioned corrected training audit."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
from pathlib import Path
from random import Random
from time import perf_counter

import numpy as np

from corpus.audit import CORPUS, review_catalog
from rag.retriever import iter_eligible_json_rows
from .contracts import load_jsonl, sha256_file
from .m5_retrieval import MODEL_REVISIONS, paired_interval
from .m6_review import read, write
from .m7_audit import retains
from .m7_chunks import centered_passage, token_offsets
from .m7_retrieval import build_segments, dev_inputs, encode_index, score_index
from .pcm_bench import private_path
from .research_retrieval import snapshot
from .silver_development import METHOD, verified_rows
from .train_retriever import embed_training_batch, training_examples
from .weak_pilot import BASE

SEEDS = (351, 617)
LEARNING_RATE = 1e-5
BATCH_SIZE = 4
MAX_LENGTH = 128
FAMILY_CAP = 2
ARMS = {"negative_repair": "head128", "negative_and_passage_repair": "equation128"}


def checked_rows(correction_dir, dataset, page_map, originals, catalog):
    audit = correction_dir / "source-audit.jsonl"
    manifest = read(correction_dir / "manifest.json")
    if (manifest["annotation_method"] != METHOD or manifest["partition"] != "weak_train"
            or manifest["dataset_sha256"] != sha256_file(dataset) or manifest["map_sha256"] != sha256_file(page_map)
            or sha256_file(audit) != manifest["audit_sha256"] or manifest["gold_release_eligible"]):
        raise ValueError("Training requires the fingerprinted weak-training audit")
    by_id = {row["query_id"]: row for row in originals if row["development_partition"] == "weak_train"}
    rows = load_jsonl(audit)
    if len(rows) != len(by_id) or {r["query_id"] for r in rows} != set(by_id):
        raise ValueError("Training audit does not cover the original cohort")
    for row in rows:
        if row["annotation_method"] != METHOD or row["chapter_id"] != by_id[row["query_id"]]["chapter_id"]:
            raise ValueError("Corrected data must remain within its original training chapter")
        for role, label in (("positive", "direct"), ("negative", "irrelevant")):
            item = row[role]
            if catalog.pages[item["page_id"]]["chapter_id"] != row["chapter_id"] or (row["eligible"] and item["label"] != label):
                raise ValueError("Corrected evidence must belong to the declared split and role")
    eligible = [row for row in rows if row["eligible"]]
    if not eligible or len({r["subject"] for r in eligible}) != 3:
        raise ValueError("Audited eligible examples must cover all three subjects")
    return eligible


def schedules(rows, seed):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["reviewed_question_family"]].append(row)
    rng = Random(seed)
    selection = [row for group in grouped.values() for row in rng.sample(group, min(FAMILY_CAP, len(group)))]
    rng.shuffle(selection)
    return [selection[start:start + BATCH_SIZE] for start in range(0, len(selection), BATCH_SIZE)]


def pack_training(rows, texts, tokenizer, centered):
    by_id = {}
    budget = MAX_LENGTH - tokenizer.num_special_tokens_to_add()
    for row in rows:
        pair = []
        for role in ("positive", "negative"):
            item = row[role]
            page = item["page_id"]
            text = texts[page]
            span = (item["text_start"], item["text_end"])
            if hashlib.sha256(text.encode()).hexdigest() != item["text_sha256"] or not 0 <= span[0] < span[1] <= len(text):
                raise ValueError("Corrected evidence span does not match the fingerprinted text")
            if centered:
                passage = centered_passage(page, text, token_offsets(tokenizer, text), span, budget)
                if not retains(tokenizer, passage, item, MAX_LENGTH):
                    raise ValueError("Centered training lost its checked anchor")
                text = passage.text
            pair.append(text)
        by_id[row["query_id"]] = row["query"], pair[0], pair[1]
    return by_id


def validation_loss(model, values):
    import torch

    model.eval()
    losses = []
    with torch.no_grad():
        for start in range(0, len(values), BATCH_SIZE):
            batch = values[start:start + BATCH_SIZE]
            loss = float(embed_training_batch(model, batch, "", ""))
            losses.extend([loss] * len(batch))
    return float(np.mean(losses))


def comparison(runs, baseline):
    def ndcg(arm):
        return arm["summary"]["answerable"]["metrics"]["ndcg_at_5"]["value"]

    pretrained_ndcg = max(ndcg(arm) for arm in baseline["arms"].values())
    compared = [run | {"paired_ndcg_vs_matched_pretrained": paired_interval(
        baseline["arms"][run["inference_mode"]]["per_query"], run["ranking"]["per_query"])} for run in runs]
    deltas = {arm: [run["paired_ndcg_vs_matched_pretrained"]["mean_delta"]
                    for run in compared if run["arm"] == arm] for arm in ARMS}
    # Development ranking must improve on both seeds and beat the best frozen MiniLM configuration.
    candidates = [run for run in compared if len(deltas[run["arm"]]) == len(SEEDS)
                  and min(deltas[run["arm"]]) > 0 and ndcg(run["ranking"]) > pretrained_ndcg]
    selected = max(candidates, key=lambda run: ndcg(run["ranking"]), default=None)
    return {"runs": compared, "paired_point_deltas_by_arm": deltas,
            "best_pretrained_minilm_ndcg": pretrained_ndcg,
            "selected_checkpoint": selected["checkpoint"] if selected else "pretrained"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "map", "corrections", "baseline", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--execute-cpu", action="store_true")
    operation.add_argument("--prior-results", type=Path, help="Compare recorded 128-token runs to strict baselines without updating weights")
    args = parser.parse_args()
    try:
        dataset, corrections, base_report, output = map(private_path,
                                                        (args.dataset, args.corrections, args.baseline, args.output_dir))
        if output.exists():
            raise FileExistsError(output)
        queries, scope, evaluation_text = dev_inputs(dataset, args.map)
        _, originals = verified_rows(dataset)
        rows = checked_rows(corrections, dataset, args.map, originals, review_catalog(args.map))
        baseline = read(base_report)
        if (baseline["dataset_sha256"] != sha256_file(dataset) or baseline["map_sha256"] != sha256_file(args.map)
                or baseline["revision"] != MODEL_REVISIONS["minilm"] or not baseline.get("strict_encoding_limits")):
            raise ValueError("Use a matched pretrained MiniLM report with strict token limits")
        provenance = {
            "annotation_method": METHOD, "gold_release_eligible": False, "dataset_sha256": sha256_file(dataset),
            "map_sha256": sha256_file(args.map), "correction_manifest_sha256": sha256_file(corrections / "manifest.json"),
        }
        if args.prior_results:
            prior_path = private_path(args.prior_results)
            prior = read(prior_path)
            if any(prior.get(key) != value for key, value in provenance.items()) or prior["hyperparameters"]["max_length"] != MAX_LENGTH:
                raise ValueError("Saved training run used different evidence or token limits")
            expected_runs = {(arm, seed) for arm in ARMS for seed in SEEDS}
            if len(prior["runs"]) != len(expected_runs) or {(r["arm"], r["seed"]) for r in prior["runs"]} != expected_runs:
                raise ValueError("Saved training run does not contain the required paired arms and seeds")
            for run in prior["runs"]:
                if (ARMS[run["arm"]] != run["inference_mode"] or
                        sha256_file(prior_path.parent / run["checkpoint"] / "model.safetensors") != run["model_sha256"]):
                    raise ValueError("Saved training checkpoint or inference configuration changed")
            output.mkdir(exist_ok=False)
            write(output / "report.json", prior | comparison(prior["runs"], baseline) | {
                "baseline_sha256": sha256_file(base_report), "prior_training_report_sha256": sha256_file(prior_path),
                "optimizer_updates_in_recomparison": 0,
            })
            return
        import torch
        from sentence_transformers import SentenceTransformer

        train_ids = {row[role]["page_id"] for row in rows for role in ("positive", "negative")}
        validation = training_examples(queries)
        valid_ids = {page for _, pos, neg in validation for page in (pos, neg)}
        if train_ids & scope.keys() or not valid_ids <= evaluation_text.keys():
            raise ValueError("Training and development passages must remain physically disjoint")
        with CORPUS.open("rb") as stream:
            texts = {p["page_id"]: p["text"] for _, p in iter_eligible_json_rows(stream, train_ids)}
        monitor = [(q, evaluation_text[pos], evaluation_text[neg]) for q, pos, neg in validation]
        torch.set_num_threads(4)
        checkpoint = snapshot(BASE, MODEL_REVISIONS["minilm"])
        output.mkdir(exist_ok=False)
        runs = []
        for seed in SEEDS:
            for arm, mode in ARMS.items():
                torch.manual_seed(seed)
                model = SentenceTransformer(str(checkpoint), device="cpu", local_files_only=True)
                model.max_seq_length = MAX_LENGTH
                train = pack_training(rows, texts, model.tokenizer, centered=arm == "negative_and_passage_repair")
                batches = schedules(rows, seed)
                optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE)
                before = validation_loss(model, monitor)
                model.train()
                losses = []
                started = perf_counter()
                for batch in batches:
                    optimizer.zero_grad()
                    loss = embed_training_batch(model, [train[row["query_id"]] for row in batch], "", "")
                    if not torch.isfinite(loss):
                        raise ValueError("Nonfinite weak supervision loss")
                    loss.backward()
                    optimizer.step()
                    losses.append(float(loss.detach()))
                seconds = perf_counter() - started
                after = validation_loss(model, monitor)
                if not np.isfinite(before) or not np.isfinite(after):
                    raise ValueError("Nonfinite validation loss")
                path = output / f"{arm}-{seed}"
                model.save_pretrained(str(path))
                segments = build_segments(model.tokenizer, evaluation_text, (mode,), MAX_LENGTH)
                encoded = encode_index(model, segments)
                ranking = score_index(queries, scope, model, segments[mode], encoded, "")
                outcome = {"arm": arm, "seed": seed, "inference_mode": mode,
                           "checkpoint": path.name, "model_sha256": sha256_file(path / "model.safetensors"),
                           "steps": len(losses), "batch_loss": losses, "training_seconds": seconds,
                           "validation_loss_before": before, "validation_loss_after": after,
                           "selected_training_query_ids": [row["query_id"] for batch in batches for row in batch],
                           "ranking": ranking, "paired_ndcg_vs_matched_pretrained": paired_interval(
                               baseline["arms"][mode]["per_query"], ranking["per_query"])}
                runs.append(outcome)
                write(output / f"{path.name}-result.json", outcome)
                print(f"{arm} seed {seed}: {len(losses)} optimizer steps and paired development evaluation", flush=True)
                del model, optimizer, encoded
        write(output / "report.json", provenance | comparison(runs, baseline) | {
            "baseline_sha256": sha256_file(base_report), "eligible_queries": len(rows), "validation_pairs": len(monitor),
            "hyperparameters": {"optimizer": "AdamW", "learning_rate": LEARNING_RATE, "temperature": .05,
                                "batch_size": BATCH_SIZE, "epoch_count_per_arm": 1, "threads": 4,
                                "max_length": MAX_LENGTH, "family_cap": FAMILY_CAP, "seeds": SEEDS},
            "optimizer_updates": sum(run["steps"] for run in runs),
        })
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
