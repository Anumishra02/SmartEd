"""Export secondary human-labeled dev audit pairs and separate sanity fixtures."""
import csv
import json
import pathlib

rows = list(csv.DictReader(open("reports/scorer_audit.csv", encoding="utf-8-sig")))


def is_p162_pq_mismatch(row):
    return (
        row.get("id") == "12_Math_2_p162"
        and r"\overrightarrow{PQ}" in row.get("gold", "")
        and r"\overline" in row.get("tool_output", "")
        and "PQ" in row.get("tool_output", "")
    )


pairs = [
    {"img_id": f"{r['tool']}__{r['id']}__{i}", "gt": r["gold"], "pred": r["tool_output"]}
    for i, r in enumerate(rows)
    if r.get("human_label", "").strip() == "same_meaning" and not is_p162_pq_mismatch(r)
]
fixtures = [
    {"img_id": "must_match_1", "gt": "x^2", "pred": "x^{2}"},
    {"img_id": "must_differ_1", "gt": "v^{2}", "pred": "v_{2}"},
    {"img_id": "must_differ_2", "gt": r"K = \frac{I \omega^{2}}{2}", "pred": r"K = \frac{I \omega}{2}"},
    {"img_id": "must_differ_3", "gt": r"\overline{v}", "pred": r"\vec{v}"},
]
pathlib.Path("export").mkdir(exist_ok=True)
json.dump(pairs, open("export/cdm_audit_pairs.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
json.dump(fixtures, open("export/cdm_metric_fixtures.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("secondary same-meaning audit pairs:", len(pairs))
print("separate metric fixtures:", len(fixtures))
