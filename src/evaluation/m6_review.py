"""Build a blinded development pool and measure sensitivity to missing labels."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations
from hashlib import sha256
import json
from pathlib import Path
from random import Random

from corpus.audit import RESEARCH_DIR, ROOT, review_catalog, verify_staged_map
from extraction.pdf_source_guard import verify_source_pdf
from .contracts import LABELS, load_jsonl, sha256_file
from .m5_pool import pool_candidates
from .m5_retrieval import evaluation_rows, paired_interval, query_result, summarize
from .pcm_bench import private_path, write_jsonl
from .silver_development import METHOD, verified_rows

ARMS = ("bm25", "bm25-minilm-rrf", "bm25-bge-rrf")
METRICS = ("recall_at_5", "recall_at_10", "mrr", "ndcg_at_5")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, payload):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=False, allow_nan=False)


def ranking_inputs(path, dataset, map_path, queries):
    path = path.resolve()
    if not path.is_relative_to(RESEARCH_DIR.resolve()):
        raise ValueError("Rankings must stay in the private research directory")
    report = read(path)
    if report["dataset_sha256"] != sha256_file(dataset) or report["page_map_sha256"] != sha256_file(map_path):
        raise ValueError("Ranking report and reviewed release fingerprints do not match")
    arms = {arm: report["arms"][arm]["per_query"] for arm in ARMS}
    return arms, {row["query_id"]: row for row in pool_candidates(queries, arms)}


def make_packet(queries, pooled, plan, sources):
    rows = {row["query_id"]: row for row in queries}
    if not plan or len({item["query_id"] for item in plan}) != len(plan):
        raise ValueError("The plan must contain unique development questions")
    rng = Random(62026)
    packet = []
    families = set()
    for item in plan:
        row = rows[item["query_id"]]
        depth = item["depth"]
        family = row["question_family"].casefold()
        if depth not in (5, 10) or family in families:
            raise ValueError("Plan requires depths five or ten and distinct question families")
        families.add(family)
        pages = []
        for candidate in pooled[row["query_id"]]["candidates"]:
            if min(candidate["ranks"].values()) > depth:
                continue
            page_id = candidate["page_id"]
            source = sources[page_id]
            if (source["grade"], source["subject"]) != (row["grade"], row["subject"]):
                raise ValueError("A pooled page crosses a grade or subject boundary")
            token = sha256(f'62026:{row["query_id"]}:{page_id}'.encode()).hexdigest()[:12]
            pages.append({"candidate_id": token, **source, "page_id": page_id})
        rng.shuffle(pages)
        packet.append({key: row[key] for key in ("query_id", "query", "grade", "subject", "difficulty")} | {
            "candidates": pages,
        })
    rng.shuffle(packet)
    return packet


def decisions(packet, answers, labels):
    expected_answers = {row["query_id"] for row in packet}
    reviewed_answers = {item["query_id"]: item for item in answers}
    if len(reviewed_answers) != len(answers) or set(reviewed_answers) != expected_answers:
        raise ValueError("Each packet question needs exactly one answer verification")
    for item in answers:
        if (item["annotation_method"] != METHOD or not item["reference_answer"].strip()
                or not item["verification"].strip() or item["status"] not in ("verified", "uncertain")):
            raise ValueError("Answer verification needs provenance and a rationale")
    candidate_ids = {p["candidate_id"]: (r["query_id"], p["page_id"]) for r in packet for p in r["candidates"]}
    by_candidate = {}
    for row in labels:
        key = row["candidate_id"]
        if key not in candidate_ids or key in by_candidate or row["annotation_method"] != METHOD:
            raise ValueError("Judgments must be unique, declared silver and belong to the packet")
        if row["label"] not in LABELS or not row["locator"].strip() or not row["reason"].strip():
            raise ValueError("Every decision needs a valid judgment, locator and rationale")
        by_candidate[key] = row["label"]
    if set(candidate_ids) != set(by_candidate):
        raise ValueError("Record a decision for every candidate, including uncertain candidates")
    result = {row["query_id"]: {} for row in packet}
    for key, (query_id, page_id) in candidate_ids.items():
        result[query_id][page_id] = by_candidate[key]
    return result


def recall_envelope(ranking, judgments, universe, cutoff):
    """Conditional Recall range over unknown pages inside a fixed candidate pool."""
    positive = {page for page, label in judgments.items() if label in ("direct", "partial")}
    if not positive:
        return None
    unknown = {page for page in universe if judgments.get(page, "unjudged") == "unjudged"}
    prefix = set(ranking[:cutoff])
    recovered = len(positive & prefix)
    unknown_in = len(unknown & prefix)
    return [recovered / (len(positive) + len(unknown - prefix)),
            (recovered + unknown_in) / (len(positive) + unknown_in)]


def score(queries, arms, fresh, reviewed, pooled, methods=ARMS):
    runs = {"original_labels": {}, "reviewed_labels": {}, "condensed_diagnostic": {}}
    for arm in methods:
        original = {row["query_id"]: row for row in arms[arm]}
        runs_on_arm = {name: [] for name in runs}
        bounds = {5: [], 10: []}
        coverage = {name: {k: Counter() for k in (5, 10)} for name in ("original_labels", "reviewed_labels")}
        for result in fresh[arm]:
            query = result["query_id"]
            if query not in reviewed:
                continue
            row = queries[query]
            ranking = result["ranked_page_ids"]
            if ranking != original[query]["ranked_page_ids"]:
                raise ValueError("Fresh retrieval changed a reviewed query's ranking. Rebuild and review its pool.")
            elapsed = result["query_latency_ms"]
            before = {j["page_id"]: j["label"] for j in row["judgments"]}
            after = before | reviewed[query]
            if (row["answerability"] != "answerable" and {"direct", "partial"}.intersection(after.values())
                    or row["answerability"] == "answerable" and "abstention_support" in after.values()):
                raise ValueError("Evidence labels conflict with the declared answerability")
            universe = {p["page_id"] for p in pooled[query]["candidates"]}
            for name, by_page in (("original_labels", before), ("reviewed_labels", after)):
                judgments = [{"page_id": page, "label": label} for page, label in by_page.items()]
                runs_on_arm[name].append(query_result(row | {"judgments": judgments}, ranking, elapsed))
                for k, counts in coverage[name].items():
                    counts.update("unjudged" if by_page.get(page, "unjudged") == "unjudged" else "judged"
                                  for page in ranking[:k])
            judgments = [{"page_id": p, "label": label} for p, label in after.items()]
            condensed = [p for p in ranking if after.get(p, "unjudged") != "unjudged"]
            runs_on_arm["condensed_diagnostic"].append(query_result(row | {"judgments": judgments}, condensed, elapsed))
            for k in bounds:
                bounds[k].append({"query_id": query, "range": recall_envelope(ranking, after, universe, k)
                                  if row["answerability"] == "answerable" else None})
        for name, outcomes in runs_on_arm.items():
            summary = summarize(outcomes)
            summary["latency_by_subject"] = {
                subject: summarize([row for row in outcomes if row["subject"] == subject])["latency"]
                for subject in sorted({row["subject"] for row in outcomes})
            }
            runs[name][arm] = {"summary": summary, "per_query": outcomes}
        runs["original_labels"][arm]["coverage"] = coverage["original_labels"]
        runs["reviewed_labels"][arm].update(coverage=coverage["reviewed_labels"], recall_envelope=bounds)
    intervals = {}
    for name, outcomes in runs.items():
        intervals[name] = {
            f"{second}_vs_{first}": {metric: paired_interval(outcomes[first]["per_query"], outcomes[second]["per_query"],
                                                            metric=metric) for metric in METRICS}
            for first, second in combinations(methods, 2)
        }
    return runs, intervals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("packet", "score"))
    for name in ("dataset", "map", "rankings", "bundle"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--fresh", type=Path)
    parser.add_argument("--score-name", default="results.json")
    args = parser.parse_args()
    try:
        dataset, bundle = map(private_path, (args.dataset, args.bundle))
        rankings = args.rankings
        receipt, rows = verified_rows(dataset)
        staged = verify_staged_map(args.map)
        if receipt["staged_map_sha256"] != sha256_file(args.map):
            raise ValueError("Use the fingerprinted development page map")
        queries = evaluation_rows(rows)
        old, pooled = ranking_inputs(rankings, dataset, args.map, queries)
        identity = {"dataset_sha256": sha256_file(dataset), "staged_map_sha256": sha256_file(args.map),
                    "pool_input_sha256": sha256_file(rankings), "annotation_method": METHOD}
        packet_path = bundle / "review.jsonl"
        if args.operation == "packet":
            if not args.plan:
                raise ValueError("Predeclare a cohort and candidate depths with --plan")
            plan = read(private_path(args.plan))
            eligible = set(review_catalog(args.map).pages)
            chapters = {row["chapter_id"] for row in queries}
            sources = {}
            for chapter in staged["chapters"]:
                key = f'{chapter["class"]}-{chapter["subject"].lower()}-{chapter["chapter_number"]}'
                if key not in chapters:
                    continue
                verify_source_pdf(ROOT / chapter["source_pdf"], chapter["source_sha256"])
                for page in chapter["mapped_physical_pages"]:
                    if page["page_id"] in eligible:
                        sources[page["page_id"]] = {
                            "grade": chapter["class"], "subject": chapter["subject"], "chapter": chapter["chapter_title"],
                            "source_pdf": chapter["source_pdf"], "source_sha256": chapter["source_sha256"],
                            "physical_pdf_page": page["physical_pdf_page"], "printed_page": page["printed_page"],
                        }
            packet = make_packet(queries, pooled, plan, sources)
            bundle.mkdir(exist_ok=False)
            write_jsonl(packet_path, packet)
            write(bundle / "manifest.json", identity | {"plan_sha256": sha256_file(args.plan),
                                                         "packet_sha256": sha256_file(packet_path), "plan": plan})
        else:
            if not args.fresh:
                raise ValueError("Scoring needs rerun rankings via --fresh")
            if Path(args.score_name).name != args.score_name or not args.score_name.endswith(".json"):
                raise ValueError("Choose a JSON filename within the private review bundle")
            manifest = read(bundle / "manifest.json")
            if any(manifest.get(key) != value for key, value in identity.items()) or manifest["packet_sha256"] != sha256_file(packet_path):
                raise ValueError("Packet provenance changed after blinding")
            answer_path, label_path = bundle / "answers.jsonl", bundle / "judgments.jsonl"
            answers = load_jsonl(answer_path)
            reviewed = decisions(load_jsonl(packet_path), answers, load_jsonl(label_path))
            fresh_path = args.fresh
            fresh, _ = ranking_inputs(fresh_path, dataset, args.map, queries)
            runs, intervals = score({row["query_id"]: row for row in queries}, old, fresh, reviewed, pooled)
            write(bundle / args.score_name, identity | {
                "fresh_ranking_sha256": sha256_file(fresh_path), "answers_sha256": sha256_file(answer_path),
                "judgments_sha256": sha256_file(label_path), "judgment_counts": Counter(
                    label for labels in reviewed.values() for label in labels.values()),
                "answer_verification_counts": Counter(item["status"] for item in answers),
                "runs": runs, "paired_chapter_bootstrap": intervals,
            })
        print(bundle)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
