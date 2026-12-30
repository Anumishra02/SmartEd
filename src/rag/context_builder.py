"""Compact evidence selection and citation metadata validation."""
from __future__ import annotations
import re
from typing import Any

WORD = re.compile(r"\w+", re.UNICODE)
SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")
PAGE_ID_FORMAT = re.compile(r"^[0-9a-f]{64}$")


class ContextBuilder:
    def __init__(self, *, max_pages: int = 4, max_chars_per_page: int = 1200,
                 max_total_chars: int = 3600):
        if min(max_pages, max_chars_per_page, max_total_chars) < 1:
            raise ValueError("Context limits must be positive")
        self.max_pages = max_pages
        self.max_chars_per_page = max_chars_per_page
        self.max_total_chars = max_total_chars

    @staticmethod
    def _excerpt(text: str, query: str, limit: int) -> str:
        if len(text) <= limit:
            return text.strip()
        qterms = {word.casefold() for word in WORD.findall(query)}
        bounds = []
        start = 0
        for match in SENTENCES.finditer(text):
            if text[start:match.start()].strip():
                bounds.append((start, match.start()))
            start = match.end()
        if text[start:].strip():
            bounds.append((start, len(text)))
        if not bounds:
            return text[:limit].strip()
        best = max(range(len(bounds)), key=lambda i: len(qterms & {
            word.casefold() for word in WORD.findall(text[slice(*bounds[i])])}))
        left = right = best
        start, end = bounds[best]
        while left > 0 or right + 1 < len(bounds):
            left_size = end - bounds[left - 1][0] if left > 0 else float("inf")
            right_size = bounds[right + 1][1] - start if right + 1 < len(bounds) else float("inf")
            if min(left_size, right_size) > limit:
                break
            if left_size <= right_size:
                left -= 1
                start = bounds[left][0]
            else:
                right += 1
                end = bounds[right][1]
        if end - start > limit:
            hits = (match for match in WORD.finditer(text, start, end) if match.group().casefold() in qterms)
            anchor = max(hits, key=lambda match: len(match.group()), default=None)
            if anchor:
                start = max(start, min(end - limit, anchor.start() - limit // 4))
            end = start + limit
        return text[start:end].strip()

    def build(self, query: str, pages: list[dict[str, Any]]) -> dict[str, Any]:
        evidence = []
        used = 0
        seen = set()
        for page in pages:
            if len(evidence) == self.max_pages:
                break
            pid = page.get("page_id")
            physical = page.get("physical_pdf_page")
            source_kind = page.get("source_kind", "textbook")
            if not isinstance(pid, str) or not PAGE_ID_FORMAT.fullmatch(pid):
                raise ValueError("Evidence page has no valid SHA-256 page_id")
            if source_kind == "study_note":
                if physical is not None or not isinstance(page.get("chapter_id"), str):
                    raise ValueError("Study note requires a chapter locator")
            elif source_kind != "textbook" or not isinstance(physical, int) or physical < 1:
                raise ValueError(f"Evidence page {pid} has invalid physical PDF page")
            if pid in seen:
                continue
            if not isinstance(page.get("text"), str):
                raise ValueError(f"Evidence page {pid} has no text")
            remaining = self.max_total_chars - used
            if remaining <= 0:
                break
            excerpt = self._excerpt(page["text"], query, min(self.max_chars_per_page, remaining))
            if not excerpt:
                continue
            item = {
                "page_id": pid,
                "class": page["class"],
                "subject": page["subject"],
                "chapter_title": page.get("chapter_title"),
                "physical_pdf_page": physical,
                "printed_page": page.get("printed_page"),
                "page_number_label": "Original study note" if source_kind == "study_note" else f"physical PDF page {physical}",
                "source_pdf": page.get("source_pdf"),
                "source_kind": source_kind,
                "chapter_id": page.get("chapter_id"),
                "rrf_rank": page["rrf_rank"],
                "excerpt": excerpt,
            }
            evidence.append(item)
            seen.add(pid)
            used += len(excerpt)
        citations = [{k: item[k] for k in (
            "page_id", "class", "subject", "chapter_title", "physical_pdf_page",
            "printed_page", "page_number_label", "source_pdf", "source_kind", "chapter_id")}
            for item in evidence]
        return {"evidence": evidence, "citations": citations, "context_chars": used}
