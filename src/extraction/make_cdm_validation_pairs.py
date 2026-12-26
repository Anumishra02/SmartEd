"""Export secondary dev audit pairs, negative candidates, and metric fixtures.

The separately generated cdm_mutation_pairs.json is the primary CDM validation
set. Audit reader pairs are secondary and include only human-confirmed matches.
"""
import csv
import json
import re
from pathlib import Path

import pandas as pd
from rapidfuzz.distance import Levenshtein

from latex_norm_FROZEN import nl

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data/sample"
EXPORT = ROOT / "export"


def is_p162_pq_mismatch(row):
    """Exclude the known Class 12 Math p162 arrow-versus-bar reader error."""
    return (
        row.get("id") == "12_Math_2_p162"
        and r"\overrightarrow{PQ}" in row.get("gold", "")
        and r"\overline" in row.get("tool_output", "")
        and "PQ" in row.get("tool_output", "")
    )


def candidates(forms):
    out = []
    for i, formula in enumerate(forms):
        out.append(formula)
        out.extend(part for part in re.split(r"\\\\", formula) if part.strip())
        if i + 1 < len(forms):
            out.append(formula + forms[i + 1])
    return out


def main():
    # Positives: all audited human-labeled rows; manifest verification keeps the
    # export dev-only even if the source CSV changes later.
    manifest = pd.read_csv(SAMPLE / "manifest.csv")
    dev_ids = set(manifest.loc[manifest["split"] == "dev", "id"].astype(str))
    audit = list(csv.DictReader(open(ROOT / "reports/scorer_audit.csv", encoding="utf-8-sig")))
    positives = []
    for i, row in enumerate(audit):
        if row["id"] not in dev_ids:
            raise ValueError(f"Non-dev audit row: {row['id']}")
        if row.get("human_label", "").strip() != "same_meaning":
            continue
        if is_p162_pq_mismatch(row):
            continue
        positives.append({"img_id": f"{row['tool']}__{row['id']}__{i}",
                          "gt": row["gold"], "pred": row["tool_output"]})

    # Negative candidates: for each available dev reader/page/gold equation,
    # retain its highest-v1-string-similarity output only if that score is <.60.
    dev = manifest[(manifest["split"] == "dev") &
                   manifest["subject"].isin(["Physics", "Chemistry", "Math"])]
    negatives, metadata = [], []
    for row in dev.itertuples(index=False):
        gold_path = SAMPLE / "gold_v2" / f"{row.id}.json"
        if not gold_path.exists():
            continue
        gold = json.loads(gold_path.read_text(encoding="utf-8"))
        for reader in ("mineru", "docling", "mineru_kit_local_vlm"):
            if reader == "mineru_kit_local_vlm":
                paths = list((SAMPLE / "tool_out/mineru_kit_chemistry" / row.id).glob("*.json"))
                if not paths:
                    continue
                middle = json.loads(paths[0].read_text(encoding="utf-8"))
                forms = [block["content"] for page in middle.get("pages", [])
                         for block in page.get("blocks", [])
                         if block.get("type") == "equation" and block.get("content")]
            else:
                pred_path = SAMPLE / "tool_out" / reader / f"{row.id}.formulas.json"
                if not pred_path.exists():
                    continue
                forms = json.loads(pred_path.read_text(encoding="utf-8"))
            cs = candidates(forms)
            if not cs:
                continue
            for index, gt in enumerate(gold["equations_latex"], start=1):
                scored = [(Levenshtein.normalized_similarity(nl(gt), nl(c)), c) for c in cs]
                best_score, best_pred = max(scored, key=lambda x: x[0])
                if best_score < 0.60:
                    img_id = f"{reader}__{row.id}__eq{index}"
                    negatives.append({"img_id": img_id, "gt": gt, "pred": best_pred})
                    metadata.append({"img_id": img_id, "reader": reader, "page_id": row.id,
                                     "equation_index": index, "best_string_similarity": round(best_score, 6),
                                     "human_label": ""})

    fixtures = [
        {"img_id": "must_match_1", "gt": "x^2", "pred": "x^{2}"},
        {"img_id": "must_differ_1", "gt": "v^{2}", "pred": "v_{2}"},
        {"img_id": "must_differ_2", "gt": r"K = \frac{I \omega^{2}}{2}", "pred": r"K = \frac{I \omega}{2}"},
        {"img_id": "must_differ_3", "gt": r"\overline{v}", "pred": r"\vec{v}"},
    ]
    EXPORT.mkdir(parents=True, exist_ok=True)
    (EXPORT / "cdm_audit_positive_dev.json").write_text(json.dumps(positives, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (EXPORT / "cdm_negative_candidates_dev.json").write_text(json.dumps(negatives, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (EXPORT / "cdm_metric_fixtures.json").write_text(json.dumps(fixtures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(EXPORT / "cdm_negative_candidates_dev.csv", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["img_id", "reader", "page_id", "equation_index", "best_string_similarity", "human_label"])
        writer.writeheader()
        writer.writerows(metadata)
    print(f"positive audit pairs: {len(positives)}")
    print(f"negative candidates (<0.60): {len(negatives)}; labels left blank")
    print(f"metric fixtures: {len(fixtures)}")


if __name__ == "__main__":
    main()
