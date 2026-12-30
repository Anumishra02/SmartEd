"""Prepare a local contrastive retrieval run from reviewed, frozen splits."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
from random import Random
from time import perf_counter
import unicodedata

from corpus.audit import BASE_MAP, CORPUS, protected_pages, read_json, review_catalog, verify_staged_map
from rag.retriever import iter_eligible_json_rows

from .contracts import load_jsonl, sha256_file
from .pcm_bench import private_path, validate_benchmark
from .research_retrieval import MODELS, research_pages, snapshot


def reviewed_splits(release: Path, page_map: Path):
    manifest = read_json(release / "manifest.json")
    corpus_hash = sha256_file(CORPUS)
    if (manifest.get("dataset") != "SmartEd-PCM-Bench"
            or manifest.get("corpus_snapshot") != f"sha256:{corpus_hash}"
            or manifest.get("page_map_sha256") != sha256_file(page_map)):
        raise ValueError("Release corpus or map fingerprints do not match")
    result = {}
    for split in ("train", "validation"):
        path = release / f"{split}.jsonl"
        file = manifest["splits"][split]
        if path.is_symlink() or sha256_file(path) != file["sha256"]:
            raise ValueError(f"{split} file differs from its frozen manifest")
        rows = load_jsonl(path)
        if len(rows) != file["rows"] or not rows or any(row.get("split") != split for row in rows):
            raise ValueError(f"Invalid split membership for {split}")
        result[split] = rows
    validate_benchmark(result["train"] + result["validation"], review_catalog(page_map),
                       f"sha256:{corpus_hash}", reviewed=True)
    return result, manifest


def training_examples(rows):
    examples = []
    for row in rows:
        positives = [item["page_id"] for item in row["judgments"] if item["label"] == "direct"]
        negatives = row["hard_negative_page_ids"]
        examples.extend((row["query"], positive, negative) for positive in positives for negative in negatives)
    return examples


def check_readiness(splits, manifest):
    """Verify a frozen test receipt and independent evidence, without reading test records."""
    import re

    test = manifest.get("splits", {}).get("test", {})
    if not isinstance(test.get("rows"), int) or test["rows"] < 1 or not re.fullmatch(
        r"[a-f0-9]{64}", test.get("sha256", "")
    ):
        raise ValueError("An independent frozen test split receipt is required")
    for split, rows in splits.items():
        if not training_examples(rows):
            raise ValueError(f"{split} needs direct positives and verified hard negatives")
        for row in rows:
            needed = {item["page_id"] for item in row["judgments"] if item["label"] == "direct"}
            needed.update(row["hard_negative_page_ids"])
            for item in row["judgments"]:
                if item["page_id"] in needed and (
                    row["adjudication_state"] not in {"double_review", "adjudicated"}
                    or len({r.strip().casefold() for r in item["reviewers"]}) < 2
                ):
                    raise ValueError(f"{split} requires two reviewers for each used positive or hard negative")


def materialize(splits, page_map):
    groups = {split: training_examples(rows) for split, rows in splits.items()}
    if any(not group for group in groups.values()):
        raise ValueError("Both splits need reviewed direct positives and explicit hard negatives")
    ids = {page for group in groups.values() for _, pos, neg in group for page in (pos, neg)}
    for rows in splits.values():
        for row in rows:
            ids.update(item["page_id"] for item in row["judgments"] if item["label"] in {"direct", "partial"})
            ids.update(row["hard_negative_page_ids"])
    if not ids <= research_pages(page_map, protected_pages()).keys():
        raise ValueError("Training examples contain protected or otherwise ineligible pages")
    with CORPUS.open("rb") as source:
        texts = {row["page_id"]: row["text"] for _, row in iter_eligible_json_rows(source, ids)}
    if texts.keys() != ids:
        raise ValueError("A reviewed training page has no canonical text")
    for rows in splits.values():
        audit_negative_conflicts(rows, texts)
    return {split: [(query, texts[pos], texts[neg]) for query, pos, neg in group]
            for split, group in groups.items()}


def audit_negative_conflicts(rows, texts):
    """Reject known positive pages and exact positive-text copies as family negatives."""
    def normalized(text):
        return " ".join(unicodedata.normalize("NFC", text).split())

    positive_ids = {}
    for row in rows:
        family = row["question_family"].strip().casefold()
        positive_ids.setdefault(family, set()).update(
            item["page_id"] for item in row["judgments"] if item["label"] in {"direct", "partial"})
    for row in rows:
        family = row["question_family"].strip().casefold()
        ids = positive_ids[family]
        known_texts = {normalized(texts[page]) for page in ids if page in texts}
        if any(page in ids or normalized(texts[page]) in known_texts for page in row["hard_negative_page_ids"]):
            raise ValueError(f"{row['query_id']} has a hard negative that duplicates positive evidence in its family")


def contrastive_loss(anchors, positives, negatives, temperature=0.05):
    import torch
    from torch.nn.functional import cross_entropy, normalize

    query, positive, negative = (normalize(item, dim=-1) for item in (anchors, positives, negatives))
    logits = torch.stack(((query * positive).sum(dim=-1), (query * negative).sum(dim=-1)), dim=-1)
    return cross_entropy(logits / temperature, torch.zeros(len(query), dtype=torch.long, device=query.device))


def embed_training_batch(model, batch, query_prefix, passage_prefix):
    from sentence_transformers.util import batch_to_device

    def embed(text):
        features = batch_to_device(model.preprocess(text), model.device)
        return model(features)["sentence_embedding"]

    query, positive, negative = zip(*batch)
    return contrastive_loss(embed([query_prefix + text for text in query]),
                            embed([passage_prefix + text for text in positive]),
                            embed([passage_prefix + text for text in negative]))


def synthetic_dry_run(args):
    import torch

    query = torch.tensor([[1., 0.], [0., 1.]], device="cpu")
    with torch.no_grad():
        good = contrastive_loss(query, query, query.flip(1))
        bad = contrastive_loss(query, query.flip(1), query)
    if not torch.isfinite(good) or not good < bad:
        raise RuntimeError("Contrastive CPU fixture failed")
    print("CPU dry run passed on synthetic vectors.")
    if args.model_smoke:
        from sentence_transformers import SentenceTransformer

        model_id, query_prefix, passage_prefix = MODELS[args.model]
        local = snapshot(model_id, args.revision)
        model = SentenceTransformer(str(local), device="cpu", local_files_only=True)
        model.eval()
        with torch.no_grad():
            loss = embed_training_batch(model, [(
                "What measures elapsed time?", "A clock measures elapsed time.", "A ruler measures length.",
            )], query_prefix, passage_prefix)
        if not torch.isfinite(loss):
            raise RuntimeError("Synthetic model forward pass returned a nonfinite loss")
        print(f"Local {args.model} CPU forward pass returned a finite loss using synthetic text.")


def train(groups, manifest, args, output):
    import torch
    from sentence_transformers import SentenceTransformer

    torch.manual_seed(args.seed)
    generator = Random(args.seed)
    model_id, query_prefix, passage_prefix = MODELS[args.model]
    local_model = snapshot(model_id, args.revision)
    model = SentenceTransformer(str(local_model), device=args.device, local_files_only=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)

    def batches(rows):
        for start in range(0, len(rows), args.batch_size):
            yield rows[start:start + args.batch_size]

    output.mkdir(parents=True, exist_ok=False)
    history = []
    best = float("inf")
    stale = 0
    for epoch in range(1, args.epochs + 1):
        started = perf_counter()
        model.train()
        training = list(groups["train"])
        generator.shuffle(training)
        total = 0.0
        for batch in batches(training):
            optimizer.zero_grad()
            loss = embed_training_batch(model, batch, query_prefix, passage_prefix)
            if not torch.isfinite(loss):
                raise RuntimeError("Nonfinite contrastive training loss")
            loss.backward()
            optimizer.step()
            total += float(loss.detach().cpu()) * len(batch)
        model.eval()
        with torch.no_grad():
            valid = sum(float(embed_training_batch(model, batch, query_prefix, passage_prefix).cpu()) * len(batch)
                        for batch in batches(groups["validation"])) / len(groups["validation"])
        if not torch.isfinite(torch.tensor(valid)):
            raise RuntimeError("Nonfinite validation loss")
        history.append({"epoch": epoch, "train_loss": total / len(training), "validation_loss": valid,
                        "training_and_validation_seconds": perf_counter() - started})
        if valid < best:
            best = valid
            stale = 0
            model.save_pretrained(str(output / f"checkpoint-{epoch:03d}"))
            best_checkpoint = f"checkpoint-{epoch:03d}"
        else:
            stale += 1
            if stale >= args.patience:
                break
    report = {
        "base_model": model_id, "base_revision": local_model.name, "objective": "explicit-negative contrastive softmax",
        "temperature": 0.05, "best_checkpoint": best_checkpoint, "history": history,
        "dataset_version": manifest["version"], "inputs": {split: manifest["splits"][split] for split in groups},
        "corpus_snapshot": manifest["corpus_snapshot"], "page_map_sha256": manifest["page_map_sha256"],
        "seed": args.seed, "batch_size": args.batch_size, "learning_rate": args.learning_rate,
        "device": args.device, "patience": args.patience,
        "platform": platform.platform(), "cpu": platform.processor(), "torch_version": torch.__version__,
        "model_parameters": sum(parameter.numel() for parameter in model.parameters()),
        "checkpoint_bytes": sum(path.stat().st_size for path in (output / best_checkpoint).rglob("*") if path.is_file()),
    }
    (output / "training-report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--map", type=Path, default=BASE_MAP)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--execute", action="store_true", help="Explicitly authorize optimizer steps")
    parser.add_argument("--model-smoke", action="store_true", help="Run a local CPU forward pass on synthetic text")
    parser.add_argument("--model", choices=tuple(MODELS), default="minilm")
    parser.add_argument("--revision")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--patience", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--learning-rate", type=float, default=2e-5)
    args = parser.parse_args()
    if min(args.epochs, args.patience, args.batch_size) < 1 or not 0 < args.learning_rate < 1:
        parser.error("Use positive training settings and a learning rate below 1")
    if args.execute and (args.release is None or args.output is None):
        parser.error("Training requires an explicit frozen release and a new private output directory")
    if args.model_smoke and args.release:
        parser.error("The model smoke test runs with synthetic input only")
    try:
        if args.release is None:
            synthetic_dry_run(args)
            return
        page_map = args.map.resolve()
        if page_map != BASE_MAP.resolve():
            verify_staged_map(page_map)
        splits, manifest = reviewed_splits(private_path(args.release), page_map)
        check_readiness(splits, manifest)
        groups = materialize(splits, page_map)
        print({split: len(examples) for split, examples in groups.items()})
        if args.execute:
            train(groups, manifest, args, private_path(args.output))
        else:
            print("Readiness check passed. No optimizer steps were taken.")
    except (ValueError, OSError, ImportError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
