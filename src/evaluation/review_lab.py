"""Private, loopback-only PCM-Bench annotation service."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from shutil import copyfile
import sqlite3

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from corpus.audit import CORPUS, ROOT, protected_pages, read_json, review_catalog, verify_staged_map
from extraction.pdf_source_guard import verify_source_pdf

from .contracts import load_jsonl, sha256_file
from .pcm_bench import private_path, validate_benchmark, write_jsonl

UI = Path(__file__).with_name("review_ui")
REVIEWER = re.compile(r"[a-z0-9][a-z0-9_.-]{1,47}")
FINISHED = {"approve", "correct"}


class Judgment(BaseModel):
    page_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    label: str = Field(pattern=r"^(direct|partial|abstention_support|irrelevant|unjudged)$")
    locator: str = Field(default="", max_length=1000)
    hard_negative: bool = False


class Review(BaseModel):
    revision: int = Field(ge=0)
    decision: str = Field(pattern=r"^(draft|approve|correct|reject|ambiguous)$")
    answerability: str = Field(pattern=r"^(answerable|unanswerable|out_of_scope)$")
    expected_answer: str = Field(max_length=12000)
    notes: str = Field(default="", max_length=12000)
    judgments: list[Judgment] = Field(default_factory=list, max_length=200)


class Export(BaseModel):
    version: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,59}$")
    reviewers: list[str] = Field(min_length=1, max_length=2)


def versioned_row(question, payload, reviewers):
    judgments, evidence, negatives = [], [], []
    abstention = []
    for item in payload["judgments"]:
        if item["label"] == "unjudged":
            continue
        page = item["page_id"]
        judgments.append({"page_id": page, "label": item["label"], "reviewers": reviewers})
        if item["label"] in {"direct", "partial"}:
            evidence.append({"page_id": page, "locator": item["locator"].strip()})
        if item["label"] == "abstention_support":
            abstention.append({"page_id": page, "locator": item["locator"].strip()})
        if item["hard_negative"]:
            negatives.append(page)
    return question | {
        "expected_answer": payload["expected_answer"].strip(), "answerability": payload["answerability"],
        "adjudication_state": "double_review" if len(reviewers) == 2 else "single_review",
        "reviewers": reviewers, "judgments": judgments, "evidence": evidence,
        "abstention_evidence": abstention, "hard_negative_page_ids": negatives,
    }


def agreement(payload):
    return (
        payload["answerability"], payload["expected_answer"].strip(),
        sorted((row["page_id"], row["label"], row["hard_negative"])
               for row in payload["judgments"] if row["label"] != "unjudged"),
    )


def review_status(decisions):
    if any(not item or item["decision"] == "draft" for item in decisions):
        return "incomplete"
    accepted = all(item["decision"] in FINISHED for item in decisions)
    if len(decisions) == 2:
        left, right = decisions
        if agreement(left) != agreement(right) or (not accepted and left["decision"] != right["decision"]):
            return "disagreement"
    if not accepted:
        return "unaccepted"
    return "agreement" if len(decisions) == 2 else "single_review"


def annotation_summary(items):
    comparable = 0
    matches = 0
    left_labels = Counter()
    right_labels = Counter()
    reviewed_by_both = 0
    exact_agreements = 0
    for item in items:
        reviews = [entry["review"] for entry in item["independent_reviews"]]
        if len(reviews) != 2 or any(not row or row["decision"] == "draft" for row in reviews):
            continue
        reviewed_by_both += 1
        exact_agreements += item["status"] == "agreement"
        left, right = ({label["page_id"]: label["label"] for label in row["judgments"]
                        if label["label"] != "unjudged"} for row in reviews)
        for page in left.keys() & right.keys():
            comparable += 1
            matches += left[page] == right[page]
            left_labels[left[page]] += 1
            right_labels[right[page]] += 1
    observed = matches / comparable if comparable else None
    expected = (sum(left_labels[label] * right_labels[label] for label in left_labels) / comparable**2
                if comparable else None)
    return {
        "status_counts": dict(Counter(item["status"] for item in items)),
        "questions_decided_by_both": reviewed_by_both, "accepted_exact_agreements": exact_agreements,
        "jointly_judged_pages": comparable, "page_label_agreement": observed,
        "page_label_cohen_kappa": (observed - expected) / (1 - expected)
        if expected is not None and expected < 1 else None,
    }


class Workspace:
    def __init__(self, packet: Path, page_map: Path):
        self.packet = private_path(packet)
        verify_staged_map(page_map)
        self.page_map = page_map
        self.snapshot = f"sha256:{sha256_file(CORPUS)}"
        self.catalog = review_catalog(page_map)
        rows = load_jsonl(self.packet)
        if any(row.get("split") != "validation" or row.get("adjudication_state") != "draft" for row in rows):
            raise ValueError("Review Lab accepts development drafts only")
        validate_benchmark(rows, self.catalog, self.snapshot, reviewed=False)
        self.rows = {row["query_id"]: row for row in rows}
        self.packet_hash = sha256_file(self.packet)
        self.root = self.packet.parent / f"review-{self.packet_hash[:12]}"
        self.root.mkdir(exist_ok=True)
        self.database = self.root / "reviews.sqlite3"
        self.chapters = {}
        self.pages = {}
        restricted = protected_pages()
        for chapter in read_json(page_map)["chapters"]:
            key = f"{chapter['class']}-{chapter['subject'].lower()}-{chapter['chapter_number']}"
            self.chapters[key] = chapter["chapter_title"]
            for page in chapter["mapped_physical_pages"]:
                if (chapter["source_sha256"], page["physical_pdf_page"]) in restricted:
                    continue
                self.pages[page["page_id"]] = page | {
                    "chapter_id": key, "chapter_title": chapter["chapter_title"],
                    "source_pdf": chapter["source_pdf"], "source_sha256": chapter["source_sha256"],
                    "grade": chapter["class"], "subject": chapter["subject"],
                }
        self.ensure_schema()
        self.verified = {}

    def ensure_schema(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS reviews (
                reviewer TEXT, query_id TEXT, revision INTEGER, payload TEXT, saved_at TEXT,
                PRIMARY KEY (reviewer, query_id)
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS review_revisions (
                reviewer TEXT, query_id TEXT, revision INTEGER, payload TEXT, saved_at TEXT,
                PRIMARY KEY (reviewer, query_id, revision)
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS assisted_reviewers (
                reviewer TEXT PRIMARY KEY, recorded_at TEXT NOT NULL
            )""")
            db.execute("INSERT OR IGNORE INTO review_revisions SELECT * FROM reviews")

    def match_page(self, question, page_id):
        page = self.pages.get(page_id)
        return page if page and (page["grade"], page["subject"]) == (question["grade"], question["subject"]) else None

    def saved(self, reviewer):
        with closing(sqlite3.connect(self.database)) as db:
            return {key: json.loads(value) | {"revision": rev, "saved_at": time}
                    for key, value, rev, time in db.execute(
                        "SELECT query_id,payload,revision,saved_at FROM reviews WHERE reviewer=?", (reviewer,))}

    def save(self, reviewer, question, review):
        payload = review.model_dump(exclude={"revision"})
        labels = [item.page_id for item in review.judgments]
        if len(labels) != len(set(labels)) or any(not self.match_page(question, key) for key in labels):
            raise HTTPException(422, "Evidence must use distinct eligible pages for this grade and subject.")
        if any(item.hard_negative and item.label != "irrelevant" for item in review.judgments):
            raise HTTPException(422, "Mark a page irrelevant before selecting it as a hard negative.")
        if review.decision in FINISHED:
            if review.decision == "correct" and not review.notes.strip():
                raise HTTPException(422, "Describe the correction in reviewer notes.")
            try:
                validate_benchmark([versioned_row(question, payload, [reviewer])],
                                   self.catalog, self.snapshot, reviewed=True)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        key = question["query_id"]
        now = datetime.now(timezone.utc).isoformat()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT revision,payload,saved_at FROM reviews WHERE reviewer=? AND query_id=?",
                             (reviewer, key)).fetchone()
            current = row[0] if row else 0
            if current != review.revision:
                raise HTTPException(409, "A newer save exists. Reload before editing this review.")
            if row:
                db.execute("INSERT OR IGNORE INTO review_revisions VALUES (?, ?, ?, ?, ?)",
                           (reviewer, key, *row))
            db.execute("INSERT INTO review_revisions VALUES (?, ?, ?, ?, ?)",
                       (reviewer, key, current + 1, json.dumps(payload), now))
            db.execute("INSERT OR REPLACE INTO reviews VALUES (?, ?, ?, ?, ?)",
                       (reviewer, key, current + 1, json.dumps(payload), now))
        return {"revision": current + 1, "saved_at": now}

    def archive_assisted(self, reviewer, version):
        reviewer = reviewer_id(reviewer)
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,59}", version):
            raise ValueError("Invalid export version")
        reviews = self.saved(reviewer)
        if set(reviews) != self.rows.keys() or any(row["decision"] == "draft" for row in reviews.values()):
            raise ValueError("Every question needs a saved decision before archiving the first pass")
        target = self.root / "exports" / version
        target.mkdir(parents=True, exist_ok=False)
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT OR IGNORE INTO assisted_reviewers VALUES (?, ?)",
                       (reviewer, datetime.now(timezone.utc).isoformat()))
            history = [{"query_id": key, "revision": rev, "review": json.loads(value), "saved_at": time}
                       for key, rev, value, time in db.execute(
                           "SELECT query_id,revision,payload,saved_at FROM review_revisions "
                           "WHERE reviewer=? ORDER BY query_id,revision", (reviewer,))]
        path = target / "ai-assisted-reviews.jsonl"
        write_jsonl(path, [{"query_id": key, "reviewer": reviewer, "review_method": "ai_assisted",
                            "review": reviews[key]} for key in sorted(reviews)])
        history_path = target / "available-revisions.jsonl"
        write_jsonl(history_path, history)
        manifest = {
            "dataset": "SmartEd-PCM-Bench", "schema_version": "1.1", "version": version,
            "review_method": "ai_assisted", "source_packet_sha256": self.packet_hash,
            "page_map_sha256": sha256_file(self.page_map), "corpus_snapshot": self.snapshot,
            "files": {file.name: {"rows": count, "sha256": sha256_file(file)}
                      for file, count in ((path, len(reviews)), (history_path, len(history)))},
            "splits": {},
        }
        manifest_path = target / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return manifest_path

    def export(self, data):
        reviewers = [reviewer_id(item) for item in data.reviewers]
        if len(reviewers) != len(set(reviewers)):
            raise HTTPException(422, "Choose distinct reviewer IDs.")
        with closing(sqlite3.connect(self.database)) as db:
            assisted = {row[0] for row in db.execute("SELECT reviewer FROM assisted_reviewers")}
        if assisted.intersection(reviewers):
            raise HTTPException(422, "AI-assisted reviews are archived separately and cannot enter independent exports.")
        reviews = [self.saved(reviewer) for reviewer in reviewers]
        rows = []
        ledger = []
        diagrams = {}
        excluded = Counter()
        for key, question in self.rows.items():
            decisions = [source.get(key) for source in reviews]
            status = review_status(decisions)
            ledger.append({"query_id": key, "query": question["query"], "grade": question["grade"],
                           "subject": question["subject"], "chapter_id": question["chapter_id"],
                           "status": status, "independent_reviews": [
                {"reviewer": reviewer, "review": decision} for reviewer, decision in zip(reviewers, decisions)
            ]})
            if status in {"incomplete", "unaccepted"}:
                excluded["incomplete_or_unaccepted"] += 1
                continue
            if status == "disagreement":
                excluded["reviewer_disagreement"] += 1
                continue
            row = versioned_row(question, decisions[0], reviewers)
            row["review_provenance"] = [
                {"reviewer": reviewer, "decision": decision["decision"], "notes": decision["notes"],
                 "saved_at": decision["saved_at"], "evidence_locators": {
                    item["page_id"]: item["locator"] for item in decision["judgments"] if item["locator"].strip()
                 }}
                for reviewer, decision in zip(reviewers, decisions)
            ]
            if row.get("image_path"):
                image = (self.packet.parent / row["image_path"]).resolve()
                if not image.is_relative_to(self.packet.parent) or not image.is_file():
                    raise HTTPException(422, "The reviewed diagram is missing.")
                relative = Path("diagrams") / f"{sha256_file(image)[:16]}.png"
                diagrams[relative] = image
                row["image_path"] = relative.as_posix()
                row["image_sha256"] = sha256_file(image)
            rows.append(row)
        if rows:
            try:
                validate_benchmark(rows, self.catalog, self.snapshot, reviewed=True)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        target = self.root / "exports" / data.version
        try:
            target.mkdir(parents=True, exist_ok=False)
        except FileExistsError as exc:
            raise HTTPException(409, "Use a new export version.") from exc
        for relative, image in diagrams.items():
            destination = target / relative
            destination.parent.mkdir(exist_ok=True)
            copyfile(image, destination)
        annotation_path = target / "independent-reviews.jsonl"
        write_jsonl(annotation_path, ledger)
        annotation_hash = sha256_file(annotation_path)
        queue = [{"query_id": item["query_id"], "resolution": None} for item in ledger
                 if item["status"] in {"disagreement", "unaccepted"}
                 and len(reviewers) == 2]
        write_jsonl(target / "adjudication-queue.jsonl", queue)
        path = target / "validation.jsonl"
        if rows:
            write_jsonl(path, [row | {"independent_reviews_sha256": annotation_hash} for row in rows])
        manifest = {
            "dataset": "SmartEd-PCM-Bench", "schema_version": "1.1", "version": data.version,
            "corpus_snapshot": self.snapshot, "page_map_sha256": sha256_file(self.page_map),
            "source_packet_sha256": self.packet_hash, "reviewers": reviewers, "excluded": dict(excluded),
            "independent_reviews": {"rows": len(ledger), "sha256": annotation_hash},
            "agreement": annotation_summary(ledger), "adjudication_queue_rows": len(queue),
            "splits": {"validation": {"rows": len(rows), "sha256": sha256_file(path)}} if rows else {},
        }
        (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return manifest | {"local_path": str((path if rows else annotation_path).relative_to(ROOT))}

    def render(self, record):
        import pymupdf

        pdf = ROOT / record["source_pdf"]
        stat = pdf.stat()
        freshness = (stat.st_size, stat.st_mtime_ns, record["source_sha256"])
        if self.verified.get(pdf) != freshness:
            verify_source_pdf(pdf, record["source_sha256"])
            self.verified[pdf] = freshness
        with pymupdf.open(pdf) as document:
            page = document.load_page(record["physical_pdf_page"] - 1)
            return page.get_pixmap(matrix=pymupdf.Matrix(1.45, 1.45), alpha=False).tobytes("png")


def reviewer_id(value):
    value = value.strip().casefold()
    if not REVIEWER.fullmatch(value):
        raise HTTPException(422, "Use a reviewer ID with 2–48 letters, digits, dots, underscores or hyphens.")
    return value


def create_review_app(workspace, port=8771):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    host = f"127.0.0.1:{port}"
    origin = f"http://{host}"

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.headers.get("host") != host or request.headers.get("origin") not in (None, origin):
            return JSONResponse({"detail": "Open this lab at its loopback URL."}, status_code=403)
        if request.method not in {"GET", "HEAD"} and request.headers.get("x-smarted-review") != "1":
            return JSONResponse({"detail": "Review client header required."}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        return response

    @app.get("/")
    def index():
        return FileResponse(UI / "index.html")

    @app.get("/ui/{name}")
    def asset(name: str):
        if name not in {"review.css", "review.js"}:
            raise HTTPException(404)
        return FileResponse(UI / name)

    def question(key):
        if key not in workspace.rows:
            raise HTTPException(404)
        return workspace.rows[key]

    @app.get("/api/packet")
    def packet(reviewer: str):
        reviews = workspace.saved(reviewer_id(reviewer))
        fields = ("query_id", "query", "chapter_id", "grade", "subject", "difficulty", "reasoning_type",
                  "expected_answer", "answerability", "source_provenance")
        return {"questions": [
            {key: row.get(key) for key in fields}
            | {"candidate_ids": [candidate["page_id"] for candidate in row.get("review_candidates", [])],
               "has_image": bool(row.get("image_path"))}
            for row in workspace.rows.values()
        ], "chapters": workspace.chapters, "reviews": reviews}

    @app.get("/api/pages/{key}")
    def pages(key: str, chapter: str):
        row = question(key)
        return [{k: item[k] for k in ("page_id", "physical_pdf_page", "printed_page", "chapter_title")}
                for item in workspace.pages.values() if item["chapter_id"] == chapter
                and workspace.match_page(row, item["page_id"])]

    @app.get("/api/page/{key}/{page_id}")
    def page(key: str, page_id: str):
        record = workspace.match_page(question(key), page_id)
        if not record:
            raise HTTPException(404)
        return Response(workspace.render(record), media_type="image/png")

    @app.get("/api/diagram/{key}")
    def diagram(key: str):
        image = question(key).get("image_path")
        path = (workspace.packet.parent / image).resolve() if image else None
        if not path or not path.is_relative_to(workspace.packet.parent) or path.suffix.lower() != ".png" or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type="image/png")

    @app.put("/api/review/{key}")
    def save(key: str, reviewer: str, review: Review):
        return workspace.save(reviewer_id(reviewer), question(key), review)

    @app.post("/api/export")
    def export(data: Export):
        return workspace.export(data)

    return app


def main():
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8771)
    parser.add_argument("--archive-assisted")
    parser.add_argument("--export-version")
    args = parser.parse_args()
    workspace = Workspace(args.packet, args.map)
    if args.archive_assisted:
        if not args.export_version:
            parser.error("Specify --export-version for the AI-assisted archive")
        print(workspace.archive_assisted(args.archive_assisted, args.export_version))
        return
    app = create_review_app(workspace, args.port)
    uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    main()
