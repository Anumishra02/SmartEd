"""Export provisional CDM gt/pred pairs from gold_v2 and reader JSON outputs.

Run from repository root:
  python src/extraction/make_cdm_pairs.py --reader mineru

Current MinerU/Docling formula JSON files contain LaTeX strings but no boxes or
stable links from a string to a gold crop. Therefore this exporter pairs by
within-page list order only when the counts agree, and labels every output
provisional. Review/reorder these mappings before treating them as scores.
"""
import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data/sample"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--reader", required=True, choices=["mineru", "docling"])
    p.add_argument("--output", default=None)
    args = p.parse_args()
    manifest = pd.read_csv(SAMPLE / "manifest.csv")
    manifest = manifest[(manifest.split == "dev") & manifest.subject.isin(["Physics", "Chemistry", "Math"])]
    pairs, skipped = [], []
    for row in manifest.itertuples(index=False):
        gold_path = SAMPLE / "gold_v2" / f"{row.id}.json"
        pred_path = SAMPLE / "tool_out" / args.reader / f"{row.id}.formulas.json"
        if not (gold_path.exists() and pred_path.exists()):
            continue
        gold = json.loads(gold_path.read_text(encoding="utf-8"))
        preds = json.loads(pred_path.read_text(encoding="utf-8"))
        equations = gold["equations_latex"]
        boxes = gold.get("equation_boxes", [])
        if not boxes or any(b is None for b in boxes):
            skipped.append({"img_id": row.id, "reason": "gold boxes incomplete"})
            continue
        if len(equations) != len(preds):
            skipped.append({"img_id": row.id, "reason": f"count mismatch gt={len(equations)} pred={len(preds)}"})
            continue
        for index, (gt, pred) in enumerate(zip(equations, preds), start=1):
            pairs.append({"img_id": f"{row.id}#eq{index}", "gt": gt, "pred": pred,
                          "pairing": "provisional_page_order_review_required"})
    output = Path(args.output) if args.output else ROOT / f"reports/cdm_pairs_{args.reader}_dev.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(pairs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    skip_path = output.with_name(output.stem + "_skipped.json")
    skip_path.write_text(json.dumps(skipped, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(pairs)} provisional pairs to {output}; skipped {len(skipped)} pages to {skip_path}")


if __name__ == "__main__":
    main()
