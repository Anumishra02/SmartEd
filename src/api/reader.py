"""Read verified local textbook volumes without serving raw PDF files or paths."""

from collections import OrderedDict, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache, wraps
from hashlib import sha256
from pathlib import Path
import re
from statistics import median

from extraction.pdf_source_guard import SourcePDFError, source_record


class BookUnavailable(Exception):
    pass


@dataclass(frozen=True)
class BookSource:
    path: Path
    digest: str
    stamp: tuple


pdf_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="smarted-textbook")
documents = OrderedDict()


def on_pdf_worker(function):
    @wraps(function)
    def run(*args):
        return pdf_worker.submit(function, *args).result()
    return run


def open_verified_document(source):
    """Reuse open volumes on the single PDF worker. Never share a document across threads."""
    import pymupdf

    document = documents.pop(source, None)
    if document is not None:
        documents[source] = document
        return document
    content = source.path.read_bytes()
    if sha256(content).hexdigest() != source.digest:
        raise BookUnavailable("The textbook has changed since it was registered.")
    document = pymupdf.open(stream=content, filetype="pdf")
    documents[source] = document
    if len(documents) > 3:
        _, previous = documents.popitem(last=False)
        previous.close()
    return document


def normalized_title(title):
    title = re.sub(r"^\s*(?:chapter\s+)?\d+\s*[.\-:)]?\s*", "", title, flags=re.I)
    return " ".join(re.findall(r"\w+", title.casefold()))


@on_pdf_worker
@lru_cache(maxsize=16)
def pdf_inventory(source):
    pdf = open_verified_document(source)
    if not len(pdf):
        raise BookUnavailable("The registered textbook has no readable pages.")
    outline = defaultdict(set)
    for _, title, page in pdf.get_toc():
        if 1 <= page <= len(pdf):
            outline[normalized_title(title)].add(page)
    sizes = [page.rect for page in pdf]
    aspect = median(rect.width / rect.height for rect in sizes if rect.height > 0)
    return len(pdf), round(aspect, 4), dict(outline)


@on_pdf_worker
@lru_cache(maxsize=24)
def render_texture(source, number, dpi):
    import pymupdf

    page = open_verified_document(source)[number - 1]
    scale = min(dpi / 72, 3000 / max(page.rect.width, page.rect.height))
    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")


@on_pdf_worker
@lru_cache(maxsize=24)
def page_words(source, number):
    import pymupdf

    page = open_verified_document(source)[number - 1]
    width, height = page.rect.width, page.rect.height
    rotated = page.rotation_matrix
    words = []
    for x0, y0, x1, y1, text, *_ in page.get_text("words", sort=True)[:4000]:
        rect = pymupdf.Rect(x0, y0, x1, y1) * rotated
        words.append([round(rect.x0 / width, 5), round(rect.y0 / height, 5),
                      round(rect.width / width, 5), round(rect.height / height, 5), text])
    return {"aspect": width / height, "words": words}


@on_pdf_worker
@lru_cache(maxsize=4)
def chemistry_unit_openers(source, units):
    """Identify explicit Class 12 unit headings without changing the corpus page map."""
    import pymupdf

    matches = defaultdict(list)
    for index, page in enumerate(open_verified_document(source), start=1):
        result = page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)
        spans = [span for block in result["blocks"] for line in block.get("lines", ()) for span in line["spans"]
                 if span["size"] >= 11 and span["bbox"][1] <= page.rect.height * .36]
        heading = " ".join(span["text"] for span in spans)
        if not re.search(r"\bobjectives\b", heading, re.I) or not any(span["size"] >= 23 for span in spans):
            continue
        words = set(normalized_title(heading).split())
        for number, title in units:
            terms = {token for token in normalized_title(title).split() if len(token) >= 4}
            if (terms and len(terms & words) * 2 >= len(terms) and
                    re.search(rf"\bunit\s+{number}\b", heading, re.I)):
                matches[number].append(index)
    return {number: pages[0] for number, pages in matches.items() if len(pages) == 1}


class TextbookLibrary:
    def __init__(self, curriculum):
        self.curriculum = curriculum
        self.volumes = {}
        for chapter, (path, digest) in curriculum.book_sources.items():
            volume = self.volumes.setdefault(digest, {"path": path, "chapters": []})
            if volume["path"] == path:
                volume["chapters"].append(chapter)

    def source(self, book):
        volume = self.volumes.get(book)
        if not volume:
            raise BookUnavailable("This textbook is unavailable in the current catalog.")
        path = (self.curriculum.root / volume["path"]).resolve()
        try:
            record = source_record(path)
            if record.get("status") != "active" or record.get("source_sha256", "").strip().lower() != book:
                raise BookUnavailable("This textbook is unavailable in the local reader.")
            stat = path.stat()
            return BookSource(path, book, (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
        except (OSError, SourcePDFError):
            raise BookUnavailable("The registered textbook PDF is unavailable on this device.") from None

    def for_chapter(self, chapter_id):
        entry = self.curriculum.book_sources.get(chapter_id)
        if not entry or chapter_id not in self.volumes[entry[1]]["chapters"]:
            raise BookUnavailable("A textbook PDF is unavailable for this chapter. You can still read its SmartEd study note.")
        book = entry[1]
        source = self.source(book)
        count, aspect, outline = pdf_inventory(source)
        chapter = self.curriculum.chapters[chapter_id]
        part = re.search(r"part[-_ ]*(\d+)", source.path.stem, re.I)
        title = f"Class {chapter['grade']} {chapter['subject']}" + (f" · Part {part[1]}" if part else "")
        contents, printed = [], {}
        for key in self.volumes[book]["chapters"]:
            item = self.curriculum.chapters[key]
            pages = [self.curriculum.pages[pid] for pid in item["pages"]
                     if self.curriculum.pages[pid]["source_sha256"] == book
                     and 1 <= self.curriculum.pages[pid]["physical_pdf_page"] <= count]
            for page in pages:
                if page.get("printed_page") is not None:
                    printed[page["physical_pdf_page"]] = page["printed_page"]
            outline_pages = outline.get(normalized_title(item["title"]), ())
            start = min((page["physical_pdf_page"] for page in pages), default=None)
            locator = "page_map" if start is not None else None
            if start is None and len(outline_pages) == 1:
                start = next(iter(outline_pages))
                locator = "pdf_outline"
            contents.append({"id": key, "title": item["title"], "page": start, "locator": locator})
        if chapter["grade"] == 12 and chapter["subject"] == "Chemistry":
            missing = tuple((self.curriculum.chapters[item["id"]]["number"], item["title"])
                            for item in contents if item["page"] is None)
            if missing:
                openers = chemistry_unit_openers(source, missing)
                for item in contents:
                    number = self.curriculum.chapters[item["id"]]["number"]
                    if item["page"] is None and number in openers:
                        item.update(page=openers[number], locator="pdf_unit_heading")
        target = next(item for item in contents if item["id"] == chapter_id)
        return {"id": book, "title": title, "grade": chapter["grade"], "subject": chapter["subject"], "page_count": count,
                "aspect": aspect, "contents": contents, "printed_pages": printed, "chapter_start": target["page"]}
