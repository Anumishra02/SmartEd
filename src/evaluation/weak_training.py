"""Prepare provenance-tracked weak supervision without invoking gold training."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from corpus.audit import CORPUS, verify_staged_map
from rag.retriever import iter_eligible_json_rows
from .contracts import sha256_file
from .pcm_bench import private_path, write_jsonl
from .research_retrieval import MODELS, snapshot
from .silver_development import METHOD, verified_rows
from .train_retriever import audit_negative_conflicts, embed_training_batch, training_examples


def prepare(rows):
    groups = {key: [row for row in rows if row["development_partition"] == key]
              for key in ("weak_train", "development_eval")}
    examples = training_examples(groups["weak_train"])
    if not examples or not groups["development_eval"]:
        raise ValueError("Weak training needs verified positives and negatives plus a separate development evaluation cohort")
    evidence_ids = {item["page_id"] for row in groups["weak_train"] for item in row["verified_judgments"]}
    with CORPUS.open("rb") as stream:
        texts = {row["page_id"]: row["text"] for _, row in iter_eligible_json_rows(stream, evidence_ids)}
    if texts.keys() != evidence_ids:
        raise ValueError("Weak training evidence is not available in the hashed corpus")
    audit_negative_conflicts(groups["weak_train"], texts)
    triplets = [{"query_id": row["query_id"], "positive_page_id": positive,
                 "negative_page_id": negative, "annotation_method": METHOD}
                for row in groups["weak_train"]
                for _, positive, negative in training_examples([row])]
    return groups, triplets, texts


def cpu_forward(model_key, example, texts):
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(4)
    model_id, query_prefix, passage_prefix = MODELS[model_key]
    base = snapshot(model_id)
    model = SentenceTransformer(str(base), device="cpu", local_files_only=True).eval()
    query, pos, neg = example
    with torch.no_grad():
        loss = embed_training_batch(model, [(query, texts[pos], texts[neg])], query_prefix, passage_prefix)
    if not torch.isfinite(loss):
        raise ValueError("Weakly supervised smoke test returned a nonfinite loss")
    return {"model": model_id, "revision": base.name, "device": "cpu",
            "examples": 1, "optimizer_steps": 0, "forward_loss": float(loss)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "map", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--smoke-model", choices=tuple(MODELS))
    args = parser.parse_args()
    try:
        dataset, output = map(private_path, (args.dataset, args.output_dir))
        if output.exists():
            raise FileExistsError(output)
        verify_staged_map(args.map)
        manifest, rows = verified_rows(dataset)
        if manifest["staged_map_sha256"] != sha256_file(args.map):
            raise ValueError("Silver training preparation needs the recorded source map")
        groups, triplets, texts = prepare(rows)
        smoke = (cpu_forward(args.smoke_model, training_examples(groups["weak_train"])[0], texts)
                 if args.smoke_model else None)
        output.mkdir(parents=True, exist_ok=False)
        path = output / "weak-triplets.jsonl"
        write_jsonl(path, triplets)
        record = {"workflow": "weakly_supervised_exploratory", "annotation_method": METHOD,
                  "dataset_sha256": sha256_file(dataset), "gold_release_eligible": False,
                  "train_questions": len(groups["weak_train"]),
                  "evaluation_questions": len(groups["development_eval"]), "triplets": len(triplets),
                  "triplets_sha256": sha256_file(path), "optimizer_steps": 0, "cpu_forward_smoke": smoke}
        (output / "manifest.json").write_text(json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(f"Prepared {len(triplets)} weakly supervised triplets. Optimizer steps: 0.")
    except (OSError, ValueError, KeyError, ImportError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
