from __future__ import annotations

import csv
import json
import random
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "reports/heldout_formula_eval_2026-11-23"
SOURCE = RUN / "human_adjudication_filled.csv"
SEED = 42


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main() -> None:
    key_path = RUN / "audit_key.csv"
    html_path = RUN / "audit_sheet.html"
    key_rows = read_rows(key_path)
    document = html_path.read_text(encoding="utf-8")
    match = re.search(r"const data=(\[.*?\]);\s*\nconst esc=", document, re.S)
    if not match:
        raise ValueError("Could not locate the existing blind audit payload")
    blind_rows: list[dict[str, str]] = json.loads(match.group(1))
    if len(key_rows) != len(blind_rows) or len(key_rows) not in {24, 40}:
        raise ValueError("Expected the original 24-row audit or its completed 40-row extension")

    if len(key_rows) == 24:
        source_rows = read_rows(SOURCE)
        already = {
            (row["reader"], row["page_id"], row["gold_equation_id"])
            for row in key_rows
        }
        pool = [
            row for row in source_rows
            if row["adjudication_status"] in {"wrong", "not_found"}
            and float(row["similarity_diagnostic"] or 0) < 0.8
            and (row["reader"], row["page_id"], row["gold_equation_id"]) not in already
        ]
        ordered = sorted(pool, key=lambda row: float(row["similarity_diagnostic"] or 0), reverse=True)
        cutoff = float(ordered[15]["similarity_diagnostic"] or 0)
        above = [row for row in ordered if float(row["similarity_diagnostic"] or 0) > cutoff]
        tied = [row for row in pool if float(row["similarity_diagnostic"] or 0) == cutoff]
        rng = random.Random(SEED)
        additions = above + rng.sample(tied, 16 - len(above))

        # Randomize equal-similarity ordering reproducibly, while preserving rank.
        ranked_additions: list[dict[str, str]] = []
        for score in sorted({float(row["similarity_diagnostic"] or 0) for row in additions}, reverse=True):
            ties_at_score = [row for row in additions if float(row["similarity_diagnostic"] or 0) == score]
            rng.shuffle(ties_at_score)
            ranked_additions.extend(ties_at_score)

        for offset, row in enumerate(ranked_additions, 25):
            audit_id = f"A{offset:03d}"
            key_rows.append({
                "audit_id": audit_id,
                "reader": row["reader"],
                "page_id": row["page_id"],
                "gold_equation_id": row["gold_equation_id"],
                "automatic_status": row["auto_status"],
                "existing_label": row["adjudication_status"],
                "similarity_diagnostic": row["similarity_diagnostic"],
                "sampling_stratum": "wrong_or_not_found_similarity_below_0.8",
            })
            blind_rows.append({
                "audit_id": audit_id,
                "page_id": row["page_id"],
                "gold_latex": row["gold_latex"],
                "candidate_latex": row["closest_candidate"],
            })

    rng = random.Random(SEED)
    blind_rows.sort(key=lambda row: row["audit_id"])
    rng.shuffle(blind_rows)
    payload = json.dumps(blind_rows, ensure_ascii=False).replace("</", "<\\/")
    document = document[:match.start(1)] + payload + document[match.end(1):]
    html_path.write_text(document, encoding="utf-8", newline="\n")
    with key_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(key_rows[0]))
        writer.writeheader()
        writer.writerows(key_rows)
    print(f"Extended blind audit to {len(blind_rows)} rows.")


if __name__ == "__main__":
    main()
