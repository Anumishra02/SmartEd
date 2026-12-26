"""Run the actual SmartEd retrieval service against a protected local dataset."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from fastapi.testclient import TestClient

from api.main import create_app
from evaluation.adapters import ApplicationRetrievalAdapter, evaluate_dataset
from evaluation.contracts import load_jsonl, validate_dataset, sha256_file
from evaluation.metrics import aggregate_metrics, aggregate_by
from evaluation.adapters import SavedRankingAdapter


def run_application_replay(dataset_path: Path, output_dir: Path,
                           cutoffs: tuple[int, ...] = (5,),
                           report_path: Path | None = None,
                           configuration: str = "bm25_400_rrf_k_60") -> Path:
    queries = load_jsonl(dataset_path)
    validate_dataset(queries)
    selected = [row for row in queries if row["split"] == "development"]
    saved_adapter = None
    saved_results = []
    if report_path is not None:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        saved_adapter = SavedRankingAdapter(report, configuration)
        saved_queries = [row for row in selected if row["query_id"] in saved_adapter.query_ids]
        saved_results = evaluate_dataset(saved_queries, saved_adapter, cutoffs)
    app = create_app(use_hybrid=True, provider=None)
    with TestClient(app) as client:
        adapter = ApplicationRetrievalAdapter(client.app.state.retrieval, max_results=8)
        results = evaluate_dataset(selected, adapter, cutoffs)
    summary = aggregate_metrics(results)
    by_grade_subject = aggregate_by(results, ("grade", "subject"))
    ranking_comparison = None
    if saved_adapter is not None:
        saved_by_id = {row["query_id"]: row["ranked_page_ids"] for row in saved_results}
        app_by_id = {row["query_id"]: row["ranked_page_ids"] for row in results}
        common = sorted(set(saved_by_id) & set(app_by_id))
        changed = [qid for qid in common if saved_by_id[qid][:5] != app_by_id[qid][:5]]
        overlap = [len(set(saved_by_id[qid][:5]) & set(app_by_id[qid][:5])) / 5 for qid in common]
        ranking_comparison = {
            "configuration": configuration,
            "common_query_count": len(common),
            "top5_order_changed_count": len(changed),
            "top5_order_changed_query_ids": changed,
            "mean_top5_set_overlap": sum(overlap) / len(overlap) if overlap else None,
        }
    modes: dict[str, int] = {}
    fallback_reasons: dict[str, int] = {}
    for row in results:
        trace = row.get("retrieval_trace", {})
        mode = trace.get("mode", "unknown")
        modes[mode] = modes.get(mode, 0) + 1
        reason = trace.get("fallback_reason")
        if reason:
            fallback_reasons[reason] = fallback_reasons.get(reason, 0) + 1
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = output_dir / f"application-replay-{stamp}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "run_version": "1.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "adapter": "smarted-application-retrieval",
        "dataset_sha256": sha256_file(dataset_path),
        "cutoffs": list(cutoffs),
        "summary": summary,
        "by_grade_subject": by_grade_subject,
        "ranking_comparison": ranking_comparison,
        "retrieval_modes": modes,
        "fallback_reasons": fallback_reasons,
        "per_query": results,
    }
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/evaluation/runs")
    parser.add_argument("--cutoffs", default="5")
    parser.add_argument("--report", type=Path, default=ROOT / "reports/hybrid_rrf_v1.json")
    parser.add_argument("--configuration", default="bm25_400_rrf_k_60")
    args = parser.parse_args()
    cutoffs = tuple(int(value) for value in args.cutoffs.split(","))
    if not cutoffs or any(value < 1 for value in cutoffs):
        parser.error("--cutoffs must be comma-separated positive integers")
    try:
        path = run_application_replay(args.dataset, args.output_dir, cutoffs, args.report, args.configuration)
    except ValueError as exc:
        parser.error(str(exc))
    print(path)


if __name__ == "__main__":
    main()
