import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "extraction"))

from formula_scoring_v2 import normalize_equation, score_formula_page


class NormalizeEquationTests(unittest.TestCase):
    def test_ignores_whitespace_and_unicode_minus_variants(self):
        self.assertEqual(
            normalize_equation(r"v^2 = v_0^2 - 2 a x"),
            normalize_equation("v ^ 2 = v_0^2 \u2212 2 a x"),
        )
        self.assertEqual(
            normalize_equation("2x + 3y"),
            normalize_equation("2 x + 3 y"),
        )
        self.assertNotEqual(
            normalize_equation("x\u2013y"),
            normalize_equation("x-y"),
        )

    def test_normalizes_fraction_style_aliases(self):
        self.assertEqual(
            normalize_equation(r"\dfrac{a}{b}"),
            normalize_equation(r"\frac{a}{b}"),
        )

    def test_preserves_control_word_boundaries(self):
        self.assertNotEqual(
            normalize_equation(r"\sin x"),
            normalize_equation(r"\sinx"),
        )

    def test_preserves_semantic_macro_distinctions(self):
        self.assertNotEqual(
            normalize_equation(r"\overline{x}"),
            normalize_equation(r"\vec{x}"),
        )

    def test_removes_balanced_equation_tag(self):
        self.assertEqual(
            normalize_equation(r"x^2 + y^2 = 1 \tag{A_{1}}"),
            normalize_equation(r"x^2 + y^2 = 1"),
        )


class ScoreFormulaPageTests(unittest.TestCase):
    def test_duplicate_gold_cannot_reuse_one_candidate_as_two_exact_matches(self):
        result = score_formula_page(
            [r"x = 1", r"x = 1"],
            [r"x=1"],
        )

        self.assertEqual(result.gold_count, 2)
        self.assertEqual(result.candidate_count, 1)
        self.assertEqual(result.exact_matches, 1)
        self.assertEqual(result.precision, 1.0)
        self.assertEqual(result.recall, 0.5)
        self.assertAlmostEqual(result.f1, 2 / 3)
        self.assertEqual(
            [item.exact_match_candidate_index for item in result.comparisons],
            [1, None],
        )
        self.assertEqual(
            [item.best_candidate_similarity for item in result.comparisons],
            [1.0, 1.0],
        )

    def test_missing_candidates_have_zero_recall_and_undefined_precision(self):
        result = score_formula_page([r"x=1"], [])

        self.assertEqual(result.exact_matches, 0)
        self.assertIsNone(result.precision)
        self.assertEqual(result.recall, 0.0)
        self.assertEqual(result.f1, 0.0)
        self.assertEqual(result.mean_best_candidate_similarity, 0.0)

    def test_unmatched_candidate_counts_against_precision(self):
        result = score_formula_page([r"x=1"], [r"y=2"])

        self.assertEqual(result.exact_matches, 0)
        self.assertEqual(result.precision, 0.0)
        self.assertEqual(result.recall, 0.0)
        self.assertEqual(result.f1, 0.0)
        self.assertLess(result.mean_best_candidate_similarity, 1.0)

    def test_empty_gold_and_candidates_are_not_scored(self):
        result = score_formula_page([" ", ""], [" ", ""])

        self.assertEqual(result.gold_count, 0)
        self.assertEqual(result.candidate_count, 0)
        self.assertIsNone(result.precision)
        self.assertIsNone(result.recall)
        self.assertIsNone(result.f1)
        self.assertIsNone(result.mean_best_candidate_similarity)


if __name__ == "__main__":
    unittest.main()
