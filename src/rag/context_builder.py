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
        qterms = set(WORD.findall(query.lower()))
        sentences = [s.strip() for s in SENTENCES.split(text) if s.strip()]
        if not sentences:
            return text[:limit].strip()
        best = max(range(len(sentences)), key=lambda i: (len(qterms & set(WORD.findall(sentences[i].lower()))), -i))
        left = best
        right = best + 1
        selected = sentences[best]
        while left > 0 or right < len(sentences):
            choice_left = " ".join(sentences[left - 1:right]) if left > 0 else None
            choice_right = " ".join(sentences[left:right + 1]) if right < len(sentences) else None
            if choice_left is not None and len(choice_left) <= limit and (choice_right is None or len(choice_left) <= len(choice_right)):
                left -= 1; selected = choice_left
            elif choice_right is not None and len(choice_right) <= limit:
                right += 1; selected = choice_right
            else:
                break
        if len(selected) <= limit:
            return selected
        start = max(0, min(len(selected) - limit, selected.find(max(qterms, key=len)) if qterms else 0))
        return selected[start:start + limit].strip()

    def build(self, query: str, pages: list[dict[str, Any]]) -> dict[str, Any]:
        evidence = []
        used = 0
        for page in pages[:self.max_pages]:
            pid = page.get("page_id")
            physical = page.get("physical_pdf_page")
            if not isinstance(pid, str) or not PAGE_ID_FORMAT.fullmatch(pid):
                raise ValueError("Evidence page has no valid SHA-256 page_id")
            if not isinstance(physical, int) or physical < 1:
                raise ValueError(f"Evidence page {pid} has invalid physical PDF page")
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
                "page_number_label": f"physical PDF page {physical}",
                "source_pdf": page["source_pdf"],
                "rrf_rank": page["rrf_rank"],
                "excerpt": excerpt,
            }
            evidence.append(item)
            used += len(excerpt)
        citations = [{k: item[k] for k in (
            "page_id", "class", "subject", "chapter_title", "physical_pdf_page",
            "printed_page", "page_number_label", "source_pdf")}
            for item in evidence]
        return {"evidence": evidence, "citations": citations, "context_chars": used}
