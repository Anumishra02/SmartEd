"""Score paired tutor outcomes using independently reviewed claim judgments."""
from __future__ import annotations

import argparse
import json
from math import ceil, isfinite
from pathlib import Path
import re
from statistics import mean, median

from corpus.audit import CORPUS, RESEARCH_DIR, verify_staged_map
from .chemistry_comparison import check_planned_queries, comparison_rows
from .contracts import load_jsonl, sha256_file
from .pcm_bench import private_path, review_ids
from .scientific_verify import verify_claims

VERSIONS = ("approved", "staged")


def score_record(record, gold):
    if record.get("review_method") != "independent_human" or len(review_ids(record.get("reviewers"))) < 2:
        raise ValueError("Paired tutor scoring requires independent human outcome reviews")
    expected = gold["answerability"]
    answered = record["answer_status"] == "answered"
    if record.get("answerability") != expected:
        raise ValueError("Tutor review answerability differs from the reviewed question")
    correct = record.get("scientifically_correct")
    if (answered and type(correct) is not bool) or (not answered and correct is not None):
        raise ValueError("Scientific correctness requires an explicit judgment for answered cases only")
    math_correct = record.get("mathematically_correct")
    if math_correct is not None and (type(math_correct) is not bool or not answered):
        raise ValueError("Mathematical correctness is optional for answered cases only")
    if not answered and record["claims"]:
        raise ValueError("An abstention must not provide answered claim judgments")
    evidence = record["available_evidence_ids"]
    essentials = record["expected_essential_claim_ids"]
    for items in (evidence, essentials):
        if not isinstance(items, list) or any(not isinstance(item, str) or not item.strip() for item in items):
            raise ValueError("Evidence and expected claim IDs must be nonempty strings in lists")
        if len(set(items)) != len(items):
            raise ValueError("Evidence and expected claim IDs must be unique")
    if expected == "answerable" and not essentials:
        raise ValueError("Provide the reference essential claim IDs for every answerable question")
    latency = record["response_latency_ms"]
    if type(latency) not in (int, float) or not isfinite(latency) or latency < 0:
        raise ValueError("Record finite, nonnegative response latency")
    usage = {}
    for key in ("input_tokens", "output_tokens", "cost_usd"):
        value = record.get(key)
        if value is not None and (type(value) not in (int, float) or not isfinite(value) or value < 0
                                  or key.endswith("_tokens") and type(value) is not int):
            raise ValueError(f"Invalid recorded usage field: {key}")
        usage[key] = value
    claim_result = verify_claims(record, evidence, origin="human_review")
    citation_count = sum(len(claim.get("cited_evidence_ids", [])) for claim in record["claims"] if claim["is_factual"])
    citation_membership = ((citation_count - claim_result["citation_links_outside_context"]) / citation_count
                           if citation_count else None)
    supported = {claim["claim_id"] for claim in record["claims"]
                 if claim["is_factual"] and claim["support_status"] == "supported"
                 and set(claim.get("cited_evidence_ids", []))
                 & set(claim.get("gold_evidence_ids", [])) & set(evidence)}
    return claim_result | {
        "chapter_id": gold["chapter_id"],
        "scientifically_correct": correct, "mathematically_correct": math_correct,
        "expected_essential_claim_ids": essentials,
        "citation_context_membership": citation_membership,
        "reference_essential_claim_coverage": len(supported.intersection(essentials)) / len(essentials)
        if expected == "answerable" else None,
        "false_abstention": not answered if expected == "answerable" else None,
        "inappropriate_answer": answered if expected != "answerable" else None,
        "response_latency_ms": latency,
        **usage,
    }


def summarize(results):
    def statistic(values):
        values = [value for value in values if value is not None]
        return {"n": len(values), "value": mean(values) if values else None}

    latency = sorted(row["response_latency_ms"] for row in results)
    fields = ("false_abstention", "inappropriate_answer", "reference_essential_claim_coverage",
              "scientifically_correct", "mathematically_correct", "citation_context_membership",
              "input_tokens", "output_tokens", "cost_usd")
    summary = {key: statistic([row[key] for row in results]) for key in fields}
    summary["incorrect_answer_rate"] = statistic([
        not row["scientifically_correct"] for row in results if row["scientifically_correct"] is not None])
    for key in ("supported_claim_rate", "citation_precision", "answerability_decision_accuracy"):
        summary[key] = statistic([row["metrics"][key] for row in results])
    summary["response_latency_ms"] = {"n": len(latency), "p50": median(latency),
                                      "p95": latency[ceil(.95 * len(latency)) - 1]} if latency else None
    return summary


def paired_outcomes(gold, outcomes):
    gold_by_id = {row["query_id"]: row for row in gold}
    configs = {row.get("run_config_sha256") for row in outcomes}
    if len(configs) != 1 or not re.fullmatch(r"[a-f0-9]{64}", str(next(iter(configs), ""))):
        raise ValueError("Tutor outcomes must share one pinned generation configuration digest")
    by_pair = {}
    for row in outcomes:
        pair = row["variant"], row["query_id"]
        if pair in by_pair or pair[0] not in VERSIONS or pair[1] not in gold_by_id:
            raise ValueError("Tutor outcomes contain a duplicate or unexpected variant and query")
        by_pair[pair] = score_record(row, gold_by_id[pair[1]])
    if set(by_pair) != {(variant, query) for variant in VERSIONS for query in gold_by_id}:
        raise ValueError("Both corpus versions require reviewed outcomes for every validation question")
    for query in gold_by_id:
        if set(by_pair["approved", query]["expected_essential_claim_ids"]) != set(
            by_pair["staged", query]["expected_essential_claim_ids"]
        ):
            raise ValueError("The paired tutor outcomes must use the same essential-claim reference")
    results = {}
    for variant in VERSIONS:
        rows = [by_pair[variant, query] for query in gold_by_id]
        results[variant] = {
            "summary": summarize(rows),
            "by_answerability": {category: summarize([row for row in rows if row["answerability"] == category])
                                 for category in sorted({row["answerability"] for row in rows})},
            "per_query": rows,
        }
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "outcomes", "map", "plan", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        dataset, outcomes, plan = map(private_path, (args.dataset, args.outcomes, args.plan))
        if dataset.name != "validation.jsonl":
            raise ValueError("Use a versioned validation.jsonl export")
        output = args.output.resolve()
        if not output.is_relative_to(RESEARCH_DIR.resolve()):
            raise ValueError("Write the report under data/corpus-intelligence/")
        verify_staged_map(args.map)
        gold = comparison_rows(dataset, args.map, f"sha256:{sha256_file(CORPUS)}")
        check_planned_queries(gold, json.loads(plan.read_text(encoding="utf-8")), sha256_file(args.map))
        report = paired_outcomes(gold, load_jsonl(outcomes))
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            json.dump({"dataset_sha256": sha256_file(dataset), "outcomes_sha256": sha256_file(outcomes),
                       "staged_map_sha256": sha256_file(args.map), "plan_sha256": sha256_file(plan),
                       "results": report},
                      stream, indent=2, allow_nan=False)
        print(output)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
