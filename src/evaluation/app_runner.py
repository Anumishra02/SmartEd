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
from evaluation.metrics import aggregate_metrics


def run_application_replay(dataset_path: Path, output_dir: Path,
                           cutoffs: tuple[int, ...] = (5,)) -> Path:
    queries = load_jsonl(dataset_path)
    validate_dataset(queries)
    selected = [row for row in queries if row["split"] == "development"]
    app = create_app(use_hybrid=True, provider=None)
    with TestClient(app) as client:
        adapter = ApplicationRetrievalAdapter(client.app.state.retrieval, max_results=8)
        results = evaluate_dataset(selected, adapter, cutoffs)
    summary = aggregate_metrics(results)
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
    args = parser.parse_args()
    cutoffs = tuple(int(value) for value in args.cutoffs.split(","))
    if not cutoffs or any(value < 1 for value in cutoffs):
        parser.error("--cutoffs must be comma-separated positive integers")
    try:
        path = run_application_replay(args.dataset, args.output_dir, cutoffs)
    except ValueError as exc:
        parser.error(str(exc))
    print(path)


if __name__ == "__main__":
    main()
