import csv
import json
import pathlib
import re
import sys

import pandas as pd
from rapidfuzz.distance import Levenshtein

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from src.extraction.latex_norm_FROZEN import nl
from src.extraction.formula_scoring_v2 import normalize_equation


def build_row(tool: str, page_id: str, gold_equation: str, tool_forms: list[str]) -> dict[str, str]:
    raw: list[str] = []
    for item in tool_forms:
        raw.append(item)
        raw.extend(part for part in re.split(r"\\\\", item) if part.strip())
    v2_set = {tuple(normalize_equation(item)) for item in tool_forms}
    gold_tokens = " ".join(normalize_equation(gold_equation))
    best_text = ""
    best_score = -1.0
    for candidate in raw:
        candidate_norm = nl(candidate)
        score = 1.0 - Levenshtein.normalized_distance(nl(gold_equation), candidate_norm)
        if score > best_score:
            best_score = score
            best_text = candidate
    v1 = bool(best_text) and nl(best_text) == nl(gold_equation)
    v2 = tuple(normalize_equation(gold_equation)) in v2_set
    if v1 and not v2:
        return {
            "tool": tool,
            "id": page_id,
            "gold": gold_equation,
            "tool_output": best_text,
            "gold_tokens": gold_tokens,
            "tool_tokens": " ".join(normalize_equation(best_text)),
            "human_label": "",
        }
    return {}


def main() -> None:
    manifest_path = pathlib.Path("data/sample/manifest.csv")
    manifest = pd.read_csv(manifest_path)
    manifest = manifest[
        manifest["subject"].isin(["Physics", "Chemistry", "Math"]) & (manifest["split"] == "dev")
    ]

    out_rows: list[dict[str, str]] = []
    for tool in ("mineru", "docling"):
        for _, row in manifest.iterrows():
            tool_path = pathlib.Path(f"data/sample/tool_out/{tool}/{row['id']}.formulas.json")
            gold_path = pathlib.Path(f"data/sample/gold/{row['id']}.json")
            if not (tool_path.exists() and gold_path.exists()):
                continue

            tool_forms = json.loads(tool_path.read_text(encoding="utf-8"))
            gold_doc = json.loads(gold_path.read_text(encoding="utf-8"))
            gold_equations = gold_doc.get("equations_latex", [])
            if not isinstance(gold_equations, list):
                continue

            for eq in gold_equations:
                entry = build_row(tool, row["id"], eq, tool_forms)
                if entry:
                    out_rows.append(entry)

    report_path = pathlib.Path("reports/scorer_audit.csv")
    report_path.parent.mkdir(exist_ok=True)
    if out_rows:
        fieldnames = [
            "tool",
            "id",
            "gold",
            "tool_output",
            "gold_tokens",
            "tool_tokens",
            "human_label",
        ]
        with report_path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(out_rows)

    print(f"rows={len(out_rows)}")
    for row in out_rows:
        print("\n" + "-" * 80)
        print(f"{row['tool']} {row['id']}")
        print("GOLD:", row["gold"])
        print("TOOL:", row["tool_output"][:200])
        print("gold_tokens:", row["gold_tokens"])
        print("tool_tokens:", row["tool_tokens"])


if __name__ == "__main__":
    main()
