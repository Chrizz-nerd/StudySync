"""Daily counters shared by the web server and its rendering process."""
import hashlib
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import config


class ServiceError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


class IncompleteLesson(ServiceError):
    """A single malformed lesson can be requested again without retrying other slides."""


def client_id(request):
    host = request.client.host if request.client else "unknown"
    return hashlib.sha256(host.encode()).hexdigest()


def check_usage(client=None, *, upload=False, chat=False, ai=0, commit=False):
    """Check or atomically reserve a set of counters. All dates use UTC."""
    if config.PERSONAL_MODE:
        return
    day = datetime.now(timezone.utc).date().isoformat()
    limits = []
    if upload:
        limits.append((f"uploads:{client}", 1, config.DAILY_UPLOADS, "Upload"))
    if chat:
        limits.append((f"chats:{client}", 1, config.DAILY_CHATS, "Chat"))
    if ai:
        limits.append(("ai", ai, config.DAILY_AI_CALLS, "StudySync AI request"))
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(config.DATA_DIR / "usage.sqlite3", timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS usage (day TEXT, k TEXT, n INTEGER, PRIMARY KEY(day,k))")
        db.execute("DELETE FROM usage WHERE day < ?", (day,))
        for key, count, cap, label in limits:
            row = db.execute("SELECT n FROM usage WHERE day=? AND k=?", (day, key)).fetchone()
            if (row[0] if row else 0) + count > cap:
                raise ServiceError(f"{label} limit of {cap} per day reached or insufficient for this deck. "
                                   "Limits reset at 00:00 UTC.", 429)
            if commit:
                db.execute("INSERT INTO usage VALUES(?,?,?) ON CONFLICT(day,k) "
                           "DO UPDATE SET n=n+excluded.n", (day, key, count))


def refund_upload(owner):
    """Release a failed upload without refunding upstream attempts."""
    if config.PERSONAL_MODE:
        return
    day = datetime.now(timezone.utc).date().isoformat()
    with closing(sqlite3.connect(config.DATA_DIR / "usage.sqlite3", timeout=10)) as db, db:
        db.execute("UPDATE usage SET n=max(n-1,0) WHERE day=? AND k=?", (day, f"uploads:{owner}"))
