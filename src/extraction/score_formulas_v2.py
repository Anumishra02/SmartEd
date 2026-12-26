from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import formula_scoring_v2
from formula_scoring_v2 import (
    NORMALIZER_VERSION,
    SCORER_VERSION,
    FormulaPageScore,
    normalize_equation,
    score_formula_page,
)

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "data" / "sample" / "manifest.csv"
GOLD_DIR = ROOT / "data" / "sample" / "gold"
OUTPUT_DIR = ROOT / "data" / "sample" / "tool_out"
REPORT_DIR = ROOT / "reports"
SUBJECTS = {"Physics", "Chemistry", "Math"}
SPLIT = "dev"


def read_candidates(tool: str, page_id: str) -> tuple[list[str] | None, Path | None]:
    tool_dir = OUTPUT_DIR / tool
    formula_path = tool_dir / f"{page_id}.formulas.json"

    if formula_path.is_file():
        raw: Any = json.loads(formula_path.read_text(encoding="utf-8"))
        if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
            raise ValueError(f"Expected a JSON array of formula strings: {formula_path}")
        return raw, formula_path
    return None, None


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Score formula extraction against development gold only."
    )
    parser.add_argument(
        "tool",
        nargs="?",
        choices=("docling", "mineru"),
        default="mineru",
    )
    args = parser.parse_args()

    implementation_hash = hashlib.sha256(
        Path(__file__).read_bytes()
        + Path(formula_scoring_v2.__file__).read_bytes()
    ).hexdigest()

    with MANIFEST_PATH.open(encoding="utf-8-sig", newline="") as file:
        manifest = list(csv.DictReader(file))
    expected_pages: list[tuple[dict[str, str], list[str]]] = []
    for row in manifest:
        if row["subject"] not in SUBJECTS or row["split"] != SPLIT:
            continue
        gold_path = GOLD_DIR / f"{row['id']}.json"
        gold: Any = json.loads(gold_path.read_text(encoding="utf-8"))
        equations = gold.get("equations_latex")
        if not isinstance(equations, list) or not all(
            isinstance(equation, str) for equation in equations
        ):
            raise ValueError(f"Expected equations_latex to be a string array: {gold_path}")
        if any(normalize_equation(equation) for equation in equations):
            expected_pages.append((row, equations))

    if not expected_pages:
        raise SystemExit("No development pages with annotated formulas were found.")

    scored_pages: list[
        tuple[dict[str, str], list[str], list[str], Path, FormulaPageScore]
    ] = []
    missing_outputs: list[str] = []
    for row, equations in expected_pages:
        candidates, candidate_path = read_candidates(args.tool, row["id"])
        if candidates is None or candidate_path is None:
            missing_outputs.append(row["id"])
            continue
        scored_pages.append(
            (
                row,
                equations,
                candidates,
                candidate_path,
                score_formula_page(equations, candidates),
            )
        )

    if not scored_pages:
        raise SystemExit(f"No candidate outputs found for {args.tool} development pages.")

    match_rows: list[dict[str, Any]] = []
    candidate_rows: list[dict[str, Any]] = []
    total_gold = 0
    total_candidates = 0
    total_exact_matches = 0
    similarities: list[float] = []

    for row, equations, raw_candidates, candidate_path, score in scored_pages:
        book = f"{row['class']}-{row['subject']}-{row['part']}"
        total_gold += score.gold_count
        total_candidates += score.candidate_count
        total_exact_matches += score.exact_matches
        similarities.extend(
            item.best_candidate_similarity for item in score.comparisons
        )

        for comparison in score.comparisons:
            match_rows.append(
                {
                    "page_id": row["id"],
                    "book": book,
                    "gold_index": comparison.gold_index,
                    "gold_formula": comparison.gold_formula,
                    "exact_match": comparison.exact_match_candidate_index is not None,
                    "exact_match_candidate_index": comparison.exact_match_candidate_index,
                    "best_candidate_index": comparison.best_candidate_index,
                    "best_candidate": comparison.best_candidate,
                    "best_candidate_similarity_diagnostic": round(
                        comparison.best_candidate_similarity, 6
                    ),
                    "candidate_source": str(candidate_path.relative_to(ROOT)),
                    "normalizer_version": NORMALIZER_VERSION,
                    "scorer_version": SCORER_VERSION,
                    "scorer_sha256": implementation_hash,
                }
            )

        matched_gold_by_candidate = {
            comparison.exact_match_candidate_index: comparison.gold_index
            for comparison in score.comparisons
            if comparison.exact_match_candidate_index is not None
        }
        for candidate_index, candidate in enumerate(raw_candidates, start=1):
            normalized = normalize_equation(candidate)
            candidate_rows.append(
                {
                    "page_id": row["id"],
                    "book": book,
                    "candidate_index": candidate_index,
                    "candidate_formula": candidate,
                    "counted_as_candidate": bool(normalized),
                    "exact_match": candidate_index in matched_gold_by_candidate,
                    "matched_gold_index": matched_gold_by_candidate.get(candidate_index),
                    "candidate_source": str(candidate_path.relative_to(ROOT)),
                    "normalizer_version": NORMALIZER_VERSION,
                    "scorer_version": SCORER_VERSION,
                    "scorer_sha256": implementation_hash,
                }
            )

    precision = total_exact_matches / total_candidates if total_candidates else None
    recall = total_exact_matches / total_gold if total_gold else None
    f1 = (
        2 * total_exact_matches / (total_gold + total_candidates)
        if total_gold + total_candidates
        else None
    )
    summary = {
        "tool": args.tool,
        "split": SPLIT,
        "expected_gold_pages": len(expected_pages),
        "pages_scored": len(scored_pages),
        "coverage": round(len(scored_pages) / len(expected_pages), 6),
        "missing_output_pages": ";".join(missing_outputs),
        "gold_equations": total_gold,
        "predicted_candidates": total_candidates,
        "exact_one_to_one_matches": total_exact_matches,
        "precision": None if precision is None else round(precision, 6),
        "recall": None if recall is None else round(recall, 6),
        "f1": None if f1 is None else round(f1, 6),
        "mean_best_candidate_similarity_diagnostic": (
            round(sum(similarities) / len(similarities), 6) if similarities else None
        ),
        "normalizer_version": NORMALIZER_VERSION,
        "scorer_version": SCORER_VERSION,
        "scorer_sha256": implementation_hash,
    }
    REPORT_DIR.mkdir(exist_ok=True)
    suffix = implementation_hash[:12]
    summary_path = REPORT_DIR / f"formula_summary_v2_{args.tool}_{suffix}.csv"
    matches_path = REPORT_DIR / f"formula_matches_v2_{args.tool}_{suffix}.csv"
    candidates_path = REPORT_DIR / f"formula_candidates_v2_{args.tool}_{suffix}.csv"
    output_paths = (summary_path, matches_path, candidates_path)
    existing_paths = [path for path in output_paths if path.exists()]
    if existing_paths:
        raise FileExistsError(
            "Refusing to overwrite existing report(s): "
            + ", ".join(str(path) for path in existing_paths)
        )

    write_csv(summary_path, list(summary), [summary])
    write_csv(
        matches_path,
        [
            "page_id",
            "book",
            "gold_index",
            "gold_formula",
            "exact_match",
            "exact_match_candidate_index",
            "best_candidate_index",
            "best_candidate",
            "best_candidate_similarity_diagnostic",
            "candidate_source",
            "normalizer_version",
            "scorer_version",
            "scorer_sha256",
        ],
        match_rows,
    )
    write_csv(
        candidates_path,
        [
            "page_id",
            "book",
            "candidate_index",
            "candidate_formula",
            "counted_as_candidate",
            "exact_match",
            "matched_gold_index",
            "candidate_source",
            "normalizer_version",
            "scorer_version",
            "scorer_sha256",
        ],
        candidate_rows,
    )

    print(
        f"tool={args.tool} split={SPLIT} pages={len(scored_pages)}/"
        f"{len(expected_pages)} gold={total_gold} candidates={total_candidates} "
        f"exact_matches={total_exact_matches} precision={precision} "
        f"recall={recall} f1={f1}"
    )
    print(f"summary={summary_path.relative_to(ROOT)}")
    print(f"matches={matches_path.relative_to(ROOT)}")
    print(f"candidates={candidates_path.relative_to(ROOT)}")
    if missing_outputs:
        print(f"Excluded pages with missing outputs: {', '.join(missing_outputs)}")


if __name__ == "__main__":
    main()
