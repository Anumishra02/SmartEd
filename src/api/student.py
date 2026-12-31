"""Persistent student activity, practice estimates and spaced review."""
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import secrets
import sqlite3

from .curriculum import SUBJECTS

INTERVALS = (1, 3, 7, 14, 30)
ZONE = timezone(timedelta(hours=5, minutes=30))


def today():
    return datetime.now(ZONE).date()


def utc_timestamp(value):
    stamp = datetime.fromisoformat(value)
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


class StudentStore:
    def __init__(self, file):
        self.file = file
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS learners (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '', grade INTEGER NOT NULL DEFAULT 11
                );
                CREATE TABLE IF NOT EXISTS lessons (
                    owner_id TEXT NOT NULL, chapter_id TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0, saved INTEGER NOT NULL DEFAULT 0,
                    opened_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(owner_id, chapter_id)
                );
                CREATE TABLE IF NOT EXISTS reviews (
                    owner_id TEXT NOT NULL, chapter_id TEXT NOT NULL,
                    stage INTEGER NOT NULL, due TEXT NOT NULL, last_review TEXT NOT NULL,
                    PRIMARY KEY(owner_id, chapter_id)
                );
                CREATE TABLE IF NOT EXISTS reader_positions (
                    owner_id TEXT NOT NULL, book_id TEXT NOT NULL, page INTEGER NOT NULL,
                    PRIMARY KEY(owner_id, book_id)
                );
                CREATE TABLE IF NOT EXISTS reader_bookmarks (
                    owner_id TEXT NOT NULL, book_id TEXT NOT NULL, page INTEGER NOT NULL, note TEXT NOT NULL,
                    PRIMARY KEY(owner_id, book_id, page)
                );
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.file, timeout=8)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def identify(self, token):
        with self.connection() as db:
            if token and len(token) == 43 and db.execute("SELECT 1 FROM learners WHERE id=? AND user_id IS NULL", (token,)).fetchone():
                return token, False
            token = secrets.token_urlsafe(32)
            db.execute("INSERT INTO learners (id) VALUES (?)", (token,))
        return token, True

    def profile(self, owner):
        with self.connection() as db:
            return dict(db.execute("SELECT name, grade FROM learners WHERE id=?", (owner,)).fetchone())

    def update_profile(self, owner, name, grade):
        with self.connection() as db:
            db.execute("UPDATE learners SET name=?, grade=? WHERE id=?", (name, grade, owner))
        return self.profile(owner)

    def lesson(self, owner, chapter, completed=None, saved=None):
        with self.connection() as db:
            db.execute("""INSERT INTO lessons(owner_id, chapter_id, completed, saved) VALUES (?, ?, coalesce(?, 0), coalesce(?, 0))
                          ON CONFLICT(owner_id, chapter_id) DO UPDATE SET opened_at=CURRENT_TIMESTAMP,
                          completed=coalesce(?, lessons.completed), saved=coalesce(?, lessons.saved)""",
                       (owner, chapter, completed, saved, completed, saved))

    def reading_state(self, owner, book, total):
        with self.connection() as db:
            position = db.execute("SELECT page FROM reader_positions WHERE owner_id=? AND book_id=?", (owner, book)).fetchone()
            marks = db.execute("""SELECT page, note FROM reader_bookmarks WHERE owner_id=? AND book_id=?
                                AND page BETWEEN 1 AND ? ORDER BY page""", (owner, book, total)).fetchall()
        return {"page": position["page"] if position and 1 <= position["page"] <= total else None,
                "bookmarks": [dict(mark) for mark in marks]}

    def reading_position(self, owner, book, page):
        with self.connection() as db:
            db.execute("""INSERT INTO reader_positions VALUES (?, ?, ?) ON CONFLICT(owner_id, book_id)
                          DO UPDATE SET page=excluded.page""", (owner, book, page))

    def reading_bookmark(self, owner, book, page, note):
        with self.connection() as db:
            if note is None:
                db.execute("DELETE FROM reader_bookmarks WHERE owner_id=? AND book_id=? AND page=?", (owner, book, page))
            else:
                db.execute("""INSERT INTO reader_bookmarks VALUES (?, ?, ?, ?) ON CONFLICT(owner_id, book_id, page)
                              DO UPDATE SET note=excluded.note""", (owner, book, page, note))

    def review(self, owner, chapter, recalled, *, missed_again=False):
        now = today()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT stage, due FROM reviews WHERE owner_id=? AND chapter_id=?", (owner, chapter)).fetchone()
            if recalled and prior and prior["due"] > now.isoformat() and not missed_again:
                return prior["due"]
            previous_stage = prior["stage"] if prior and not missed_again else -1
            stage = min(previous_stage + 1, len(INTERVALS) - 1) if recalled else -1
            due = (now + timedelta(days=INTERVALS[max(stage, 0)])).isoformat()
            db.execute("""INSERT INTO reviews VALUES (?, ?, ?, ?, ?) ON CONFLICT(owner_id, chapter_id)
                          DO UPDATE SET stage=excluded.stage, due=excluded.due, last_review=excluded.last_review""",
                       (owner, chapter, stage, due, datetime.now(timezone.utc).isoformat(sep=" ")))
        return due

    def dashboard(self, owner, curriculum, grade):
        with self.connection() as db:
            lessons = [dict(row) for row in db.execute("SELECT * FROM lessons WHERE owner_id=? ORDER BY opened_at DESC, rowid DESC", (owner,))]
            records = db.execute("""SELECT session_id, public_quiz, evaluation_results, coalesce(submitted_at, created_at) as activity
                                  FROM quiz_sessions WHERE owner_id=? AND submitted=1 ORDER BY activity, rowid""", (owner,)).fetchall()
            reviews = {row["chapter_id"]: dict(row) for row in db.execute("SELECT * FROM reviews WHERE owner_id=?", (owner,))}
        in_grade = {chapter["id"]: chapter for chapter in curriculum.list(grade)}
        state = {row["chapter_id"]: {"completed": bool(row["completed"]), "saved": bool(row["saved"])}
                 for row in lessons if row["chapter_id"] in in_grade}
        latest, history, days = {}, [], defaultdict(int)
        for record in records:
            quiz, feedback = json.loads(record["public_quiz"]), json.loads(record["evaluation_results"])
            if quiz["class"] != grade:
                continue
            activity = utc_timestamp(record["activity"])
            date = activity.astimezone(ZONE).date().isoformat()
            days[date] += len(feedback["evaluations"])
            history.append({"session_id": record["session_id"], "subject": quiz["subject"], "date": date,
                            "score": feedback["score"], "maximum_score": feedback["maximum_score"], "mode": quiz.get("mode")})
            evaluations = {item["question_id"]: item for item in feedback["evaluations"]}
            for question in quiz["questions"]:
                result = evaluations[question["question_id"]]
                if quiz.get("mode") == "curriculum" and question.get("item_id") and result["status"] == "graded":
                    latest[question["item_id"]] = (question["chapter_id"], result["is_correct"], activity)
        by_subject = defaultdict(list)
        due = {key: review["due"] for key, review in reviews.items() if key in in_grade}
        missed = set()
        for key, correct, activity in latest.values():
            if key not in in_grade:
                continue
            by_subject[in_grade[key]["subject"]].append(correct)
            if not correct and (key not in reviews or activity > utc_timestamp(reviews[key]["last_review"])):
                due[key] = activity.astimezone(ZONE).date().isoformat()
                missed.add(key)
        revision = [{**in_grade[key], "due": date, "ready": date <= today().isoformat(), "missed": key in missed}
                    for key, date in sorted(due.items(), key=lambda item: (item[1], item[0]))]
        subjects = []
        for subject in SUBJECTS:
            observations = by_subject[subject]
            count, correct = len(observations), sum(observations)
            subjects.append({"subject": subject, "attempted": count, "correct": correct,
                             "estimate": round(100 * (correct + 2) / (count + 4)) if count >= 3 else None,
                             "chapters": sum(c["subject"] == subject for c in in_grade.values())})
        week = [(today() - timedelta(days=offset)).isoformat() for offset in range(6, -1, -1)]
        return {"state": state, "continue_id": next(iter(state), None), "subjects": subjects, "revision": revision,
                "recent": history[-10:][::-1], "quiz_count": len(history), "answered": sum(days.values()),
                "completed": sum(row["completed"] for row in state.values()),
                "practiced_chapters": sorted({key for key, _, _ in latest.values() if key in in_grade}),
                "week": [{"date": date, "count": days[date]} for date in week]}
