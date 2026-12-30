"""Compare approved and staged Class 12 Chemistry coverage on identical gold."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from corpus.audit import BASE_MAP, CORPUS, RESEARCH_DIR, protected_pages, read_json, review_catalog, verify_staged_map
from .contracts import load_jsonl, sha256_file
from .metrics import aggregate_by, aggregate_metrics
from .pcm_bench import private_path, retrieval_row, validate_benchmark
from .research_retrieval import ExperimentAdapter, report, research_pages

CUTOFFS = (1, 5, 10)


def comparison_rows(dataset, staged, snapshot):
    manifest = json.loads((dataset.parent / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("corpus_snapshot") != snapshot or manifest.get("page_map_sha256") != sha256_file(staged)
            or manifest.get("splits", {}).get("validation", {}).get("sha256") != sha256_file(dataset)):
        raise ValueError("The reviewed validation file and staged map must match the release manifest")
    rows = load_jsonl(dataset)
    if len(rows) != manifest["splits"]["validation"]["rows"] or any(row.get("split") != "validation" for row in rows):
        raise ValueError("Expected a validation-only export")
    selected = [row for row in rows if row["grade"] == 12 and row["subject"] == "Chemistry"]
    if not selected or any(row["adjudication_state"] not in {"double_review", "adjudicated"} for row in selected):
        raise ValueError("Class 12 Chemistry scoring requires independently reviewed validation queries")
    validate_benchmark(selected, review_catalog(staged), snapshot, reviewed=True)
    for row in selected:
        relevant = [j for j in row["judgments"] if j["label"] in {"direct", "partial", "abstention_support"}]
        if any(len({reviewer.strip().casefold() for reviewer in j["reviewers"]}) < 2 for j in relevant):
            raise ValueError("Each relevant judgment needs independent reviewer provenance")
    return selected


def check_planned_queries(rows, plan, map_sha256):
    if plan["staged_map_sha256"] != map_sha256:
        raise ValueError("The comparison plan does not match the staged map")
    expected = {item["query_id"]: item["chapter_id"] for item in plan["splits"]["validation"]["review_queue"]}
    actual = {row["query_id"]: row["chapter_id"] for row in rows}
    if actual != expected:
        raise ValueError("The comparison requires every planned validation query in its assigned chapter")


def evidence_availability(rows, results, pages):
    for row, result in zip(rows, results, strict=True):
        gold = {item["page_id"] for item in row["judgments"] if item["label"] in {"direct", "partial"}}
        eligible = gold.intersection(pages)
        result["eligible_gold_pages"] = len(eligible)
        result["total_gold_pages"] = len(gold)
        result["gold_available_fraction"] = len(eligible) / len(gold) if gold else None
        abstention = {item["page_id"] for item in row["judgments"] if item["label"] == "abstention_support"}
        result["eligible_abstention_support_pages"] = len(abstention.intersection(pages))
        result["total_abstention_support_pages"] = len(abstention)
    return {
        "answerable_queries": sum(row["answerability"] == "answerable" for row in rows),
        "answerable_queries_with_eligible_gold": sum(
            row["answerability"] == "answerable" and result["eligible_gold_pages"] > 0
            for row, result in zip(rows, results, strict=True)),
        "eligible_gold_pages": sum(result["eligible_gold_pages"] for result in results),
        "total_gold_pages": sum(result["total_gold_pages"] for result in results),
        "eligible_abstention_support_pages": sum(result["eligible_abstention_support_pages"] for result in results),
        "total_abstention_support_pages": sum(result["total_abstention_support_pages"] for result in results),
    }


def failures(rows, results, pages):
    labels = Counter()
    for row, result in zip(rows, results, strict=True):
        gold = {j["page_id"] for j in row["judgments"] if j["label"] in {"direct", "partial"}}
        hits = gold.intersection(result["ranked_page_ids"])
        if not gold:
            supporting = {j["page_id"] for j in row["judgments"] if j["label"] == "abstention_support"}
            if supporting.intersection(result["ranked_page_ids"]):
                label = "abstention_support_retrieved"
            elif supporting and not supporting.intersection(pages):
                label = "abstention_support_outside_corpus_map"
            elif supporting:
                label = "abstention_support_missed"
            else:
                label = "abstention_case_retrieved_pages" if result["returned_count"] else "abstention_case_empty"
        elif not gold.intersection(pages):
            label = "all_gold_outside_corpus_map"
        elif not result["returned_count"]:
            label = "empty_ranking"
        elif not hits:
            label = "miss_with_eligible_gold"
        elif len(hits) < len(gold):
            label = "partial_retrieval"
        else:
            label = "all_gold_retrieved"
        labels[label] += 1
    return dict(labels)


def chapter_results(reviewed, results, pages):
    grouped = {}
    for row, result in zip(reviewed, results, strict=True):
        grouped.setdefault(row["chapter_id"], []).append((row, result))
    return {
        chapter: {
            "quality": aggregate_metrics([result for _, result in pairs]),
            "queries_with_eligible_gold": sum(
                any(j["label"] in {"direct", "partial"} and j["page_id"] in pages for j in row["judgments"])
                for row, _ in pairs
            ),
            "queries_with_top_five_hit": sum(any(rank <= 5 for rank in result["relevant_ranks"])
                                             for _, result in pairs),
        }
        for chapter, pairs in grouped.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--staged-map", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("bm25", "dense", "hybrid"), default="bm25")
    parser.add_argument("--plan", type=Path, help="Require the exact planned Class 12 Chemistry cohort")
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        if not output.is_relative_to(RESEARCH_DIR.resolve()) or output.exists():
            raise ValueError("Use a new output file in data/corpus-intelligence/")
        dataset = private_path(args.dataset)
        if dataset.name != "validation.jsonl":
            raise ValueError("Use a versioned validation.jsonl export")
        verify_staged_map(args.staged_map)
        corpus_hash = sha256_file(CORPUS)
        selected = comparison_rows(dataset, args.staged_map, f"sha256:{corpus_hash}")
        plan_path = private_path(args.plan) if args.plan else None
        if plan_path:
            check_planned_queries(selected, read_json(plan_path), sha256_file(args.staged_map))
        rows = [retrieval_row(row, "development") for row in selected]
        payload = {"dataset_sha256": sha256_file(dataset), "corpus_sha256": corpus_hash,
                   "plan_sha256": sha256_file(plan_path) if plan_path else None,
                   "cutoffs": CUTOFFS, "mode": args.mode, "results": {},
                   "configuration": {"depth": 30, "max_results": 10, "rrf_weights": [1, 1],
                                     "dense_model": "minilm" if args.mode != "bm25" else None}}
        restricted = protected_pages()
        for name, path in (("approved", BASE_MAP), ("staged", args.staged_map)):
            pages = {key: scope for key, scope in research_pages(path, restricted).items() if scope == (12, "Chemistry")}
            adapter = ExperimentAdapter(pages, mode=args.mode, model="minilm", weights=(1, 1),
                                        depth=30, max_results=10, rerank=False)
            outcome = report(rows, adapter, CUTOFFS)
            coverage = Counter(row["chapter_id"] for row in review_catalog(path).pages.values()
                               if row["chapter_id"].startswith("12-chemistry-"))
            evidence = evidence_availability(rows, outcome["per_query"], pages)
            payload["results"][name] = outcome | {
                "map_sha256": sha256_file(path), "eligible_pages": len(pages), "chapter_coverage": dict(coverage),
                "failure_categories": failures(rows, outcome["per_query"], pages),
                "chapter_retrieval": chapter_results(selected, outcome["per_query"], pages),
                "evidence_availability": evidence,
                "by_answerability": aggregate_by(outcome["per_query"], ("answerability",)),
            }
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(output)


if __name__ == "__main__":
    main()
