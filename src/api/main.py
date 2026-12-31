"""SmartEd local student application and JSON API."""
from contextlib import asynccontextmanager
from contextvars import ContextVar
from hashlib import sha256
import logging
import os
import smtplib
import time
from email.message import EmailMessage
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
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
from .auth import AuthStore, DuplicateEmailError
from .limits import RequestBodyLimit
from .reader import BookUnavailable, TextbookLibrary, page_words, pdf_inventory, render_texture
from google.oauth2 import id_token as google_id_token
from google.auth.transport.requests import Request as GoogleRequest

STATIC = Path(__file__).with_name("static")
COOKIE = "smarted_student"
AUTH_COOKIE = "smarted_auth"
Grade = Literal[11, 12]
QueryGrade = Annotated[int, Query(ge=11, le=12)]
Subject = Literal["Physics", "Chemistry", "Mathematics"]
Chapter = Annotated[str, StringConstraints(pattern=r"^(11|12)-(physics|chemistry|mathematics)-[0-9]{1,2}$")]
BookID = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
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


class Register(BaseModel):
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    name: str = Field(min_length=1, max_length=60)
    grade: Grade
    password: str = Field(min_length=12, max_length=128)


class Login(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class GoogleLogin(BaseModel):
    credential: str = Field(min_length=20, max_length=10000)


class EmailRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)


class ResetPassword(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=12, max_length=128)


class VerifyEmail(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class Profile(BaseModel):
    name: str = Field(max_length=60)
    grade: Grade


class LessonUpdate(BaseModel):
    completed: bool | None = None
    saved: bool | None = None


class ReadingPosition(BaseModel):
    page: int = Field(ge=1)


class ReadingBookmark(BaseModel):
    note: str = Field(default="", max_length=300)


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
    def __init__(self, curriculum, enabled, *, dense_only=False, note_evidence=False):
        self.curriculum = curriculum
        self.enabled = enabled
        self.dense_only = dense_only
        self.note_evidence = note_evidence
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
                if self.note_evidence and not self.curriculum.text:
                    return self._finish([{
                        "page_id": sha256(f'{note["id"]}\n{note["study_note"]}'.encode()).hexdigest(),
                        "source_kind": "study_note", "chapter_id": note["id"], "chapter_title": note["title"],
                        "class": note["grade"], "subject": note["subject"], "text": note["study_note"],
                        "rrf_rank": rank,
                    } for rank, note in enumerate(notes, 1)], "study_notes")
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
            if self.dense_only:
                rows = self.hybrid.retrieve(query, subject=subject, grade=grade, dense_only=True)
                return self._finish(rows, "minilm_dense")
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


def create_app(db_path=None, *, curriculum=None, use_hybrid=None, provider=None):
    db_path = Path(db_path or os.environ.get("SMARTED_DB", ROOT / "data/smarted/students.sqlite3"))

    @asynccontextmanager
    async def lifespan(app):
        app.state.catalog = curriculum if curriculum is not None else Curriculum()
        app.state.reader = TextbookLibrary(app.state.catalog)
        app.state.sessions = QuizSessionManager(db_path)
        app.state.students = StudentStore(db_path)
        app.state.auth = AuthStore(db_path)
        active_provider = provider if provider is not None else provider_from_environment()
        app.state.provider = active_provider
        prefer_hybrid = os.getenv("SMARTED_RETRIEVAL", "bm25") == "hybrid" if use_hybrid is None else use_hybrid
        hybrid_enabled = bool(
            prefer_hybrid and app.state.catalog.root == ROOT and hybrid_artifacts_available(ROOT)
        )
        app.state.retrieval = Retrieval(app.state.catalog, hybrid_enabled,
                                        note_evidence=active_provider is not None)
        app.state.tutor = RAGPipeline(retriever=app.state.retrieval, generator=active_provider)
        app.state.quiz = QuizEngine(retriever=app.state.retrieval, provider=active_provider)
        yield

    app = FastAPI(title="SmartEd", version="1.0", lifespan=lifespan)
    app.add_middleware(RequestBodyLimit, image_limit=MAX_IMAGE_BYTES)
    app.mount("/assets", StaticFiles(directory=STATIC), name="assets")

    @app.middleware("http")
    async def same_origin_mutations(request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path.startswith("/api/"):
            origin = request.headers.get("origin")
            host = request.headers.get("host")
            fetch_site = request.headers.get("sec-fetch-site")
            if origin and host:
                from urllib.parse import urlsplit
                if urlsplit(origin).netloc.lower() != host.lower():
                    return JSONResponse(status_code=403, content={"detail": "Cross-origin request rejected."})
            if fetch_site == "cross-site":
                return JSONResponse(status_code=403, content={"detail": "Cross-origin request rejected."})
        return await call_next(request)

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        if request.url.path in {"/", "/auth", "/auth/verify", "/auth/reset"}:
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self' https://accounts.google.com/gsi/client; "
                "frame-src https://accounts.google.com; connect-src 'self' https://accounts.google.com; "
                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
            )
        return response

    rate_events: dict[tuple[str, str], list[float]] = {}
    rate_lock = Lock()
    last_sweep = time.monotonic()

    def enforce_rate_limit(request: Request, action: str, limit: int = 8, window: int = 900):
        nonlocal last_sweep
        client = request.client.host if request.client else "unknown"
        key = (action, client)
        now = time.monotonic()
        with rate_lock:
            if now - last_sweep >= 60:
                for expired in [key for key, stamps in rate_events.items() if now - stamps[-1] >= 900]:
                    del rate_events[expired]
                last_sweep = now
            recent = [stamp for stamp in rate_events.get(key, []) if now - stamp < window]
            if len(recent) >= limit or (key not in rate_events and len(rate_events) >= 8192):
                raise HTTPException(429, "Too many attempts. Please wait and try again.",
                                    headers={"Retry-After": str(window)})
            recent.append(now)
            rate_events[key] = recent

    def owner(
        request: Request,
        token: Annotated[str | None, Cookie(alias=COOKIE)] = None,
        auth_token: Annotated[str | None, Cookie(alias=AUTH_COOKIE)] = None,
    ):
        account = request.app.state.auth.authenticate(auth_token)
        if account and account["email_verified"]:
            learner_id = request.app.state.auth.learner_id(account["id"])
            if learner_id:
                return learner_id
        if token and len(token) == 43:
            with request.app.state.students.connection() as db:
                if db.execute("SELECT 1 FROM learners WHERE id=? AND user_id IS NULL", (token,)).fetchone():
                    return token
        raise HTTPException(401, "Open a SmartEd student or account session first.")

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

    @app.get("/auth", include_in_schema=False)
    @app.get("/auth/verify", include_in_schema=False)
    @app.get("/auth/reset", include_in_schema=False)
    def auth_page():
        return FileResponse(STATIC / "auth.html", headers={"Cache-Control": "no-cache"})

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

    def set_auth_cookie(response: Response, raw: str):
        response.set_cookie(AUTH_COOKIE, raw, max_age=14 * 24 * 60 * 60, httponly=True,
                            secure=os.environ.get("SMARTED_SECURE_COOKIE") == "1",
                            samesite="lax", path="/")

    def send_auth_email(to: str, subject: str, body: str):
        host = os.environ.get("SMARTED_SMTP_HOST")
        if not host:
            raise HTTPException(503, "Email delivery is not configured on this SmartEd server.")
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = os.environ.get("SMARTED_EMAIL_FROM", "SmartEd <no-reply@localhost>")
        message["To"] = to
        message.set_content(body)
        port = int(os.environ.get("SMARTED_SMTP_PORT", "587"))
        with smtplib.SMTP(host, port, timeout=10) as server:
            server.starttls()
            username = os.environ.get("SMARTED_SMTP_USERNAME")
            password = os.environ.get("SMARTED_SMTP_PASSWORD")
            if username and password:
                server.login(username, password)
            server.send_message(message)

    def auth_link(path: str, token: str):
        base = os.environ.get("SMARTED_PUBLIC_URL", "http://127.0.0.1:8765").rstrip("/")
        return f"{base}/auth/{path}?token={token}"

    @app.get("/api/session")
    def session(request: Request, response: Response, token: Annotated[str | None, Cookie(alias=COOKIE)] = None,
                auth_token: Annotated[str | None, Cookie(alias=AUTH_COOKIE)] = None):
        enforce_rate_limit(request, "session", limit=40, window=60)
        account = app.state.auth.authenticate(auth_token)
        if account and account["email_verified"]:
            learner = app.state.auth.learner_id(account["id"])
            return {"profile": app.state.students.profile(learner), "features": features(),
                    "auth": {"authenticated": True, "email": account["email"], "name": account["name"], "provider": "account"}}
        student, fresh = app.state.students.identify(token)
        if fresh:
            response.set_cookie(COOKIE, student, max_age=365 * 24 * 60 * 60, httponly=True, samesite="lax",
                                secure=os.environ.get("SMARTED_SECURE_COOKIE") == "1", path="/")
        return {"profile": app.state.students.profile(student), "features": features(),
                "auth": {"authenticated": False, "guest": True}}

    @app.get("/api/auth/config")
    def auth_config():
        return {"google_client_id": os.environ.get("GOOGLE_CLIENT_ID", "")}

    @app.post("/api/auth/register")
    def register(body: Register, request: Request, guest_token: Annotated[str | None, Cookie(alias=COOKIE)] = None):
        enforce_rate_limit(request, 'register', limit=5)
        resumed = False
        try:
            result = app.state.auth.register(body.email, body.name, body.grade, body.password, guest_token)
        except DuplicateEmailError:
            result = app.state.auth.issue_verification(body.email)
            if not result:
                raise HTTPException(409, {
                    "code": "email_already_linked",
                    "message": "This email is already linked to a SmartEd account.",
                }) from None
            resumed = True

        url = auth_link("verify", result["verification_token"])
        if not os.environ.get("SMARTED_SMTP_HOST"):
            if os.environ.get("SMARTED_DEV_AUTH_LINKS") == "1" and os.environ.get("SMARTED_ENV", "development") != "production":
                return {
                    "status": "verification_required",
                    "message": "Local development mode: open the verification link below to activate your account.",
                    "verification_url": url,
                    "registration_resumed": resumed,
                }
            app.state.auth.cancel_pending_registration(result["user_id"], guest_token)
            raise HTTPException(
                503,
                "Email delivery is not configured. Configure SMTP, or enable SMARTED_DEV_AUTH_LINKS=1 for local-only testing."
            )

        try:
            send_auth_email(
                result["email"],
                "Verify your SmartEd account",
                f"Welcome to SmartEd. Verify your email using this link (valid for one hour):\\n\\n{url}"
            )
        except Exception:
            app.state.auth.cancel_pending_registration(result["user_id"], guest_token)
            logger.exception("SmartEd verification email delivery failed")
            raise HTTPException(503, "SmartEd could not send the verification email. Please try again later.") from None

        return {"status": "verification_sent", "message": "Check your email for a verification link.",
                "registration_resumed": resumed}

    @app.post("/api/auth/verify")
    def verify_email(body: VerifyEmail):
        if not app.state.auth.verify_email(body.token):
            raise HTTPException(400, "This verification link is invalid or expired.")
        return {"status": "verified"}

    @app.post("/api/auth/login")
    def login(body: Login, response: Response, request: Request):
        enforce_rate_limit(request, 'login')
        user = app.state.auth.user_by_email(body.email)
        if not app.state.auth.verify_password(user, body.password):
            raise HTTPException(401, "Email or password is incorrect.")
        if not user["email_verified"]:
            raise HTTPException(403, "Verify your email before signing in.")
        raw, account = app.state.auth.create_session(user["id"])
        set_auth_cookie(response, raw)
        response.delete_cookie(COOKIE, path="/")
        return {"status": "ok", "profile": {"name": account["name"], "grade": account["grade"]},
                "auth": {"authenticated": True, "email": account["email"], "provider": "password"}}

    @app.post("/api/auth/google")
    def google_login(body: GoogleLogin, response: Response, request: Request,
                     guest_token: Annotated[str | None, Cookie(alias=COOKIE)] = None):
        enforce_rate_limit(request, 'google-login')
        client_id = os.environ.get("GOOGLE_CLIENT_ID")
        if not client_id:
            raise HTTPException(503, "Google sign-in is not configured on this SmartEd server.")
        try:
            claims = google_id_token.verify_oauth2_token(body.credential, GoogleRequest(), client_id)
            if not claims.get("email_verified") or not claims.get("sub") or not claims.get("email"):
                raise ValueError("Google account email is not verified.")
            user = app.state.auth.find_or_create_google_user(
                claims["email"], claims.get("name") or claims["email"],
                claims["sub"], guest_id=guest_token,
            )
        except Exception as exc:
            logger.warning("Google sign-in rejected: %s", type(exc).__name__)
            raise HTTPException(401, "Google sign-in could not be verified.") from None
        raw, account = app.state.auth.create_session(user["id"])
        set_auth_cookie(response, raw)
        response.delete_cookie(COOKIE, path="/")
        return {"status": "ok", "profile": {"name": account["name"], "grade": account["grade"]},
                "auth": {"authenticated": True, "email": account["email"], "provider": "google"}}

    @app.post("/api/auth/logout")
    def logout(response: Response, auth_token: Annotated[str | None, Cookie(alias=AUTH_COOKIE)] = None):
        app.state.auth.logout(auth_token)
        response.delete_cookie(AUTH_COOKIE, path="/")
        return {"status": "ok"}

    @app.post("/api/auth/logout-all")
    def logout_all(response: Response, auth_token: Annotated[str | None, Cookie(alias=AUTH_COOKIE)] = None):
        account = app.state.auth.authenticate(auth_token)
        if not account:
            raise HTTPException(401, "Sign in to manage account sessions.")
        app.state.auth.logout_all(account["id"])
        response.delete_cookie(AUTH_COOKIE, path="/")
        return {"status": "ok"}

    @app.post("/api/auth/forgot-password")
    def forgot_password(body: EmailRequest, request: Request):
        enforce_rate_limit(request, 'forgot-password', limit=5)
        token = app.state.auth.issue_reset(body.email)
        if token:
            url = auth_link("reset", token)
            try:
                send_auth_email(body.email, "Reset your SmartEd password",
                                f"Use this one-time link (valid for one hour):\\n\\n{url}")
            except HTTPException:
                logger.warning("Password reset email delivery is not configured.")
        return {"status": "ok", "message": "If an account exists, password reset instructions will be sent."}

    @app.post("/api/auth/reset-password")
    def reset_password(body: ResetPassword):
        try:
            success = app.state.auth.reset_password(body.token, body.password)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not success:
            raise HTTPException(400, "This password reset link is invalid or expired.")
        return {"status": "ok"}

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
        page = app.state.catalog.pages.get(page_id)
        if not page:
            raise HTTPException(404, "Textbook page not found.")
        path = app.state.catalog.root / page["source_pdf"]
        try:
            import pymupdf

            verify_source_pdf(path, page["source_sha256"], ("active",))
            with pymupdf.open(path) as source:
                data = source[page["physical_pdf_page"] - 1].get_pixmap(dpi=145, alpha=False).tobytes("png")
        except (SourcePDFError, OSError, RuntimeError, IndexError, ImportError):
            raise HTTPException(404, "The verified source PDF is unavailable on this device.") from None
        return Response(data, media_type="image/png")

    def reader_page(book, page):
        try:
            source = app.state.reader.source(book)
            count, _, _ = pdf_inventory(source)
        except BookUnavailable as error:
            raise HTTPException(404, str(error)) from None
        except (OSError, RuntimeError, ValueError, ImportError):
            raise HTTPException(404, "The registered textbook PDF could not be opened.") from None
        if not 1 <= page <= count:
            raise HTTPException(404, "This page is outside the textbook.")
        return source

    @app.get("/api/reader/chapters/{chapter_id}")
    def reader_book(chapter_id: Chapter, student: Learner):
        catalog_entry(chapter_id)
        try:
            book = app.state.reader.for_chapter(chapter_id)
        except BookUnavailable as error:
            raise HTTPException(404, str(error)) from None
        except (OSError, RuntimeError, ValueError, ImportError):
            raise HTTPException(404, "The registered textbook PDF could not be opened.") from None
        return book | {"reading": app.state.students.reading_state(student, book["id"], book["page_count"])}

    @app.get("/api/reader/books/{book}/pages/{page}")
    def reader_texture(book: BookID, page: int, student: Learner, dpi: Literal["110", "170", "240"] = "110"):
        source = reader_page(book, page)
        try:
            data = render_texture(source, page, int(dpi))
        except (BookUnavailable, OSError, RuntimeError, ValueError, IndexError, ImportError):
            raise HTTPException(404, "This textbook page could not be rendered.") from None
        return Response(data, media_type="image/png")

    @app.get("/api/reader/books/{book}/pages/{page}/words")
    def reader_text(book: BookID, page: int, student: Learner):
        source = reader_page(book, page)
        try:
            return page_words(source, page)
        except (BookUnavailable, OSError, RuntimeError, ValueError, IndexError, ImportError):
            raise HTTPException(404, "Selectable text is unavailable for this page.") from None

    @app.put("/api/reader/books/{book}/position")
    def reader_position(book: BookID, body: ReadingPosition, student: Learner):
        reader_page(book, body.page)
        app.state.students.reading_position(student, book, body.page)
        return {"status": "ok"}

    @app.put("/api/reader/books/{book}/bookmarks/{page}")
    def reader_save_bookmark(book: BookID, page: int, body: ReadingBookmark, student: Learner):
        reader_page(book, page)
        app.state.students.reading_bookmark(student, book, page, body.note.strip())
        return {"status": "ok"}

    @app.delete("/api/reader/books/{book}/bookmarks/{page}")
    def reader_remove_bookmark(book: BookID, page: int, student: Learner):
        reader_page(book, page)
        app.state.students.reading_bookmark(student, book, page, None)
        return {"status": "ok"}

    @app.post("/api/tutor")
    def tutor(body: Ask, student: Learner, request: Request):
        enforce_rate_limit(request, "tutor", limit=12, window=60)
        question = body.question.strip()
        if len(question) < 2:
            raise HTTPException(422, "Enter a question.")
        response = public_evidence(app.state.tutor.ask_text(question, body.subject, body.grade))
        response["study_notes"] = (app.state.catalog.notes_for(question, body.grade, body.subject)
                                   if response["status"] != "ok" else [])
        return response

    @app.post("/api/tutor/image")
    def tutor_image(request: Request, student: Learner, grade: Annotated[str, Form()], subject: Annotated[Subject, Form()],
                    image: Annotated[UploadFile, File()], question: Annotated[str, Form(max_length=1200)] = ""):
        if grade not in {"11", "12"}:
            raise HTTPException(422, "Choose Class 11 or Class 12.")
        try:
            enforce_rate_limit(request, "tutor_image", limit=6, window=60)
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
    def practice(body: Practice, student: Learner, request: Request):
        chapter = catalog_entry(body.chapter_id) if body.chapter_id else None
        if chapter and (chapter["grade"], chapter["subject"]) != (body.grade, body.subject):
            raise HTTPException(422, "Choose a chapter in the selected class and subject.")
        if body.mode == "ai":
            enforce_rate_limit(request, "ai_practice", limit=4, window=60)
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
