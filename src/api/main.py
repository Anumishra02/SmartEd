"""SmartEd local student application and JSON API."""
from contextlib import asynccontextmanager
from contextvars import ContextVar
import logging
import os
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from extraction.pdf_source_guard import SourcePDFError, verify_source_pdf
from quiz.engine import QuizEngine
from quiz.session import QuizSessionManager
from rag.generator import provider_from_environment
from rag.image_input import MAX_IMAGE_BYTES, ImageInputError, validate_image
from rag.pipeline import RAGPipeline
from rag.retriever import HybridRetriever

from .curriculum import ROOT, Curriculum, terms
from .student import StudentStore

STATIC = Path(__file__).with_name("static")
COOKIE = "smarted_student"
Grade = Literal[11, 12]
QueryGrade = Annotated[int, Query(ge=11, le=12)]
Subject = Literal["Physics", "Chemistry", "Mathematics"]
Chapter = Annotated[str, StringConstraints(pattern=r"^(11|12)-(physics|chemistry|mathematics)-[0-9]{1,2}$")]
Answer = Annotated[str, StringConstraints(max_length=3000)]
logger = logging.getLogger(__name__)


def hybrid_artifacts_available(root: Path = ROOT) -> bool:
    """Return true only when all local artifacts required by HybridRetriever exist."""
    required = (
        root / "reports/pcm_chapter_page_map_v2.json",
        root / "data/processed/retrieval_chunks_v1/chunks_400.jsonl",
        root / "data/processed/retrieval_chunks_dense_v1/chunks_200.jsonl",
        root / "data/processed/dense_index_v1/index_manifest.json",
        root / "data/processed/pcm_pages_v1.jsonl",
    )
    return all(path.is_file() for path in required)


class Profile(BaseModel):
    name: str = Field(max_length=60)
    grade: Grade


class LessonUpdate(BaseModel):
    completed: bool | None = None
    saved: bool | None = None


class Scope(BaseModel):
    grade: Grade
    subject: Subject


class Ask(Scope):
    question: str = Field(min_length=2, max_length=1200)


class Practice(Scope):
    chapter_id: Chapter | None = None
    count: int = Field(default=5, ge=1, le=10)
    mode: Literal["curriculum", "ai"] = "curriculum"
    difficulty: Literal["easy", "medium", "hard"] = "medium"


class Submission(BaseModel):
    answers: dict[str, Answer] = Field(max_length=20)


class Review(BaseModel):
    recalled: bool


class Retrieval:
    """Load the validated hybrid index once, with offline lexical fallback."""
    def __init__(self, curriculum, enabled):
        self.curriculum = curriculum
        self.enabled = enabled
        self.hybrid = None
        self.lock = Lock()
        self._trace = ContextVar("retrieval_trace", default=None)
        self._initialization_failure = None

    @property
    def last_trace(self):
        return self._trace.get() or {"mode": "not_run", "fallback_reason": None}

    def _finish(self, rows, mode, fallback_reason=None):
        self._trace.set({"mode": mode, "fallback_reason": fallback_reason, "returned_count": len(rows)})
        logger.info("retrieval_completed", extra={
            "retrieval_mode": mode, "fallback_reason": fallback_reason,
            "returned_count": len(rows),
        })
        return rows

    def retrieve(self, query, *, subject=None, grade=None):
        if not terms(query):
            return self._finish([], "empty_query")
        if subject and grade:
            notes = self.curriculum.notes_for(query, grade, subject)
            if notes and notes[0]["page_count"] == 0:
                return self._finish([], "out_of_scope", "chapter_has_no_mapped_textbook_pages")
        if self.enabled and self.hybrid is None:
            with self.lock:
                if self.enabled and self.hybrid is None:
                    try:
                        self.hybrid = HybridRetriever()
                    except (OSError, ValueError, RuntimeError) as exc:
                        logger.warning("Hybrid retrieval unavailable, using BM25 (%s)", type(exc).__name__)
                        self._initialization_failure = type(exc).__name__
                        self.enabled = False
        if self.hybrid:
            # Require some lexical evidence for out-of-scope queries before sending context to a provider.
            lexical = self.curriculum.retrieve(query, subject=subject, grade=grade)
            if not lexical:
                return self._finish([], "lexical_gate", "no_lexical_evidence")
            rows = self.hybrid.retrieve(query, subject=subject, grade=grade)
            return self._finish(rows, "hybrid")
        rows = self.curriculum.retrieve(query, subject=subject, grade=grade)
        mode = "bm25_fallback" if self._initialization_failure else "bm25"
        return self._finish(rows, mode, self._initialization_failure)


def public_evidence(payload):
    for key in ("evidence", "citations"):
        payload[key] = [{k: v for k, v in item.items() if k not in {"source_pdf", "rrf_score"}}
                        for item in payload.get(key, [])]
    return payload


def create_app(db_path=None, *, curriculum=None, use_hybrid=True, provider=None):
    db_path = Path(db_path or os.environ.get("SMARTED_DB", ROOT / "data/smarted/students.sqlite3"))

    @asynccontextmanager
    async def lifespan(app):
        app.state.catalog = curriculum if curriculum is not None else Curriculum()
        app.state.sessions = QuizSessionManager(db_path)
        app.state.students = StudentStore(db_path)
        active_provider = provider if provider is not None else provider_from_environment()
        app.state.provider = active_provider
        hybrid_enabled = bool(
            use_hybrid and app.state.catalog.root == ROOT and hybrid_artifacts_available(ROOT)
        )
        app.state.retrieval = Retrieval(app.state.catalog, hybrid_enabled)
        app.state.tutor = RAGPipeline(retriever=app.state.retrieval, generator=active_provider)
        app.state.quiz = QuizEngine(retriever=app.state.retrieval, provider=active_provider)
        yield

    app = FastAPI(title="SmartEd", version="1.0", lifespan=lifespan)
    app.mount("/assets", StaticFiles(directory=STATIC), name="assets")

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        if request.url.path == "/":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' blob:; style-src 'self'; "
                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
            )
        return response

    def owner(request: Request, token: Annotated[str | None, Cookie(alias=COOKIE)] = None):
        if token and len(token) == 43:
            with request.app.state.students.connection() as db:
                if db.execute("SELECT 1 FROM learners WHERE id=?", (token,)).fetchone():
                    return token
        raise HTTPException(401, "Open a SmartEd student session first.")

    Learner = Annotated[str, Depends(owner)]

    def catalog_entry(chapter_id):
        chapter = app.state.catalog.chapters.get(chapter_id)
        if chapter is None:
            raise HTTPException(404, "Chapter not found.")
        return chapter

    def features():
        active = app.state.provider
        retrieval = app.state.retrieval
        return {
            "ai": active is not None,
            "vision": bool(getattr(active, "vision_enabled", False)),
            "textbook_pages": len(app.state.catalog.text),
            "textbook_assets_available": bool(app.state.catalog.text),
            "hybrid_retrieval_enabled": bool(retrieval.enabled or retrieval.hybrid),
            "chapter_count": len(app.state.catalog.chapters),
        }

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/api/health")
    def health():
        capability = features()
        return {
            "status": "ok",
            "mode": "ai" if capability["ai"] else "offline",
            "chapters": capability["chapter_count"],
            "textbook_assets": capability["textbook_assets_available"],
            "hybrid_retrieval": capability["hybrid_retrieval_enabled"],
        }

    @app.get("/api/session")
    def session(response: Response, token: Annotated[str | None, Cookie(alias=COOKIE)] = None):
        student, fresh = app.state.students.identify(token)
        if fresh:
            response.set_cookie(COOKIE, student, max_age=365 * 24 * 60 * 60, httponly=True, samesite="lax",
                                secure=os.environ.get("SMARTED_SECURE_COOKIE") == "1")
        return {"profile": app.state.students.profile(student), "features": features()}

    @app.put("/api/profile")
    def profile(body: Profile, student: Learner):
        return app.state.students.update_profile(student, body.name.strip(), body.grade)

    @app.get("/api/dashboard")
    def dashboard(grade: QueryGrade, student: Learner):
        return app.state.students.dashboard(student, app.state.catalog, grade)

    @app.get("/api/chapters")
    def chapters(grade: QueryGrade, student: Learner, subject: Subject | None = None):
        return app.state.catalog.list(grade, subject)

    @app.get("/api/chapters/{chapter_id}")
    def lesson(chapter_id: Chapter, student: Learner):
        catalog_entry(chapter_id)
        return app.state.catalog.lesson(chapter_id)

    @app.put("/api/chapters/{chapter_id}/activity")
    def lesson_activity(chapter_id: Chapter, body: LessonUpdate, student: Learner):
        catalog_entry(chapter_id)
        app.state.students.lesson(student, chapter_id, body.completed, body.saved)
        return {"status": "ok"}

    @app.get("/api/pages/{page_id}")
    def page_preview(page_id: str, student: Learner):
        import pymupdf

        page = app.state.catalog.pages.get(page_id)
        if not page:
            raise HTTPException(404, "Textbook page not found.")
        path = app.state.catalog.root / page["source_pdf"]
        try:
            verify_source_pdf(path, page["source_sha256"], ("active",))
            with pymupdf.open(path) as source:
                data = source[page["physical_pdf_page"] - 1].get_pixmap(dpi=145, alpha=False).tobytes("png")
        except (SourcePDFError, OSError, RuntimeError, IndexError):
            raise HTTPException(404, "The verified source PDF is unavailable on this device.") from None
        return Response(data, media_type="image/png")

    @app.post("/api/tutor")
    def tutor(body: Ask, student: Learner):
        question = body.question.strip()
        if len(question) < 2:
            raise HTTPException(422, "Enter a question.")
        response = public_evidence(app.state.tutor.ask_text(question, body.subject, body.grade))
        response["study_notes"] = (app.state.catalog.notes_for(question, body.grade, body.subject)
                                   if response["status"] != "ok" else [])
        return response

    @app.post("/api/tutor/image")
    def tutor_image(student: Learner, grade: Annotated[str, Form()], subject: Annotated[Subject, Form()],
                    image: Annotated[UploadFile, File()], question: Annotated[str, Form(max_length=1200)] = ""):
        if grade not in {"11", "12"}:
            raise HTTPException(422, "Choose Class 11 or Class 12.")
        try:
            data = image.file.read(MAX_IMAGE_BYTES + 1)
            if not features()["vision"]:
                validate_image(data, image.content_type or "")
                raise HTTPException(503, "Photo tutoring requires a configured vision model.")
            return public_evidence(app.state.tutor.ask_image(data, image.content_type or "", subject, int(grade), question=question))
        except ImageInputError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            image.file.close()

    @app.post("/api/practice")
    def practice(body: Practice, student: Learner):
        chapter = catalog_entry(body.chapter_id) if body.chapter_id else None
        if chapter and (chapter["grade"], chapter["subject"]) != (body.grade, body.subject):
            raise HTTPException(422, "Choose a chapter in the selected class and subject.")
        if body.mode == "ai":
            if not features()["ai"]:
                raise HTTPException(503, "AI practice requires a configured text model.")
            result = app.state.quiz.generate_quiz_with_keys(subject=body.subject, grade=body.grade,
                question_count=body.count, difficulty=body.difficulty, topic=chapter["title"] if chapter else None)
            if result["status"] == "ok":
                result["quiz"]["mode"] = "ai"
                for question in result["quiz"]["questions"]:
                    public_evidence(question)
        else:
            progress = app.state.students.dashboard(student, app.state.catalog, body.grade)
            priority = [item["id"] for item in progress["revision"] if item["ready"]]
            result = app.state.catalog.quiz(grade=body.grade, subject=body.subject, chapter_id=body.chapter_id,
                                            count=body.count, priority=priority, practiced=progress["practiced_chapters"])
        return app.state.sessions.create_session(quiz_result=result, owner_id=student)

    @app.get("/api/practice/{session_id}")
    def get_practice(session_id: str, student: Learner):
        try:
            quiz = app.state.sessions.get_quiz(session_id, owner_id=student)
            if quiz["submitted"]:
                quiz["feedback"] = app.state.sessions.get_feedback(session_id, owner_id=student)
            return quiz
        except KeyError:
            raise HTTPException(404, "Practice session not found.") from None

    @app.post("/api/practice/{session_id}/submit")
    def submit(session_id: str, body: Submission, student: Learner):
        try:
            return app.state.sessions.submit_answers(session_id, body.answers, owner_id=student)
        except KeyError:
            raise HTTPException(404, "Practice session not found.") from None
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/api/revision/{chapter_id}")
    def revise(chapter_id: Chapter, body: Review, student: Learner):
        chapter = catalog_entry(chapter_id)
        progress = app.state.students.dashboard(student, app.state.catalog, chapter["grade"])
        missed_again = any(item["id"] == chapter_id and item["missed"] for item in progress["revision"])
        return {"due": app.state.students.review(student, chapter_id, body.recalled, missed_again=missed_again)}

    return app


app = create_app()
