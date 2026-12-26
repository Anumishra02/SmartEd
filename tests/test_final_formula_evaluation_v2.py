from __future__ import annotations

import sys
import csv
import json
import tempfile
import unittest
from pathlib import Path
from argparse import Namespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "extraction"))

import final_formula_evaluation_v2 as ev  # noqa: E402
from final_formula_evaluation_v2 import (  # noqa: E402
    ADJ_FIELDS,
    PRECISION_FIELDS,
    kappa,
    make_adjudication_rows,
    row_fingerprint,
    score_run,
    validate_equations,
    wilson,
)


class FinalFormulaEvaluationTests(unittest.TestCase):
    def test_frozen_test_readers_are_docling_and_local_mineru_kit(self):
        self.assertEqual(ev.READERS, ("docling", "mineru_kit_local_vlm"))

    def _page(self, page_id: str, equations: list[dict]) -> dict:
        return {"page_id": page_id, "gold": equations, "source_pdf": "", "source_sha256": ""}

    def _equation(self, latex: str, index: int = 1) -> dict:
        return {"latex": latex, "type": "display", "readable": True, "index": index}

    def test_exact_wrong_missing_and_repeated_gold_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for reader, candidates in {
                "exact": [r"x=1", r"y=2"],
                "wrong": [r"y=2"],
                "missing": [],
            }.items():
                folder = root / reader
                folder.mkdir()
                (folder / "p.formulas.json").write_text(
                    json.dumps(candidates), encoding="utf-8"
                )
            page = self._page("p", [self._equation(r"x = 1", 1), self._equation(r"x=1", 2)])
            rows, precision, cache = make_adjudication_rows(
                [page], ["exact", "wrong", "missing"], root
            )
            rows_again, precision_again, _ = make_adjudication_rows(
                [page], ["exact", "wrong", "missing"], root
            )
            self.assertEqual(rows, rows_again)
            self.assertEqual(precision, precision_again)
            exact = [r for r in rows if r["reader"] == "exact"]
            self.assertEqual([r["gold_equation_id"] for r in exact], ["p_eq1", "p_eq2"])
            self.assertEqual([r["auto_status"] for r in exact], ["correct", "wrong"])
            self.assertEqual([r["matched_candidate_index"] for r in exact], [1, ""])
            self.assertEqual([r["auto_status"] for r in rows if r["reader"] == "wrong"], ["wrong", "wrong"])
            self.assertEqual([r["auto_status"] for r in rows if r["reader"] == "missing"], ["not_found", "not_found"])
            self.assertEqual(len(cache), 3)

    def test_zero_equation_page_is_kept_in_page_cache_and_precision_sample_is_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docling").mkdir()
            (root / "docling" / "empty.formulas.json").write_text("[]", encoding="utf-8")
            page = self._page("empty", [])
            first = make_adjudication_rows([page], ["docling"], root)
            second = make_adjudication_rows([page], ["docling"], root)
            self.assertEqual(first[0], [])
            self.assertEqual(first[1], second[1])
            self.assertEqual(first[2][0]["score"].gold_count, 0)
            self.assertIsNone(first[2][0]["score"].recall)

    def test_empty_or_unusable_latex_is_rejected(self):
        for value in ("", "  ", r"\quad"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_equations("p", [value], final=False)
        with self.assertRaises(ValueError):
            validate_equations("p", [{"latex": "", "type": "display", "readable": False}], final=True)

    def test_final_schema_validates_type_and_readability(self):
        valid = [{"latex": "x=1", "type": "inline", "readable": False}]
        self.assertEqual(validate_equations("p", valid, final=True)[0]["readable"], False)
        with self.assertRaises(ValueError):
            validate_equations("p", [{"latex": "x=1", "type": "block", "readable": True}], final=True)

    def test_wilson_and_kappa_edge_cases(self):
        lo, hi = wilson(0, 0)
        self.assertIsNone(lo)
        self.assertIsNone(hi)
        self.assertIsNone(kappa(["correct"], ["correct"]))
        self.assertAlmostEqual(kappa(["correct", "wrong"], ["correct", "not_found"]), 1 / 3)

    def test_score_writes_aggregate_and_per_page_including_empty_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            human_row = {field: "" for field in ADJ_FIELDS}
            human_row.update({"reader": "docling", "page_id": "p", "gold_equation_id": "p_eq1", "gold_index": 1, "gold_latex": "x=1", "equation_type": "display", "readable": "True", "auto_status": "wrong", "adjudication_status": "wrong", "error_type": "symbol"})
            precision_row = {"reader": "docling", "page_id": "p", "candidate_index": 1, "candidate_latex": "y=2", "candidate_status": "correct"}
            (run / "run_metadata.json").write_text(json.dumps({
                "readers": ["docling"], "page_count": 2,
                "protocol_sha256": ev.verify_frozen_protocol(),
                "scorer_sha256": ev.sha256_file(Path(ev.formula_scoring_v2.__file__)),
                "code_sha256": ev.sha256_file(Path(ev.__file__)),
                "gold_sha256": {"p": "a", "empty": "b"},
                "gold_equation_counts": {"p": 1, "empty": 0},
                "adjudication_immutable_sha256": {"docling:p:p_eq1": row_fingerprint(human_row, ("reader", "page_id", "gold_equation_id", "gold_index", "gold_latex", "equation_type", "readable", "auto_status", "matched_candidate_index", "matched_candidate", "closest_candidate_index", "closest_candidate", "similarity_diagnostic"))},
                "precision_sample_immutable_sha256": {"docling:p:1": row_fingerprint(precision_row, ("reader", "page_id", "candidate_index", "candidate_latex"))},
                "source_hashes": {"p": {"source_pdf": "pdf.pdf", "source_sha256": "f"}, "empty": {"source_pdf": "pdf.pdf", "source_sha256": "f"}},
                "prediction_page_metrics": {"docling:p": {"candidate_count": 1, "automatic_matches": 0, "automatic_recall": 0.0}, "docling:empty": {"candidate_count": 0, "automatic_matches": 0, "automatic_recall": None}},
            }), encoding="utf-8")
            with (run / "human_adjudication_filled.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=ADJ_FIELDS)
                writer.writeheader()
                writer.writerow(human_row)
            with (run / "precision_adjudication_filled.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=PRECISION_FIELDS)
                writer.writeheader()
                writer.writerow(precision_row)
            score_run(Namespace(run_dir=run, adjudication_csv=run / "human_adjudication_filled.csv", precision_csv=run / "precision_adjudication_filled.csv"))
            aggregate = json.loads((run / "aggregate_results.json").read_text(encoding="utf-8"))
            self.assertEqual(aggregate["readers"]["docling"]["human"]["recall"], 0.0)
            with (run / "per_page_results.csv").open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 2)
            self.assertEqual(next(r for r in rows if r["page_id"] == "empty")["gold_count"], "0")


if __name__ == "__main__":
    unittest.main()
