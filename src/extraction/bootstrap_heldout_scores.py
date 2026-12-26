from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "reports/heldout_formula_eval_2026-11-23_rescored"
REPLICATES = 10_000
SEED = 42


def main() -> None:
    with (RUN / "per_page_results.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[row["reader"]].append(row)

    result: dict[str, object] = {
        "method": "page-level cluster bootstrap; sample 15 page rows with replacement; equations remain grouped by page",
        "replicates": REPLICATES,
        "seed": SEED,
        "interval": "95% percentile (2.5th and 97.5th percentiles)",
        "readers": {},
    }
    for reader, pages in grouped.items():
        pages.sort(key=lambda row: row["page_id"])
        gold = np.array([int(row["gold_count"]) for row in pages], dtype=np.int64)
        human = np.array([int(row["human_correct"]) for row in pages], dtype=np.int64)
        automatic = np.array([int(row["automatic_matches"]) for row in pages], dtype=np.int64)
        rng = np.random.Generator(np.random.PCG64(SEED))
        sampled = rng.integers(0, len(pages), size=(REPLICATES, len(pages)))
        denominators = gold[sampled].sum(axis=1)
        human_scores = human[sampled].sum(axis=1) / denominators
        automatic_scores = automatic[sampled].sum(axis=1) / denominators
        result["readers"][reader] = {
            "pages": len(pages),
            "gold_equations": int(gold.sum()),
            "human_correct": int(human.sum()),
            "automatic_matches": int(automatic.sum()),
            "human_recall": float(human.sum() / gold.sum()),
            "human_recall_bootstrap_95": [float(x) for x in np.quantile(human_scores, [0.025, 0.975])],
            "automatic_normalized_recall": float(automatic.sum() / gold.sum()),
            "automatic_recall_bootstrap_95": [float(x) for x in np.quantile(automatic_scores, [0.025, 0.975])],
        }
    result["per_page_results_sha256"] = hashlib.sha256((RUN / "per_page_results.csv").read_bytes()).hexdigest()
    result["scored_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output = RUN / "page_bootstrap_10k_seed42.json"
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
