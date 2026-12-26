"""Command-line runner for replaying saved retrieval rankings."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.adapters import SavedRankingAdapter, evaluate_dataset
from evaluation.contracts import load_jsonl, validate_dataset, sha256_file
from evaluation.metrics import aggregate_metrics


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def run_saved_replay(dataset_path: Path, report_path: Path, configuration: str,
                     output_dir: Path, cutoffs: tuple[int, ...] = (5, 10)) -> Path:
    queries = load_jsonl(dataset_path)
    validate_dataset(queries)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    adapter = SavedRankingAdapter(report, configuration)
    selected = [row for row in queries if row["split"] == "development"
                and row["answerability"] == "answerable"]
    results = evaluate_dataset(selected, adapter, cutoffs)
    summary = aggregate_metrics(results)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = output_dir / f"saved-replay-{configuration}-{stamp}.json"
    payload = {
        "run_version": "1.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "adapter": "saved-ranking-replay",
        "configuration": configuration,
        "dataset_sha256": sha256_file(dataset_path),
        "source_report_sha256": sha256_file(report_path),
        "cutoffs": list(cutoffs),
        "summary": summary,
        "per_query": results,
    }
    _write_json(output, payload)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--report", type=Path, default=ROOT / "reports/hybrid_rrf_v1.json")
    parser.add_argument("--configuration", default="bm25_400_rrf_k_60")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/evaluation/runs")
    parser.add_argument("--cutoffs", default="5,10")
    args = parser.parse_args()
    cutoffs = tuple(int(value) for value in args.cutoffs.split(","))
    if not cutoffs or any(value < 1 for value in cutoffs):
        parser.error("--cutoffs must be comma-separated positive integers")
    path = run_saved_replay(args.dataset, args.report, args.configuration,
                            args.output_dir, cutoffs)
    print(path)


if __name__ == "__main__":
    main()
