from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Sequence

from rapidfuzz.distance import Levenshtein

SCORER_VERSION = "2.0.0"
NORMALIZER_VERSION = "formula-token-v1"

_LAYOUT_COMMANDS = {
    r"\left",
    r"\right",
    r"\displaystyle",
    r"\textstyle",
    r"\scriptstyle",
    r"\scriptscriptstyle",
    r"\quad",
    r"\qquad",
    r"\enspace",
    r"\thinspace",
    r"\,",
    r"\;",
    r"\:",
    r"\!",
    r"\ ",
}
_COMMAND_ALIASES = {r"\dfrac": r"\frac", r"\tfrac": r"\frac"}


@dataclass(frozen=True)
class FormulaComparison:
    gold_index: int
    gold_formula: str
    exact_match_candidate_index: int | None
    best_candidate_index: int | None
    best_candidate: str | None
    best_candidate_similarity: float


@dataclass(frozen=True)
class FormulaPageScore:
    gold_count: int
    candidate_count: int
    exact_matches: int
    precision: float | None
    recall: float | None
    f1: float | None
    mean_best_candidate_similarity: float | None
    comparisons: tuple[FormulaComparison, ...]
    matched_candidate_indices: frozenset[int]


def _skip_tag_group(source: str, start: int) -> int | None:
    end = start + len(r"\tag")
    if end < len(source) and source[end].isalpha():
        return None

    while end < len(source) and source[end].isspace():
        end += 1
    if end >= len(source) or source[end] != "{":
        return None

    depth = 0
    for index in range(end, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return index + 1
    return None


def normalize_equation(equation: str) -> tuple[str, ...]:
    """Tokenize conservatively; keep semantic commands and grouping intact."""
    source = equation.replace("\u2212", "-")
    tokens: list[str] = []
    index = 0

    while index < len(source):
        char = source[index]
        if char.isspace():
            index += 1
            continue

        if source.startswith(r"\tag", index):
            tag_end = _skip_tag_group(source, index)
            if tag_end is not None:
                index = tag_end
                continue

        if char == "\\":
            end = index + 1
            if end < len(source) and source[end].isalpha():
                end += 1
                while end < len(source) and source[end].isalpha():
                    end += 1
            elif end < len(source):
                end += 1

            token = source[index:end]
            index = end
            if token in _LAYOUT_COMMANDS:
                continue
            tokens.append(_COMMAND_ALIASES.get(token, token))
            continue

        if char.isalnum():
            tokens.append(char)
            index += 1
            continue

        tokens.append(char)
        index += 1

    return tuple(tokens)


def score_formula_page(
    gold_formulas: Sequence[str], candidates: Sequence[str]
) -> FormulaPageScore:
    normalized_gold: list[tuple[int, str, tuple[str, ...]]] = []
    for index, formula in enumerate(gold_formulas, start=1):
        tokens = normalize_equation(formula)
        if tokens:
            normalized_gold.append((index, formula, tokens))

    normalized_candidates: list[tuple[int, str, tuple[str, ...]]] = []
    for index, candidate in enumerate(candidates, start=1):
        tokens = normalize_equation(candidate)
        if tokens:
            normalized_candidates.append((index, candidate, tokens))

    candidates_by_tokens: dict[tuple[str, ...], deque[int]] = defaultdict(deque)
    for candidate_index, _, tokens in normalized_candidates:
        candidates_by_tokens[tokens].append(candidate_index)

    comparisons: list[FormulaComparison] = []
    matched_candidate_indices: set[int] = set()
    for gold_index, gold_formula, gold_tokens in normalized_gold:
        exact_queue = candidates_by_tokens.get(gold_tokens)
        exact_candidate_index = exact_queue.popleft() if exact_queue else None
        if exact_candidate_index is not None:
            matched_candidate_indices.add(exact_candidate_index)

        best_candidate_index: int | None = None
        best_candidate: str | None = None
        best_similarity = 0.0
        for candidate_index, candidate, candidate_tokens in normalized_candidates:
            similarity = 1.0 - Levenshtein.normalized_distance(
                gold_tokens, candidate_tokens
            )
            if (
                best_candidate_index is None
                or similarity > best_similarity
                or (
                    similarity == best_similarity
                    and candidate_index < best_candidate_index
                )
            ):
                best_candidate_index = candidate_index
                best_candidate = candidate
                best_similarity = similarity

        comparisons.append(
            FormulaComparison(
                gold_index=gold_index,
                gold_formula=gold_formula,
                exact_match_candidate_index=exact_candidate_index,
                best_candidate_index=best_candidate_index,
                best_candidate=best_candidate,
                best_candidate_similarity=best_similarity,
            )
        )

    gold_count = len(normalized_gold)
    candidate_count = len(normalized_candidates)
    exact_matches = len(matched_candidate_indices)
    precision = exact_matches / candidate_count if candidate_count else None
    recall = exact_matches / gold_count if gold_count else None
    f1 = (
        2 * exact_matches / (gold_count + candidate_count)
        if gold_count + candidate_count
        else None
    )
    mean_similarity = (
        sum(item.best_candidate_similarity for item in comparisons) / gold_count
        if gold_count
        else None
    )

    return FormulaPageScore(
        gold_count=gold_count,
        candidate_count=candidate_count,
        exact_matches=exact_matches,
        precision=precision,
        recall=recall,
        f1=f1,
        mean_best_candidate_similarity=mean_similarity,
        comparisons=tuple(comparisons),
        matched_candidate_indices=frozenset(matched_candidate_indices),
    )
