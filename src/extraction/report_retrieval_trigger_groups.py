from __future__ import annotations

import csv
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "reports/chem11_retrieval_v1"
SEED = 20261118
REPLICATES = 10_000


def bootstrap_mean(values: list[float], rng: np.random.Generator) -> tuple[float, float, float]:
    values_array = np.asarray(values, dtype=np.float64)
    samples = np.empty(REPLICATES, dtype=np.float64)
    for index in range(REPLICATES):
        samples[index] = values_array[rng.integers(0, len(values_array), size=len(values_array))].mean()
    low, high = np.quantile(samples, [0.025, 0.975])
    return float(values_array.mean()), float(low), float(high)


def main() -> None:
    with (RUN / "query_metrics.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    systems = [("BM25", "native"), ("BM25", "repaired"), ("MiniLM", "native"), ("MiniLM", "repaired")]
    protocol_rng = np.random.Generator(np.random.PCG64(SEED))
    other_rng = np.random.Generator(np.random.PCG64(SEED))
    output: list[dict[str, object]] = []
    for system, source in systems:
        group = [row for row in rows if row["system"] == system and row["text_source"] == source]
        # Preserve the registered full-set bootstrap's RNG position, so the
        # triggered-subset interval reproduces its existing recorded result.
        # Recreate the frozen run's full-set draws before its trigger subset,
        # preserving the exact published triggered-query percentile interval.
        bootstrap_mean([float(row["recall_at_5"]) for row in group], protocol_rng)
        bootstrap_mean([float(row["mrr"]) for row in group], protocol_rng)
        triggered = [row for row in group if row["triggered_relevant"].lower() == "true"]
        for subset, subset_rows, rng in (
            ("triggered_relevant", triggered, protocol_rng),
            ("other_queries", [row for row in group if row["triggered_relevant"].lower() == "false"], other_rng),
        ):
            recall, recall_low, recall_high = bootstrap_mean([float(row["recall_at_5"]) for row in subset_rows], rng)
            mrr, mrr_low, mrr_high = bootstrap_mean([float(row["mrr"]) for row in subset_rows], rng)
            output.append({
                "system": system,
                "text_source": source,
                "subset": subset,
                "n_queries": len(subset_rows),
                "mean_recall_at_5": recall,
                "recall_ci_low": recall_low,
                "recall_ci_high": recall_high,
                "mean_mrr": mrr,
                "mrr_ci_low": mrr_low,
                "mrr_ci_high": mrr_high,
            })
    out = RUN / "trigger_group_metrics.csv"
    with out.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    for row in output:
        print(
            f"{row['system']} {row['text_source']} {row['subset']} n={row['n_queries']} "
            f"R@5={row['mean_recall_at_5']:.4f} [{row['recall_ci_low']:.4f},{row['recall_ci_high']:.4f}] "
            f"MRR={row['mean_mrr']:.4f} [{row['mrr_ci_low']:.4f},{row['mrr_ci_high']:.4f}]"
        )


if __name__ == "__main__":
    main()
