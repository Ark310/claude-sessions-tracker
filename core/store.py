import dataclasses
import sqlite3
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from .models import Session, DailyStats, TokenUsage


def _get_db_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "data"
    return Path(__file__).parent.parent / "data"


_DEFAULT_DB = _get_db_dir() / "tracker.db"


class SessionStore:
    def __init__(self, db_path: Path = _DEFAULT_DB):
        self._lock = threading.Lock()
        self._sessions: dict[str, Session] = {}
        self._db_path = db_path
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS session_names (
                    session_id TEXT PRIMARY KEY,
                    custom_name TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)

    def _load_custom_names(self) -> dict[str, str]:
        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute("SELECT session_id, custom_name FROM session_names").fetchall()
        return {row[0]: row[1] for row in rows}

    def update_sessions(self, sessions: list[Session]):
        names = self._load_custom_names()
        with self._lock:
            self._sessions = {
                s.session_id: dataclasses.replace(s, custom_name=names.get(s.session_id))
                for s in sessions
            }

    def get_all_sessions(self) -> list[Session]:
        with self._lock:
            return list(self._sessions.values())

    def set_custom_name(self, session_id: str, name: str):
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO session_names (session_id, custom_name, updated_at) VALUES (?, ?, ?)",
                (session_id, name, datetime.now(timezone.utc).isoformat()),
            )
        with self._lock:
            if session_id in self._sessions:
                self._sessions[session_id] = dataclasses.replace(
                    self._sessions[session_id], custom_name=name
                )

    def remove_session(self, session_id: str):
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("DELETE FROM session_names WHERE session_id = ?", (session_id,))
        with self._lock:
            self._sessions.pop(session_id, None)

    def get_active_session_count(self) -> int:
        with self._lock:
            return sum(1 for s in self._sessions.values() if s.status == "active")

    def get_daily_stats(self, days: int = 30) -> list[DailyStats]:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
        daily: dict[str, DailyStats] = {}
        with self._lock:
            sessions = list(self._sessions.values())
        for s in sessions:
            day = s.started_at.astimezone(timezone.utc).strftime("%Y-%m-%d")
            if day < cutoff:
                continue
            if day not in daily:
                daily[day] = DailyStats(date=day)
            daily[day].usage = daily[day].usage + s.usage
            daily[day].session_count += 1
            daily[day].message_count += s.message_count
        return sorted(daily.values(), key=lambda d: d.date)

    def get_sessions_for_period(self, days: int) -> list[Session]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        with self._lock:
            return [s for s in self._sessions.values() if s.started_at >= cutoff]
