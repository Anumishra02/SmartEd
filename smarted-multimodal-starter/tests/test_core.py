import pytest
from pydantic import ValidationError
from smarted.schema import BBox, PageRecord, Region, RegionType, Prediction
from smarted.evaluate import strict_recall, report_by_type


def test_invalid_bbox():
    with pytest.raises(ValidationError):
        BBox(x0=10, y0=0, x1=9, y1=8)


def test_regions_preserve_model_disagreement():
    r = Region(id="r1", page_id="p1", type=RegionType.DISPLAY_FORMULA,
               bbox_pdf=BBox(x0=1, y0=2, x1=40, y1=20),
               predictions=[Prediction(model="A", value="x+y"),
                            Prediction(model="B", value="x-y")])
    assert len(r.predictions) == 2
    assert r.canonical_value is None and r.needs_review


def test_recall_not_candidate_count():
    assert strict_recall(["a", "b", "c"], ["b", "b", "c", "extra"]) == 2/3


def test_category_report():
    a = Region(id="a", page_id="p", type=RegionType.INLINE_FORMULA,
               bbox_pdf=BBox(x0=0, y0=0, x1=1, y1=1))
    b = Region(id="b", page_id="p", type=RegionType.RAY_DIAGRAM,
               bbox_pdf=BBox(x0=0, y0=0, x1=1, y1=1))
    result = report_by_type([a, b], ["a"])
    assert result["inline_formula"]["recall"] == 1
    assert result["ray_diagram"]["recall"] == 0
