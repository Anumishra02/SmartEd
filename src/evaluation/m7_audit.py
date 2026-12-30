"""Export source-checked weak training corrections and measure evidence retention."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import unicodedata

import numpy as np

from corpus.audit import CORPUS, ROOT, review_catalog, verify_staged_map
from extraction.pdf_source_guard import verify_source_pdf
from rag.retriever import iter_eligible_json_rows
from .contracts import sha256_file
from .m5_retrieval import MODEL_REVISIONS
from .m6_review import read, write
from .m7_chunks import CONFIGS, centered_passage, passages, token_offsets
from .pcm_bench import private_path, write_jsonl
from .research_retrieval import MODELS, snapshot
from .silver_development import METHOD, verified_rows
from .weak_training import prepare


def source_catalog(staged, page_map, chapters):
    allowed = review_catalog(page_map).pages
    catalog = {}
    for chapter in staged["chapters"]:
        key = f'{chapter["class"]}-{chapter["subject"].lower()}-{chapter["chapter_number"]}'
        if key not in chapters:
            continue
        verify_source_pdf(ROOT / chapter["source_pdf"], chapter["source_sha256"])
        for page in chapter["mapped_physical_pages"]:
            if page["page_id"] in allowed:
                catalog[key, page["printed_page"]] = page | {
                    "chapter_id": key, "source_pdf": chapter["source_pdf"], "source_sha256": chapter["source_sha256"],
                }
    return catalog


def anchored_span(text, literal):
    pattern = r"\s+".join(re.escape(word) for word in literal.split())
    hits = list(re.finditer(pattern, text, flags=re.IGNORECASE))
    if len(hits) != 1:
        raise ValueError(f"Expected one exact source span for {literal!r}, found {len(hits)}")
    return hits[0].span()


def source_decision(spec, catalog, texts, chapter):
    page = catalog[chapter, spec["page"]]
    text = texts[page["page_id"]]
    start, end = anchored_span(text, spec["anchor"])
    if not spec["reason"].strip() or spec["label"] not in {"direct", "partial", "irrelevant", "unjudged"}:
        raise ValueError("Invalid source review decision")
    return page | {
        "text_start": start, "text_end": end, "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "reason": spec["reason"], "label": spec["label"], "locator": spec["locator"],
    }


def build_corrections(rows, triplets, specs, catalog, texts):
    lookup = {row["query_id"]: row for row in rows}
    if set(specs) != {item["query_id"] for item in triplets}:
        raise ValueError("The audit must cover every original training triplet exactly once")
    audited = []
    for item in triplets:
        key = item["query_id"]
        row, spec = lookup[key], specs[key]
        chapter = row["chapter_id"]
        reviewed = {role: source_decision(p, catalog, texts, chapter) for role, p in spec["decisions"].items()}
        if (reviewed["old_positive"]["page_id"] != item["positive_page_id"]
                or reviewed["old_negative"]["page_id"] != item["negative_page_id"]):
            raise ValueError(f"Original triplet identity changed for {key}")
        positive = reviewed.get("replacement_positive", reviewed["old_positive"])
        negative = reviewed.get("replacement_negative", reviewed["old_negative"])
        eligible = (positive["label"] == "direct" and negative["label"] == "irrelevant"
                    and positive["page_id"] != negative["page_id"]
                    and positive["text_sha256"] != negative["text_sha256"])
        query = spec.get("corrected_query", row["query"])
        if not query.strip() or not spec["answer"].strip():
            raise ValueError("A corrected training record requires a question and a checked answer")
        audited.append({"query_id": key, "query": query, "original_query": row["query"],
                        "chapter_id": chapter, "grade": row["grade"],
                        "subject": row["subject"], "partition": "weak_train", "annotation_method": METHOD,
                        "original_triplet": item, "original_question_family": row["question_family"],
                        "reviewed_question_family": spec["family"], "reference_answer": spec["answer"],
                        "decisions": reviewed, "eligible": eligible,
                        "positive": positive, "negative": negative})
    positives = {}
    for row in audited:
        family = row["reviewed_question_family"]
        positives.setdefault(family, set()).update(p["text_sha256"] for p in row["decisions"].values()
                                                    if p["label"] in ("direct", "partial"))
    for row in audited:
        if row["negative"]["text_sha256"] in positives[row["reviewed_question_family"]]:
            row["eligible"] = False
    return audited


def page_lengths(values):
    return {"n": len(values), "min": min(values), "median": float(np.median(values)),
            "p90": float(np.quantile(values, .9)), "max": max(values)}


def split_overlap(audited, rows):
    def normalize(query):
        return " ".join(unicodedata.normalize("NFC", query).casefold().split())

    development = [row for row in rows if row["development_partition"] == "development_eval"]
    queries = {normalize(row["query"]) for row in audited}
    dev_queries = {normalize(row["query"]) for row in development}
    families = {row["reviewed_question_family"].strip().casefold() for row in audited}
    dev_families = {row["question_family"].strip().casefold() for row in development}
    if len(queries) != len(audited) or queries & dev_queries or families & dev_families:
        raise ValueError("Correction introduced a duplicate query or development-family overlap")


def retains(tokenizer, passage, checked, max_length):
    offsets = token_offsets(tokenizer, passage.text)
    if not offsets:
        return False
    budget = max_length - tokenizer.num_special_tokens_to_add()
    end = passage.start + offsets[min(budget, len(offsets)) - 1][1]
    return passage.start <= checked["text_start"] and checked["text_end"] <= end


def retention(tokenizer, audited, texts, max_length, include_centered=True):
    lengths = {}
    modes = list(CONFIGS) + (["training_centered128"] if include_centered else [])
    results = {mode: [] for mode in modes}
    for row in audited:
        checked = row["positive"]
        page = checked["page_id"]
        source = texts[page]
        offsets = token_offsets(tokenizer, source)
        n_special = tokenizer.num_special_tokens_to_add()
        lengths[page] = len(offsets) + n_special
        for mode in modes:
            limit = max_length if mode == "head_long" else 128
            if mode == "training_centered128":
                choices = [centered_passage(page, source, offsets, (checked["text_start"], checked["text_end"]), limit - n_special)]
            else:
                choices = passages(page, source, offsets, mode, limit - n_special)
            results[mode].append({"query_id": row["query_id"], "retained": any(
                retains(tokenizer, candidate, checked, limit) for candidate in choices)})
    return {"positive_page_token_lengths": page_lengths(list(lengths.values())),
            "retention": {mode: {"retained": sum(item["retained"] for item in values),
                                 "total": len(values), "per_query": values} for mode, values in results.items()}}


def main():
    from transformers import AutoTokenizer

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "map", "specs", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--development-retention", action="store_true")
    args = parser.parse_args()
    try:
        dataset, spec_path, output = map(private_path, (args.dataset, args.specs, args.output_dir))
        if output.exists():
            raise FileExistsError(output)
        receipt, rows = verified_rows(dataset)
        staged = verify_staged_map(args.map)
        if receipt["staged_map_sha256"] != sha256_file(args.map):
            raise ValueError("Audit must use the original source map")
        specs = read(spec_path)
        mode = "development_eval" if args.development_retention else "weak_train"
        cohort = [row for row in rows if row["development_partition"] == mode]
        catalog = source_catalog(staged, args.map, {row["chapter_id"] for row in cohort})
        eligible_pages = {p["page_id"] for p in catalog.values()}
        with CORPUS.open("rb") as stream:
            texts = {row["page_id"]: row["text"] for _, row in iter_eligible_json_rows(stream, eligible_pages)}
        if args.development_retention:
            by_key = {row["query_id"]: row for row in cohort if row["answerability"] == "answerable"}
            audited = [{"query_id": key, "positive": source_decision(
                spec, catalog, texts, by_key[key]["chapter_id"])} for key, spec in specs.items()]
        else:
            _, triplets, _ = prepare(rows)
            audited = build_corrections(cohort, triplets, specs, catalog, texts)
            split_overlap(audited, rows)
        original_pos = [r | {"positive": r["decisions"]["old_positive"]} for r in audited] if not args.development_retention else []
        token_stats = {}
        for model, revision in MODEL_REVISIONS.items():
            local = snapshot(MODELS[model][0], revision)
            tokenizer = AutoTokenizer.from_pretrained(local, local_files_only=True)
            maximum = read(local / "sentence_bert_config.json")["max_seq_length"]
            allowed = not args.development_retention
            report = retention(tokenizer, audited, texts, maximum, allowed)
            if allowed:
                used = {role: [r["decisions"][role]["page_id"] for r in audited] for role in ("old_positive", "old_negative")}
                report["original_page_token_lengths"] = {
                    role: page_lengths([len(token_offsets(tokenizer, texts[page])) + tokenizer.num_special_tokens_to_add()
                                        for page in ids]) for role, ids in used.items()}
                report["original_positive_anchor"] = retention(tokenizer, original_pos, texts, maximum, False)["retention"]
            token_stats[model] = report
        output.mkdir(exist_ok=False)
        audit_file = output / "source-audit.jsonl"
        write_jsonl(audit_file, audited)
        write(output / "manifest.json", {
            "annotation_method": METHOD, "partition": mode, "dataset_sha256": sha256_file(dataset),
            "map_sha256": sha256_file(args.map), "source_specs_sha256": sha256_file(spec_path),
            "audit_sha256": sha256_file(audit_file), "rows": len(audited),
            "eligible_training_rows": sum(r.get("eligible", False) for r in audited),
            "reassessed_original_negatives": Counter(r["decisions"]["old_negative"]["label"]
                                                     for r in audited if "decisions" in r),
            "gold_release_eligible": False, "token_statistics": token_stats,
        })
        print(output)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
