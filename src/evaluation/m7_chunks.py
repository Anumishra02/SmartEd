"""Source-offset passage segmentation for development retrieval and training."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
import re

SENTENCE_END = re.compile(r"(?<!\bFig)(?<!\bEq)(?<!\be\.g)(?<!\bi\.e)[.!?](?=\s+(?:[A-Z(]|$))")
DISPLAY = re.compile(r"[^\n]*(?:[=∝≈⇌→]|\b(?:mol|J|kg|Ω)\s*[⁻−-]\s*\d)[^\n]*")
MATH_LINE = re.compile(r"[\s0-9.,=+−\-*/^()\[\]{}|<>⁻¹²³Δδελπρσ×÷±∑∫√]+")
CONFIGS = ("head128", "fixed128", "sentence128", "equation128", "head_long")


@dataclass(frozen=True)
class Passage:
    page_id: str
    start: int
    end: int
    text: str


def token_offsets(tokenizer, text):
    result = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True, truncation=False, verbose=False)
    return [tuple(offset) for offset in result["offset_mapping"] if offset[0] < offset[1]]


def equation_regions(text):
    """Approximate multiline display math from extracted line structure."""
    lines = list(re.finditer(r"[^\n]+", text))
    regions = []
    for i, line in enumerate(lines):
        if not DISPLAY.search(line.group()):
            continue
        start, end = line.span()
        for neighbor in lines[max(0, i - 3):i][::-1]:
            if not MATH_LINE.fullmatch(neighbor.group()):
                break
            start = neighbor.start()
        for neighbor in lines[i + 1:i + 4]:
            if not MATH_LINE.fullmatch(neighbor.group()):
                break
            end = neighbor.end()
        if regions and start <= regions[-1][1]:
            regions[-1] = regions[-1][0], max(end, regions[-1][1])
        else:
            regions.append((start, end))
    return regions


def passages(page_id, text, offsets, mode, capacity, overlap=24):
    if mode not in CONFIGS or capacity < 1 or overlap < 0:
        raise ValueError("Unknown passage configuration or invalid token settings")
    if not offsets:
        return []
    starts, ends = zip(*offsets)
    if mode.startswith("head"):
        # Include leading characters as the original encoder input does.
        end = ends[min(capacity, len(ends)) - 1]
        return [Passage(page_id, 0, end, text[:end])]
    if overlap >= capacity:
        raise ValueError("Overlap must be shorter than the passage")
    regions = [(bisect_right(ends, start), bisect_left(starts, end))
               for start, end in equation_regions(text)] if mode == "equation128" else []
    protected = [(left, right) for left, right in regions if 0 < right - left <= capacity]
    boundaries = [bisect_right(ends, match.end()) for match in SENTENCE_END.finditer(text)]
    boundaries.extend(right for _, right in protected)
    boundaries = sorted(set(boundaries))
    output = []
    left = 0
    while left < len(offsets):
        limit = min(left + capacity, len(offsets))
        right = limit
        if mode != "fixed128" and limit < len(offsets):
            candidates = [point for point in boundaries if left + capacity // 2 <= point <= limit
                          and not any(a < point < b for a, b in protected)]
            if candidates:
                right = candidates[-1]
            elif mode == "equation128":
                crossed = [a for a, b in protected if left < a < limit < b]
                if crossed:
                    right = min(crossed)
        start, end = starts[left], ends[right - 1]
        output.append(Passage(page_id, start, end, text[start:end]))
        if right == len(offsets):
            break
        next_left = max(left + 1, right - overlap)
        for a, b in protected:
            if a < next_left < b:
                next_left = a if a > left else b
                break
        left = min(next_left, right)
    return output


def centered_passage(page_id, text, offsets, evidence, capacity):
    """Build a training-only window around a checked source locator."""
    start, end = evidence
    if not 0 <= start < end <= len(text) or capacity < 1:
        raise ValueError("Invalid training evidence span or token budget")
    starts, ends = zip(*offsets)
    left = bisect_right(ends, start)
    right = bisect_left(starts, end)
    if not 0 < right - left <= capacity:
        raise ValueError("Evidence does not fit in the encoder window")
    left = max(0, min(left - (capacity - (right - left)) // 2, len(offsets) - capacity))
    first, last = starts[left], ends[min(left + capacity, len(ends)) - 1]
    return Passage(page_id, first, last, text[first:last])
