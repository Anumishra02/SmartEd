import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/extraction"))

from audit_scientific_formulas import box_matches
from mineru_formulas import formula_candidates


def test_middle_json_keeps_inline_occurrences_without_using_paragraph_box():
    box = [0.1, 0.2, 0.3, 0.4]
    span = {"type": "equation_inline", "content": " x_1 "}
    page = {"blocks": [
        {"type": "text", "bbox": box, "content": [
            {"type": "text", "content": "$ordinary text$"}, span,
            {"type": "hyperlink", "content": [span]},
        ]},
        {"type": "equation", "content": r"\vec{x}=0", "bbox": box},
        {"type": "equation", "content": "  "},
    ]}
    assert formula_candidates(page) == [
        {"type": "inline", "latex": "x_1", "bbox": None},
        {"type": "inline", "latex": "x_1", "bbox": None},
        {"type": "display", "latex": r"\vec{x}=0", "bbox": box},
    ]


def test_box_assignment_matches_maximum_number_of_gold_regions_once():
    gold = [
        {"gold_index": 1, "type": "display", "bbox": [0, 0, 0.4, 1]},
        {"gold_index": 2, "type": "display", "bbox": [0.1, 0, 0.5, 1]},
        {"gold_index": 3, "type": "inline", "bbox": [0, 0, 0.4, 1]},
    ]
    candidates = [
        {"type": "display", "bbox": [0, 0, 0.4, 1]},
        {"type": "display", "bbox": [0, 0, 0.25, 1]},
        {"type": "inline", "bbox": None},
    ]
    matches = box_matches(gold, candidates)
    assert list(matches) == [1, 2]
    assert matches[1]["candidate"] is candidates[1]
    assert matches[2]["candidate"] is candidates[0]
