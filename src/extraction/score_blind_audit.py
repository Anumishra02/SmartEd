from __future__ import annotations

import csv
import json
import math
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "reports/heldout_formula_eval_2026-11-23"


def wilson(successes: int, total: int) -> list[float] | None:
    if not total:
        return None
    z = 1.959963984540054
    p = successes / total
    den = 1 + z * z / total
    center = (p + z * z / (2 * total)) / den
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / den
    return [center - margin, center + margin]


def load(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main() -> None:
    key_rows = load(RUN / "audit_key.csv")
    labels = load(RUN / "audit_labels_filled.csv")
    if any(set(row) != {"audit_id", "audit_label"} for row in labels):
        raise ValueError("audit_labels_filled.csv must contain audit_id,audit_label only")
    label_map = {row["audit_id"]: row["audit_label"].strip() for row in labels}
    key_map = {row["audit_id"]: row for row in key_rows}
    if len(label_map) != len(labels) or set(label_map) != set(key_map):
        raise ValueError("Audit export IDs must exactly match audit_key.csv")
    if any(value not in {"correct", "not_correct"} for value in label_map.values()):
        raise ValueError("Audit labels must be correct or not_correct")

    observed_labels = ["correct" if row["existing_label"] == "correct" else "not_correct" for row in key_rows]
    audit_labels = [label_map[row["audit_id"]] for row in key_rows]
    observed = sum(a == b for a, b in zip(observed_labels, audit_labels))
    n = len(key_rows)
    a = Counter(observed_labels)
    b = Counter(audit_labels)
    expected = sum(a[label] * b[label] for label in {"correct", "not_correct"}) / (n * n) if n else 0
    kappa = None if not n or math.isclose(1 - expected, 0.0) else (observed / n - expected) / (1 - expected)
    result = {
        "n": n,
        "agreement": observed / n if n else None,
        "agreement_wilson_95": wilson(observed, n),
        "cohen_kappa_correct_vs_not_correct": kappa,
        "existing_label_counts": dict(a),
        "audit_label_counts": dict(b),
        "audit_labels_sha256": __import__("hashlib").sha256((RUN / "audit_labels_filled.csv").read_bytes()).hexdigest(),
    }
    (RUN / "audit_agreement.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
