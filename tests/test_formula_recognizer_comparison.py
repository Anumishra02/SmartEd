import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/extraction"))

from compare_formula_recognizers import score


def test_style_differs_under_frozen_match_but_preserves_structure():
    result = score(r"\frac{x_1}{2}", r"\frac{\mathrm{x}_{1}}{2}")
    assert not result["normalized_exact"]
    assert result["symbol_edit_distance"] > 0
    assert result["structural_similarity"] == 1
    assert result["critical_review_flags"] == {"missing": [], "extra": []}


def test_changed_arrow_charge_and_subscript_are_retained_as_review_flags():
    result = score(r"H_2O\rightleftharpoons H_3O^+", r"H_2O\leftarrow H_2O")
    missing = {key for key, _ in result["critical_review_flags"]["missing"]}
    assert {("arrow", "⇌"), ("subscript", "3"), ("superscript_ending_in_sign", "+")} <= missing
    assert result["structural_similarity"] < 1


def test_empty_output_has_missing_structure_instead_of_zero_similarity():
    result = score("x=1", "")
    assert result["symbol_edit_distance"] == 3
    assert result["structural_similarity"] is None
    assert result["critical_review_flags"] is None
