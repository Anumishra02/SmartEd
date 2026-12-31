"""Original study material and the locally approved textbook page catalog."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import random
import re
import uuid

from rank_bm25 import BM25Okapi

from rag.retriever import iter_eligible_json_rows, tokenize

ROOT = Path(__file__).resolve().parents[2]
SUBJECTS = ("Physics", "Chemistry", "Mathematics")
STOP = set("a about am and are as at be by can class could define do does explain for from how i in is it me my of on or please show so tell than that the their this to using was what when where which why will with would you".split())


def terms(query):
    return {word for word in tokenize(query) if len(word) > 1 and not word.isdecimal() and word not in STOP}


class Curriculum:
    def __init__(self, root=ROOT, *, page_map=None):
        self.root = root
        with Path(__file__).with_name("curriculum.tsv").open(encoding="utf-8", newline="") as source:
            rows = list(csv.DictReader(source, delimiter="|"))
        self.chapters = {}
        for row in rows:
            grade, subject, number = row["id"].split("-")
            if (row["id"] in self.chapters or len(set(row[k] for k in ("answer", "distractor_1", "distractor_2", "distractor_3"))) != 4
                    or any(not value for value in row.values())):
                raise ValueError(f"Invalid curriculum item {row['id']}")
            row.update(grade=int(grade), subject=subject.title(), number=int(number), pages=[])
            self.chapters[row["id"]] = row

        mapping_path = page_map or root / "reports/pcm_chapter_page_map_v2.json"
        corpus_path = root / "data/processed/pcm_pages_v1.jsonl"
        self.pages = {}
        self.book_sources = {}
        if mapping_path.is_file():
            mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
            for chapter in mapping["chapters"]:
                key = f"{chapter['class']}-{chapter['subject'].lower()}-{chapter['chapter_number']}"
                if key not in self.chapters:
                    continue
                digest = chapter.get("source_sha256") or ""
                if chapter.get("source_pdf") and re.fullmatch(r"[a-f0-9]{64}", digest):
                    self.book_sources[key] = (chapter["source_pdf"], digest)
                for page in chapter["mapped_physical_pages"]:
                    pid = page["page_id"]
                    if pid in self.pages or not re.fullmatch(r"[a-f0-9]{64}", pid):
                        raise ValueError("Page map has invalid or repeated identifiers")
                    self.pages[pid] = {**page, "chapter_id": key, "chapter_title": self.chapters[key]["title"],
                                       "source_pdf": chapter["source_pdf"], "source_sha256": chapter["source_sha256"]}
                    self.chapters[key]["pages"].append(pid)
        self.text = {}
        if corpus_path.is_file():
            with corpus_path.open("rb") as source:
                for _, row in iter_eligible_json_rows(source, set(self.pages)):
                    pid = row["page_id"]
                    mapped = self.pages[pid]
                    chapter = self.chapters[mapped["chapter_id"]]
                    if (pid in self.text or row["source_pdf"] != mapped["source_pdf"]
                            or row["source_sha256"] != mapped["source_sha256"] or row["pdf_page"] != mapped["physical_pdf_page"]
                            or int(row["class"]) != chapter["grade"]
                            or {"Math": "Mathematics"}.get(row["subject"], row["subject"]) != chapter["subject"]):
                        raise ValueError(f"Corpus provenance mismatch for {pid}")
                    self.text[pid] = row["text"]
        self.page_ids = list(self.text)
        self.tokens = [tokenize(self.pages[pid]["chapter_title"] + " " + self.text[pid]) for pid in self.page_ids]
        self.bm25 = BM25Okapi(self.tokens) if self.tokens else None

    def list(self, grade, subject=None):
        return [self.describe(chapter) for chapter in self.chapters.values()
                if chapter["grade"] == grade and (subject is None or chapter["subject"] == subject)]

    @staticmethod
    def describe(chapter):
        return {key: chapter[key] for key in ("id", "title", "grade", "subject", "number")} | {"page_count": len(chapter["pages"])}

    def lesson(self, key):
        chapter = self.chapters[key]
        return self.describe(chapter) | {"study_note": chapter["study_note"], "pages": [
            {k: self.pages[pid][k] for k in ("page_id", "printed_page", "physical_pdf_page")} for pid in chapter["pages"]]}

    def notes_for(self, query, grade, subject):
        question = terms(query)
        if not question:
            return []
        ranked = []
        for chapter in self.chapters.values():
            if chapter["grade"] != grade or chapter["subject"] != subject:
                continue
            heading = terms(chapter["title"])
            overlap = question & (heading | terms(chapter["study_note"]))
            title_match = heading and heading <= question
            if title_match or len(overlap) >= min(2, len(question)):
                ranked.append((3 * len(heading & question) + len(overlap), chapter))
        ranked.sort(key=lambda result: (-result[0], result[1]["number"]))
        return [{**self.describe(chapter), "study_note": chapter["study_note"]} for _, chapter in ranked[:2]]

    def retrieve(self, query, *, subject=None, grade=None):
        search_terms = terms(query)
        if not search_terms or self.bm25 is None:
            return []
        scores = self.bm25.get_scores(sorted(search_terms))
        eligible = []
        for pid, tokens, score in zip(self.page_ids, self.tokens, scores):
            page = self.pages[pid]
            chapter = self.chapters[page["chapter_id"]]
            if (score <= 0 or (grade is not None and chapter["grade"] != grade)
                    or (subject is not None and chapter["subject"] != subject) or search_terms.isdisjoint(tokens)):
                continue
            eligible.append((float(score), pid, chapter))
        eligible.sort(key=lambda entry: (-entry[0], entry[1]))
        return [{**self.pages[pid], "class": chapter["grade"], "subject": chapter["subject"],
                 "rrf_rank": rank, "text": self.text[pid]}
                for rank, (_, pid, chapter) in enumerate(eligible[:8], 1)]

    def quiz(self, *, grade, subject, chapter_id=None, count=5, priority=(), practiced=()):
        pool = [chapter for chapter in self.chapters.values() if chapter["grade"] == grade and chapter["subject"] == subject]
        if chapter_id:
            pool = [chapter for chapter in pool if chapter["id"] == chapter_id]
        if not pool:
            raise KeyError("Chapter not found in the selected class and subject")
        ranking = {item: index for index, item in enumerate(priority)}
        practiced = set(practiced)
        random.shuffle(pool)
        pool.sort(key=lambda chapter: (ranking.get(chapter["id"], len(ranking)), chapter["id"] in practiced))
        questions, keys = [], {}
        for chapter in pool[:count]:
            values = [chapter[key] for key in ("answer", "distractor_1", "distractor_2", "distractor_3")]
            random.shuffle(values)
            options = [{"id": option, "text": value} for option, value in zip("ABCD", values)]
            question_id = uuid.uuid4().hex
            questions.append({"question_id": question_id, "item_id": chapter["id"] + ":1", "chapter_id": chapter["id"],
                              "topic": chapter["title"], "question": chapter["question"], "question_type": "mcq",
                              "class": grade, "subject": subject, "options": options, "citations": []})
            keys[question_id] = {"correct_answer": next(option["id"] for option in options if option["text"] == chapter["answer"]),
                                 "explanation": chapter["explanation"]}
        return {"status": "ok", "quiz": {"class": grade, "subject": subject, "mode": "curriculum",
                                          "chapter_id": chapter_id, "questions": questions}, "answer_key": keys}
