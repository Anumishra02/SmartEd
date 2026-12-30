"""Compare corpus maps and rankers using the exact eight-query silver cohort."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

from corpus.audit import BASE_MAP, CORPUS, RESEARCH_DIR, protected_pages, read_json, review_catalog, verify_staged_map
from rag.retriever import iter_eligible_json_rows
from .chemistry_comparison import check_planned_queries, chapter_results, evidence_availability, failures
from .contracts import sha256_file
from .metrics import aggregate_by, aggregate_metrics, evaluate_ranking
from .pcm_bench import private_path
from .rerank_profile import RERANKER, RERANKER_REVISION, Scorer, score_batch
from .research_retrieval import ExperimentAdapter, report
from .silver_development import METHOD, verified_rows


class Int8Adapter:
    def __init__(self, base, model, pages):
        self.base = base
        self.model_path = model
        self.pages = pages
        self.max_results = 10
        self.index_ms = None
        self.model_revisions = {}
        self.vector_bytes = 0
        self.index_source = "existing_minilm_vectors_and_int8_graph"

    def rank(self, row):
        if self.index_ms is None:
            import onnxruntime as ort

            start = perf_counter()
            self.base.initialize()
            self.scorer = Scorer(RERANKER, RERANKER_REVISION, 256)
            options = ort.SessionOptions()
            options.intra_op_num_threads, options.inter_op_num_threads = 4, 1
            self.session = ort.InferenceSession(str(self.model_path), options, ["CPUExecutionProvider"])
            with CORPUS.open("rb") as stream:
                self.documents = {page["page_id"]: page["text"]
                                  for _, page in iter_eligible_json_rows(stream, set(self.pages))}
            self.index_ms = 1000 * (perf_counter() - start)
            self.model_revisions = self.base.model_revisions | {RERANKER: self.scorer.revision}
            self.vector_bytes = self.base.vector_bytes
        candidates = self.base.rank(row)

        def inference(tokens):
            return self.session.run(None, {key: value.numpy() for key, value in tokens.items()})[0].flatten()

        return score_batch(self.scorer, inference, {
            "base": candidates, "documents": self.documents, "query": row,
        }, 5, 16)[0]


def evaluate_arm(rows, page_map, cohort_chapters, mode, model, onnx=None, prior=None):
    catalog = review_catalog(page_map)
    pages = {key: (12, "Chemistry") for key, item in catalog.pages.items()
             if item["chapter_id"] in cohort_chapters}
    if prior is None:
        adapter = ExperimentAdapter(pages, mode=mode, model=model, weights=(1, 1),
                                    depth=30, max_results=10, rerank=False)
        if onnx is not None:
            adapter = Int8Adapter(adapter, onnx, pages)
        output = report(rows, adapter, (1, 5, 10))
    else:
        if prior["page_map_sha256"] != sha256_file(page_map):
            raise ValueError("Saved rankings used a different page map")
        results = []
        for row, saved in zip(rows, prior["per_query"], strict=True):
            if row["query_id"] != saved["query_id"] or any(page not in pages for page in saved["ranked_page_ids"]):
                raise ValueError("Saved rankings do not match the frozen query order or eligibility map")
            results.append(saved | evaluate_ranking(saved["ranked_page_ids"], row["judgments"], (1, 5, 10)))
        output = prior | {"per_query": results, "summary": aggregate_metrics(results),
                          "by_subject": aggregate_by(results, ("subject",)),
                          "by_reasoning_type": aggregate_by(results, ("reasoning_type",))}
    results = output["per_query"]
    evidence = evidence_availability(rows, results, pages)
    counts = Counter(catalog.pages[page]["chapter_id"] for page in pages)
    for row, item in zip(rows, results, strict=True):
        labels = {judgment["page_id"]: judgment["label"] for judgment in row["judgments"]}
        item["chapter_id"] = row["chapter_id"]
        item["top_five_judgments"] = [{"page_id": page, "label": labels.get(page, "unjudged")}
                                     for page in item["ranked_page_ids"][:5]]
        item["failure_category"] = next(iter(failures([row], [item], pages)))
    answerables = [item for item in results if item["answerability"] == "answerable"]
    return output | {
        "page_map_sha256": sha256_file(page_map),
        "eligible_pages_by_chapter": {chapter: counts[chapter] for chapter in sorted(cohort_chapters)},
        "evidence_availability": evidence,
        "chapter_results": chapter_results(rows, results, pages),
        "by_answerability": aggregate_by(results, ("answerability",)),
        "answerable_metrics": aggregate_metrics(answerables),
        "retrieval_abstention_diagnostics": {
            "answerable_empty_rankings": sum(not item["ranked_page_ids"] for item in answerables),
            "unanswerable_or_out_of_scope_with_nonempty_rankings": sum(
                bool(item["ranked_page_ids"]) for item in results if item["answerability"] != "answerable"),
            "evidence_recall_is_not_tutor_abstention_accuracy": True,
        },
        "failure_categories": failures(rows, results, pages),
    }


def main():
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "plan", "staged-map", "onnx", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--prior-report", type=Path)
    parser.add_argument("--prior-dataset", type=Path)
    args = parser.parse_args()
    dataset, plan_path = map(private_path, (args.dataset, args.plan))
    output = args.output.resolve()
    if (not output.is_relative_to(RESEARCH_DIR.resolve()) or output.exists()
            or not args.onnx.resolve().is_relative_to(RESEARCH_DIR.resolve())):
        parser.error("Use the local ONNX research artifact and a new private report path")
    try:
        if bool(args.prior_report) != bool(args.prior_dataset):
            raise ValueError("Provide both the prior report and prior silver dataset for rescoring")
        verify_staged_map(args.staged_map)
        manifest, silver = verified_rows(dataset)
        plan = read_json(plan_path)
        expected = {item["query_id"] for item in plan["splits"]["validation"]["review_queue"]}
        rows = [row for row in silver if row["query_id"] in expected]
        staged_sha = sha256_file(args.staged_map)
        check_planned_queries(rows, plan, staged_sha)
        if (manifest["staged_map_sha256"] != staged_sha
                or any(row["development_partition"] != "development_eval" for row in rows)):
            raise ValueError("Silver evaluation scope differs from the provisional plan")
        chapters = {row["chapter_id"] for row in rows}
        if any(j["chapter_id"] not in chapters for row in rows for j in row["verified_judgments"]):
            raise ValueError("Focused labels must stay in the validation chapters")
        protocol = {"scope": sorted(chapters), "candidate_depth": 30, "top_k": 10,
                    "rrf_weights": [1, 1], "rerank_depth": 5, "cutoffs": [1, 5, 10]}
        prior = None
        if args.prior_report:
            if not args.prior_report.resolve().is_relative_to(RESEARCH_DIR.resolve()):
                raise ValueError("Use a prior private research report")
            old_manifest, old_rows = verified_rows(private_path(args.prior_dataset))
            prior = read_json(args.prior_report)
            prompt_fields = ("query_id", "query", "chapter_id", "answerability")

            def identity(records):
                return [tuple(row[field] for field in prompt_fields)
                        for row in records if row["query_id"] in expected]

            if (prior["dataset_sha256"] != old_manifest["dataset_sha256"]
                    or prior["protocol"] != protocol or prior["onnx_sha256"] != sha256_file(args.onnx)
                    or prior["plan_sha256"] != sha256_file(plan_path) or identity(rows) != identity(old_rows)):
                raise ValueError("Saved rankings, queries or configuration do not match")
        else:
            torch.set_num_threads(4)
        variants = {}
        for name, page_map, mode, model, graph in (
            ("approved-bm25", BASE_MAP, "bm25", "minilm", None),
            ("staged-bm25", args.staged_map, "bm25", "minilm", None),
            ("staged-minilm", args.staged_map, "dense", "minilm", None),
            ("staged-bge-small", args.staged_map, "dense", "bge-small", None),
            ("staged-hybrid", args.staged_map, "hybrid", "minilm", None),
            ("staged-hybrid-int8", args.staged_map, "hybrid", "minilm", args.onnx),
        ):
            variants[name] = evaluate_arm(rows, page_map, chapters, mode, model, graph,
                                          prior["results"][name] if prior else None)
            print(f"{name}: scored {len(rows)} silver questions", flush=True)
        with output.open("x", encoding="utf-8") as stream:
            json.dump({"annotation_method": METHOD, "scored_queries": len(rows),
                       "dataset_sha256": sha256_file(dataset), "plan_sha256": sha256_file(plan_path),
                       "onnx_sha256": sha256_file(args.onnx), "cpu_threads": 4,
                       "protocol": protocol, "reused_rankings_and_latency": bool(prior),
                       "ranking_report_sha256": sha256_file(args.prior_report) if prior else None,
                       "results": variants}, stream, indent=2, allow_nan=False)
    except (OSError, ValueError, ImportError, KeyError) as exc:
        parser.error(str(exc))
    print(output)


if __name__ == "__main__":
    main()
