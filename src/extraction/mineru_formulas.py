"""Read typed formula candidates from MinerU Kit's docvortex middle JSON."""
from collections.abc import Iterator
from typing import Any


def _formula_nodes(node: Any) -> Iterator[dict]:
    if isinstance(node, list):
        for child in node:
            yield from _formula_nodes(child)
    elif isinstance(node, dict):
        if node.get("type") in ("equation", "equation_inline"):
            yield node
        else:
            for child in node.values():
                yield from _formula_nodes(child)


def formula_candidates(page: dict) -> list[dict]:
    """Keep occurrences in source order and use only formula-level boxes."""
    candidates = []
    for node in _formula_nodes(page["blocks"]):
        latex = node.get("content")
        if isinstance(latex, str) and latex.strip():
            candidates.append({
                "type": "inline" if node["type"] == "equation_inline" else "display",
                "latex": latex.strip(),
                "bbox": node.get("bbox"),
            })
    return candidates
