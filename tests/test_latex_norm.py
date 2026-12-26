import sys
sys.path.insert(0, "src/extraction")
from latex_norm_FROZEN import nl, expand


def test_tag_removed():
    assert nl(r"F = \frac{1}{r} \tag{12.1}") == nl(r"F = \frac{1}{r}")


def test_list_label_removed():
    assert nl(r"( b ) \ f ( x ) = 1") == nl("f(x) = 1")


def test_bar_and_arrow_are_the_same():
    assert nl(r"\overline{PQ}") == nl(r"\overrightarrow{PQ}")


def test_neighbour_join():
    assert nl("a<b") in expand(["a <", "b"])