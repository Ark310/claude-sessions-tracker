# Claude Session Tracker — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local-only desktop GUI that tracks all Claude Code sessions on the machine with real-time token usage, packaged as a single Windows exe.

**Architecture:** Single Python process. A background `watchdog` thread monitors `~/.claude/` for file-system changes and pushes events to a thread-safe queue. The UI polls every 2 seconds via `after()`, reloads session data from Claude Code's local files when changes are detected, and refreshes the active tab. Custom session names are persisted in a local SQLite database next to the exe. Everything exits cleanly when the window closes.

**Tech Stack:** Python 3.11+, CustomTkinter 5.2.2, matplotlib 3.8.4, watchdog 4.0.1, psutil 5.9.8, SQLite (stdlib), PyInstaller 6.6.0, pytest 8.1.1

---

## File Map

| File | Responsibility |
|---|---|
| `main.py` | Entry point — instantiates store, watcher, app; calls mainloop |
| `core/models.py` | Dataclasses: `Session`, `TokenUsage`, `DailyStats` |
| `core/parser.py` | Reads `~/.claude/` files; returns typed model objects; no side effects |
| `core/store.py` | Thread-safe in-memory state; SQLite for custom names; query methods |
| `core/watcher.py` | watchdog observer on `~/.claude/`; drainable event queue |
| `ui/app.py` | CTk root window; tab bar; after() poll wiring store/watcher to tabs |
| `ui/sessions_tab.py` | Scrollable sessions table; kill/delete/rename; sort; search filter |
| `ui/dashboard_tab.py` | Period selector; stat cards; charts; session breakdown table |
| `ui/widgets/charts.py` | `BarChart` and `LineChart` CTkFrame widgets (matplotlib embedded) |
| `build/build.py` | PyInstaller one-file build script → `dist/claude-tracker.exe` |
| `tests/test_models.py` | Unit tests for `TokenUsage` arithmetic and `Session` properties |
| `tests/test_parser.py` | Unit tests for parser functions using `tmp_path` fixture |
| `tests/test_store.py` | Unit tests for store state, SQLite persistence, query methods |

---

### Task 1: Scaffold project structure

**Files:**
- Create: `requirements.txt`
- Create: `core/__init__.py`, `ui/__init__.py`, `ui/widgets/__init__.py`, `tests/__init__.py`
- Create: `build/`, `data/` directories

- [ ] **Step 1: Initialize git repository**

Run from the project root `C:\path\to\claude-sessions-tracker`:

```powershell
git init
```

Expected: `Initialized empty Git repository in ...`

- [ ] **Step 2: Create directory structure and empty init files**

```powershell
New-Item -ItemType Directory -Force core, ui, "ui\widgets", tests, build, data
New-Item -ItemType File -Force "core\__init__.py", "ui\__init__.py", "ui\widgets\__init__.py", "tests\__init__.py"
```

- [ ] **Step 3: Create requirements.txt**

Create `requirements.txt`:

```
customtkinter==5.2.2
matplotlib==3.8.4
watchdog==4.0.1
psutil==5.9.8
pyinstaller==6.6.0
pytest==8.1.1
```

- [ ] **Step 4: Install dependencies**

```powershell
pip install -r requirements.txt
```

Expected: All packages install without error.

- [ ] **Step 5: Verify imports**

```powershell
python -c "import customtkinter; import matplotlib; import watchdog; import psutil; print('OK')"
```

Expected: `OK`

- [ ] **Step 6: Commit**

```powershell
git add requirements.txt core ui tests build data
git commit -m "feat: scaffold project structure and dependencies"
```

---

### Task 2: core/models.py

**Files:**
- Create: `core/models.py`
- Create: `tests/test_models.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_models.py`:

```python
from datetime import datetime, timezone
from core.models import TokenUsage, Session, DailyStats


def test_token_usage_addition():
    a = TokenUsage(input_tokens=100, output_tokens=50, cache_read_input_tokens=10, cache_creation_input_tokens=5)
    b = TokenUsage(input_tokens=200, output_tokens=30, cache_read_input_tokens=0, cache_creation_input_tokens=20)
    result = a + b
    assert result.input_tokens == 300
    assert result.output_tokens == 80
    assert result.cache_read_input_tokens == 10
    assert result.cache_creation_input_tokens == 25


def test_token_usage_total():
    u = TokenUsage(input_tokens=100, output_tokens=50, cache_read_input_tokens=10, cache_creation_input_tokens=5)
    assert u.total() == 165


def test_session_display_name_defaults_to_uuid():
    s = Session(
        session_id="abc-123",
        pid=None,
        cwd="/home/user",
        started_at=datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc),
        status="ended",
        custom_name=None,
    )
    assert s.display_name == "abc-123"


def test_session_display_name_uses_custom():
    s = Session(
        session_id="abc-123",
        pid=None,
        cwd="/home/user",
        started_at=datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc),
        status="ended",
        custom_name="My Project",
    )
    assert s.display_name == "My Project"


def test_session_duration_seconds():
    started = datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc)
    updated = datetime(2026, 5, 20, 10, 30, tzinfo=timezone.utc)
    s = Session(
        session_id="abc-123",
        pid=None,
        cwd="/home/user",
        started_at=started,
        status="ended",
        custom_name=None,
        updated_at=updated,
    )
    assert s.duration_seconds == 1800.0


def test_daily_stats_default_usage():
    d = DailyStats(date="2026-05-20")
    assert d.usage.total() == 0
    assert d.session_count == 0
```

- [ ] **Step 2: Run tests to verify they fail**

```powershell
pytest tests/test_models.py -v
```

Expected: `ImportError` — `core.models` not found.

- [ ] **Step 3: Create core/models.py**

```python
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0

    def total(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_read_input_tokens
            + self.cache_creation_input_tokens
        )

    def __add__(self, other: TokenUsage) -> TokenUsage:
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_input_tokens=self.cache_read_input_tokens + other.cache_read_input_tokens,
            cache_creation_input_tokens=self.cache_creation_input_tokens + other.cache_creation_input_tokens,
        )


@dataclass
class Session:
    session_id: str
    pid: Optional[int]
    cwd: str
    started_at: datetime
    status: str  # "active" | "ended"
    custom_name: Optional[str]
    usage: TokenUsage = field(default_factory=TokenUsage)
    updated_at: Optional[datetime] = None
    message_count: int = 0

    @property
    def display_name(self) -> str:
        return self.custom_name or self.session_id

    @property
    def duration_seconds(self) -> Optional[float]:
        if self.updated_at is not None:
            return (self.updated_at - self.started_at).total_seconds()
        return None


@dataclass
class DailyStats:
    date: str  # YYYY-MM-DD
    usage: TokenUsage = field(default_factory=TokenUsage)
    session_count: int = 0
    message_count: int = 0
```

- [ ] **Step 4: Run tests to verify they pass**

```powershell
pytest tests/test_models.py -v
```

Expected: All 6 tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add core/models.py tests/test_models.py
git commit -m "feat: add Session, TokenUsage, DailyStats models"
```

---

### Task 3: core/parser.py

**Files:**
- Create: `core/parser.py`
- Create: `tests/test_parser.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_parser.py`:

```python
import json
from datetime import datetime, timezone
from pathlib import Path
import pytest
from core.parser import (
    parse_session_file,
    parse_token_usage,
    extract_session_timestamps,
    load_cwd_map_from_history,
)


def _write_session_json(path: Path, pid: int, session_id: str, cwd: str, started_ms: int, status: str = "busy"):
    path.write_text(json.dumps({
        "pid": pid,
        "sessionId": session_id,
        "cwd": cwd,
        "startedAt": started_ms,
        "updatedAt": started_ms + 60_000,
        "status": status,
    }))


def _write_jsonl(path: Path, messages: list):
    path.write_text("\n".join(json.dumps(m) for m in messages))


def test_parse_session_file_active(tmp_path):
    f = tmp_path / "1234.json"
    _write_session_json(f, pid=1234, session_id="abc-123", cwd="C:\\Users\\test", started_ms=1_700_000_000_000)
    session = parse_session_file(f)
    assert session is not None
    assert session.session_id == "abc-123"
    assert session.pid == 1234
    assert session.cwd == "C:\\Users\\test"
    assert session.status == "active"


def test_parse_session_file_invalid(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("not json")
    assert parse_session_file(f) is None


def test_parse_token_usage(tmp_path):
    f = tmp_path / "session.jsonl"
    messages = [
        {"type": "user", "timestamp": "2026-05-20T10:00:00Z", "message": {}},
        {"type": "assistant", "message": {"usage": {
            "input_tokens": 100, "output_tokens": 50,
            "cache_read_input_tokens": 10, "cache_creation_input_tokens": 5,
        }}},
        {"type": "assistant", "message": {"usage": {
            "input_tokens": 200, "output_tokens": 30,
            "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
        }}},
    ]
    _write_jsonl(f, messages)
    usage, msg_count = parse_token_usage(f)
    assert usage.input_tokens == 300
    assert usage.output_tokens == 80
    assert usage.cache_read_input_tokens == 10
    assert usage.cache_creation_input_tokens == 5
    assert msg_count == 2


def test_parse_token_usage_missing_file(tmp_path):
    usage, count = parse_token_usage(tmp_path / "nonexistent.jsonl")
    assert usage.total() == 0
    assert count == 0


def test_extract_session_timestamps(tmp_path):
    f = tmp_path / "session.jsonl"
    messages = [
        {"type": "user", "timestamp": "2026-05-20T10:00:00Z"},
        {"type": "assistant", "timestamp": "2026-05-20T10:01:00Z"},
        {"type": "user", "timestamp": "2026-05-20T10:05:00Z"},
    ]
    _write_jsonl(f, messages)
    first, last = extract_session_timestamps(f)
    assert first == datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc)
    assert last == datetime(2026, 5, 20, 10, 5, tzinfo=timezone.utc)


def test_load_cwd_map_from_history(tmp_path):
    f = tmp_path / "history.jsonl"
    entries = [
        {"display": "/foo", "timestamp": 1000, "project": "C:\\Users\\test", "sessionId": "abc-123"},
        {"display": "/bar", "timestamp": 2000, "project": "C:\\Users\\work", "sessionId": "xyz-456"},
    ]
    f.write_text("\n".join(json.dumps(e) for e in entries))
    result = load_cwd_map_from_history(f)
    assert result["abc-123"] == "C:\\Users\\test"
    assert result["xyz-456"] == "C:\\Users\\work"
```

- [ ] **Step 2: Run tests to verify they fail**

```powershell
pytest tests/test_parser.py -v
```

Expected: `ImportError` — `core.parser` not found.

- [ ] **Step 3: Create core/parser.py**

```python
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from .models import Session, TokenUsage

CLAUDE_DIR = Path.home() / ".claude"


def parse_session_file(path: Path) -> Optional[Session]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        started_at = datetime.fromtimestamp(data["startedAt"] / 1000, tz=timezone.utc)
        updated_at = datetime.fromtimestamp(
            data.get("updatedAt", data["startedAt"]) / 1000, tz=timezone.utc
        )
        status = "active" if data.get("status") in ("busy", "idle") else "ended"
        return Session(
            session_id=data["sessionId"],
            pid=data.get("pid"),
            cwd=data.get("cwd", ""),
            started_at=started_at,
            status=status,
            custom_name=None,
            updated_at=updated_at,
        )
    except Exception:
        return None


def parse_token_usage(jsonl_path: Path) -> tuple[TokenUsage, int]:
    usage = TokenUsage()
    message_count = 0
    try:
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if obj.get("type") == "assistant":
                        u = obj.get("message", {}).get("usage", {})
                        if u:
                            usage.input_tokens += u.get("input_tokens", 0)
                            usage.output_tokens += u.get("output_tokens", 0)
                            usage.cache_read_input_tokens += u.get("cache_read_input_tokens", 0)
                            usage.cache_creation_input_tokens += u.get("cache_creation_input_tokens", 0)
                            message_count += 1
                except json.JSONDecodeError:
                    continue
    except (OSError, IOError):
        pass
    return usage, message_count


def extract_session_timestamps(
    jsonl_path: Path,
) -> tuple[Optional[datetime], Optional[datetime]]:
    first_ts: Optional[datetime] = None
    last_ts: Optional[datetime] = None
    try:
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    ts_str = obj.get("timestamp")
                    if ts_str:
                        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                        if first_ts is None:
                            first_ts = ts
                        last_ts = ts
                except (json.JSONDecodeError, ValueError):
                    continue
    except (OSError, IOError):
        pass
    return first_ts, last_ts


def load_cwd_map_from_history(history_path: Optional[Path] = None) -> dict[str, str]:
    path = history_path or (CLAUDE_DIR / "history.jsonl")
    cwd_map: dict[str, str] = {}
    if not path.exists():
        return cwd_map
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    sid = obj.get("sessionId")
                    project = obj.get("project")
                    if sid and project:
                        cwd_map[sid] = project
                except json.JSONDecodeError:
                    continue
    except (OSError, IOError):
        pass
    return cwd_map


def find_jsonl_for_session(
    session_id: str, projects_dir: Optional[Path] = None
) -> Optional[Path]:
    base = projects_dir or (CLAUDE_DIR / "projects")
    if not base.exists():
        return None
    for project_dir in base.iterdir():
        if not project_dir.is_dir():
            continue
        candidate = project_dir / f"{session_id}.jsonl"
        if candidate.exists():
            return candidate
    return None


def load_all_sessions() -> list[Session]:
    sessions: list[Session] = []
    seen_ids: set[str] = set()
    sessions_dir = CLAUDE_DIR / "sessions"
    projects_dir = CLAUDE_DIR / "projects"
    cwd_map = load_cwd_map_from_history()

    if sessions_dir.exists():
        for path in sessions_dir.glob("*.json"):
            session = parse_session_file(path)
            if session is None or session.session_id in seen_ids:
                continue
            jsonl_path = find_jsonl_for_session(session.session_id)
            if jsonl_path:
                usage, msg_count = parse_token_usage(jsonl_path)
                session.usage = usage
                session.message_count = msg_count
            sessions.append(session)
            seen_ids.add(session.session_id)

    if projects_dir.exists():
        for project_dir in projects_dir.iterdir():
            if not project_dir.is_dir():
                continue
            for jsonl_file in project_dir.glob("*.jsonl"):
                session_id = jsonl_file.stem
                if session_id in seen_ids:
                    continue
                usage, msg_count = parse_token_usage(jsonl_file)
                first_ts, last_ts = extract_session_timestamps(jsonl_file)
                stat = jsonl_file.stat()
                started_at = first_ts or datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc)
                updated_at = last_ts or datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                cwd = cwd_map.get(session_id, str(project_dir.name))
                session = Session(
                    session_id=session_id,
                    pid=None,
                    cwd=cwd,
                    started_at=started_at,
                    status="ended",
                    custom_name=None,
                    usage=usage,
                    updated_at=updated_at,
                    message_count=msg_count,
                )
                sessions.append(session)
                seen_ids.add(session_id)

    return sessions
```

- [ ] **Step 4: Run tests to verify they pass**

```powershell
pytest tests/test_parser.py -v
```

Expected: All 6 tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add core/parser.py tests/test_parser.py
git commit -m "feat: add Claude Code file parser"
```

---

### Task 4: core/store.py

**Files:**
- Create: `core/store.py`
- Create: `tests/test_store.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_store.py`:

```python
from datetime import datetime, timezone
from pathlib import Path
from core.models import Session, TokenUsage
from core.store import SessionStore


def _make_session(session_id: str, status: str = "ended", input_tokens: int = 100, started_day: str = "2026-05-20") -> Session:
    started_at = datetime.fromisoformat(f"{started_day}T10:00:00+00:00")
    return Session(
        session_id=session_id,
        pid=None,
        cwd="C:\\Users\\test",
        started_at=started_at,
        status=status,
        custom_name=None,
        usage=TokenUsage(input_tokens=input_tokens, output_tokens=50),
        updated_at=started_at,
        message_count=5,
    )


def test_update_and_get_sessions(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([_make_session("abc-123"), _make_session("xyz-456", status="active")])
    ids = {s.session_id for s in store.get_all_sessions()}
    assert "abc-123" in ids
    assert "xyz-456" in ids


def test_set_custom_name_persists(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([_make_session("abc-123")])
    store.set_custom_name("abc-123", "My Session")
    result = {s.session_id: s for s in store.get_all_sessions()}
    assert result["abc-123"].display_name == "My Session"


def test_custom_name_survives_reload(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([_make_session("abc-123")])
    store.set_custom_name("abc-123", "Renamed")
    store.update_sessions([_make_session("abc-123")])
    result = {s.session_id: s for s in store.get_all_sessions()}
    assert result["abc-123"].custom_name == "Renamed"


def test_remove_session(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([_make_session("abc-123"), _make_session("xyz-456")])
    store.remove_session("abc-123")
    ids = {s.session_id for s in store.get_all_sessions()}
    assert "abc-123" not in ids
    assert "xyz-456" in ids


def test_active_session_count(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([
        _make_session("a", status="active"),
        _make_session("b", status="active"),
        _make_session("c", status="ended"),
    ])
    assert store.get_active_session_count() == 2


def test_get_daily_stats(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([
        _make_session("a", input_tokens=100, started_day="2026-05-20"),
        _make_session("b", input_tokens=200, started_day="2026-05-20"),
        _make_session("c", input_tokens=50, started_day="2026-05-19"),
    ])
    stats = store.get_daily_stats(days=30)
    by_date = {s.date: s for s in stats}
    assert by_date["2026-05-20"].usage.input_tokens == 300
    assert by_date["2026-05-19"].usage.input_tokens == 50


def test_get_sessions_for_period(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([
        _make_session("a", started_day="2026-05-20"),
        _make_session("b", started_day="2026-05-15"),
        _make_session("c", started_day="2026-04-01"),
    ])
    result = store.get_sessions_for_period(days=7)
    ids = {s.session_id for s in result}
    assert "a" in ids
    assert "b" in ids
    assert "c" not in ids
```

- [ ] **Step 2: Run tests to verify they fail**

```powershell
pytest tests/test_store.py -v
```

Expected: `ImportError` — `core.store` not found.

- [ ] **Step 3: Create core/store.py**

```python
import sqlite3
import sys
import threading
from collections import defaultdict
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
            self._sessions = {}
            for s in sessions:
                s.custom_name = names.get(s.session_id)
                self._sessions[s.session_id] = s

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
                self._sessions[session_id].custom_name = name

    def remove_session(self, session_id: str):
        with self._lock:
            self._sessions.pop(session_id, None)
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("DELETE FROM session_names WHERE session_id = ?", (session_id,))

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
```

- [ ] **Step 4: Run tests to verify they pass**

```powershell
pytest tests/test_store.py -v
```

Expected: All 7 tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add core/store.py tests/test_store.py
git commit -m "feat: add session store with SQLite name persistence and query methods"
```

---

### Task 5: core/watcher.py

**Files:**
- Create: `core/watcher.py`

- [ ] **Step 1: Create core/watcher.py**

```python
import queue
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileSystemEvent

CLAUDE_DIR = Path.home() / ".claude"


class _Handler(FileSystemEventHandler):
    def __init__(self, event_queue: queue.Queue):
        self._queue = event_queue

    def on_created(self, event: FileSystemEvent):
        self._queue.put(("created", event.src_path))

    def on_modified(self, event: FileSystemEvent):
        self._queue.put(("modified", event.src_path))

    def on_deleted(self, event: FileSystemEvent):
        self._queue.put(("deleted", event.src_path))


class ClaudeWatcher:
    def __init__(self):
        self._queue: queue.Queue = queue.Queue()
        self._observer = Observer()
        self._handler = _Handler(self._queue)

    def start(self):
        if CLAUDE_DIR.exists():
            self._observer.schedule(self._handler, str(CLAUDE_DIR), recursive=True)
        self._observer.start()

    def stop(self):
        self._observer.stop()
        self._observer.join()

    def drain(self) -> bool:
        """Empty the event queue. Returns True if any events were present."""
        had_events = False
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
                had_events = True
            except queue.Empty:
                break
        return had_events
```

- [ ] **Step 2: Verify import**

```powershell
python -c "from core.watcher import ClaudeWatcher; w = ClaudeWatcher(); print('OK')"
```

Expected: `OK`

- [ ] **Step 3: Commit**

```powershell
git add core/watcher.py
git commit -m "feat: add watchdog file system observer for ~/.claude/"
```

---

### Task 6: ui/widgets/charts.py

**Files:**
- Create: `ui/widgets/charts.py`

- [ ] **Step 1: Create ui/widgets/charts.py**

```python
from __future__ import annotations
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import customtkinter as ctk

_COLORS = {
    "input":         "#4a9eff",
    "output":        "#4ecf74",
    "cache_read":    "#f0a030",
    "cache_created": "#b06aff",
    "bg":            "#1e1e1e",
    "fg":            "#cccccc",
    "grid":          "#333333",
}


def fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _style(ax, fig):
    fig.patch.set_facecolor(_COLORS["bg"])
    ax.set_facecolor(_COLORS["bg"])
    ax.tick_params(colors=_COLORS["fg"], labelsize=8)
    for spine in ax.spines.values():
        spine.set_color(_COLORS["grid"])
    ax.xaxis.label.set_color(_COLORS["fg"])
    ax.yaxis.label.set_color(_COLORS["fg"])
    ax.title.set_color(_COLORS["fg"])
    ax.yaxis.grid(True, color=_COLORS["grid"], linestyle="--", alpha=0.5)
    ax.set_axisbelow(True)


class BarChart(ctk.CTkFrame):
    def __init__(self, parent, title: str = "", **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._title = title
        self.fig = Figure(figsize=(5, 3), dpi=90)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def update(
        self,
        labels: list[str],
        input_vals: list[int],
        output_vals: list[int],
        cache_read_vals: list[int],
        cache_created_vals: list[int],
    ):
        self.ax.clear()
        _style(self.ax, self.fig)
        if not labels:
            self.canvas.draw()
            return
        import numpy as np
        x = np.arange(len(labels))
        w = 0.2
        self.ax.bar(x - 1.5 * w, input_vals,        w, label="Input",        color=_COLORS["input"])
        self.ax.bar(x - 0.5 * w, output_vals,       w, label="Output",       color=_COLORS["output"])
        self.ax.bar(x + 0.5 * w, cache_read_vals,   w, label="Cache Read",   color=_COLORS["cache_read"])
        self.ax.bar(x + 1.5 * w, cache_created_vals, w, label="Cache Created", color=_COLORS["cache_created"])
        self.ax.set_xticks(x)
        self.ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=7)
        self.ax.set_title(self._title, fontsize=9)
        self.ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: fmt_tokens(int(v))))
        self.ax.legend(fontsize=7, facecolor=_COLORS["bg"], labelcolor=_COLORS["fg"])
        self.fig.tight_layout()
        self.canvas.draw()


class LineChart(ctk.CTkFrame):
    def __init__(self, parent, title: str = "", **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._title = title
        self.fig = Figure(figsize=(5, 3), dpi=90)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def update(
        self,
        x_labels: list[str],
        input_vals: list[int],
        output_vals: list[int],
        cache_read_vals: list[int],
        cache_created_vals: list[int],
    ):
        self.ax.clear()
        _style(self.ax, self.fig)
        if not x_labels:
            self.canvas.draw()
            return
        x = list(range(len(x_labels)))
        self.ax.plot(x, input_vals,        marker="o", markersize=3, label="Input",        color=_COLORS["input"])
        self.ax.plot(x, output_vals,       marker="o", markersize=3, label="Output",       color=_COLORS["output"])
        self.ax.plot(x, cache_read_vals,   marker="o", markersize=3, label="Cache Read",   color=_COLORS["cache_read"])
        self.ax.plot(x, cache_created_vals, marker="o", markersize=3, label="Cache Created", color=_COLORS["cache_created"])
        self.ax.set_xticks(x)
        self.ax.set_xticklabels(x_labels, rotation=30, ha="right", fontsize=7)
        self.ax.set_title(self._title, fontsize=9)
        self.ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: fmt_tokens(int(v))))
        self.ax.legend(fontsize=7, facecolor=_COLORS["bg"], labelcolor=_COLORS["fg"])
        self.fig.tight_layout()
        self.canvas.draw()
```

- [ ] **Step 2: Verify import**

```powershell
python -c "from ui.widgets.charts import BarChart, LineChart, fmt_tokens; print('OK')"
```

Expected: `OK`

- [ ] **Step 3: Commit**

```powershell
git add ui/widgets/charts.py
git commit -m "feat: add embedded matplotlib bar and line chart widgets"
```

---

### Task 7: ui/sessions_tab.py

**Files:**
- Create: `ui/sessions_tab.py`

- [ ] **Step 1: Create ui/sessions_tab.py**

```python
from __future__ import annotations
from datetime import datetime, timezone
from typing import Optional
import customtkinter as ctk
import psutil
from core.store import SessionStore
from core.models import Session
from core.parser import find_jsonl_for_session
from ui.widgets.charts import fmt_tokens

_HEADERS   = ["",   "Name",  "Session ID",  "Project Directory",  "Started",    "Duration", "Input", "Output", "Cache R", "Cache C", "Actions"]
_COL_WIDTHS = [28,   160,     250,           230,                  110,          80,         70,      70,       70,        70,        80]


def fmt_duration(seconds: Optional[float]) -> str:
    if seconds is None:
        return "—"
    s = int(seconds)
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m {s % 60}s"
    return f"{s // 3600}h {(s % 3600) // 60}m"


def _fmt_started(dt: datetime) -> str:
    return dt.astimezone().strftime("%Y-%m-%d %H:%M")


def _kill_pid(pid: int):
    try:
        psutil.Process(pid).terminate()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass


def _delete_jsonl(session_id: str):
    path = find_jsonl_for_session(session_id)
    if path and path.exists():
        path.unlink()


class SessionsTab(ctk.CTkFrame):
    def __init__(self, parent, store: SessionStore, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._store = store
        self._sort_col = "Started"
        self._sort_asc = False
        self._filter_text = ""
        self._row_frames: list[ctk.CTkFrame] = []
        self._build_ui()

    def _build_ui(self):
        search_frame = ctk.CTkFrame(self, fg_color="transparent")
        search_frame.pack(fill="x", padx=8, pady=(8, 4))
        ctk.CTkLabel(search_frame, text="Filter:").pack(side="left", padx=(0, 6))
        self._search_var = ctk.StringVar()
        self._search_var.trace_add("write", lambda *_: self._on_filter())
        ctk.CTkEntry(
            search_frame, textvariable=self._search_var, width=320,
            placeholder_text="name, session ID, or directory…"
        ).pack(side="left")

        hdr = ctk.CTkFrame(self, fg_color="#2b2b2b", corner_radius=6)
        hdr.pack(fill="x", padx=8, pady=(0, 2))
        for i, (h, w) in enumerate(zip(_HEADERS, _COL_WIDTHS)):
            lbl = ctk.CTkLabel(hdr, text=h, width=w, anchor="w",
                               font=ctk.CTkFont(size=11, weight="bold"))
            lbl.grid(row=0, column=i, padx=4, pady=4, sticky="w")
            if h not in ("", "Actions"):
                lbl.configure(cursor="hand2")
                lbl.bind("<Button-1>", lambda e, col=h: self._on_sort(col))

        self._scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self._scroll.pack(fill="both", expand=True, padx=8, pady=4)
        self.refresh()

    def _on_filter(self):
        self._filter_text = self._search_var.get().lower()
        self.refresh()

    def _on_sort(self, col: str):
        if self._sort_col == col:
            self._sort_asc = not self._sort_asc
        else:
            self._sort_col = col
            self._sort_asc = False
        self.refresh()

    def refresh(self):
        for f in self._row_frames:
            f.destroy()
        self._row_frames.clear()

        sessions = self._store.get_all_sessions()
        ft = self._filter_text
        if ft:
            sessions = [
                s for s in sessions
                if ft in s.display_name.lower()
                or ft in s.session_id.lower()
                or ft in s.cwd.lower()
            ]

        _SORT_KEYS = {
            "Name":              lambda s: s.display_name.lower(),
            "Session ID":        lambda s: s.session_id,
            "Project Directory": lambda s: s.cwd.lower(),
            "Started":           lambda s: s.started_at,
            "Duration":          lambda s: s.duration_seconds or 0.0,
            "Input":             lambda s: s.usage.input_tokens,
            "Output":            lambda s: s.usage.output_tokens,
            "Cache R":           lambda s: s.usage.cache_read_input_tokens,
            "Cache C":           lambda s: s.usage.cache_creation_input_tokens,
        }
        key_fn = _SORT_KEYS.get(self._sort_col, lambda s: s.started_at)
        sessions.sort(key=key_fn, reverse=not self._sort_asc)

        for s in sessions:
            self._add_row(s)

    def _add_row(self, session: Session):
        is_active = session.status == "active"
        row = ctk.CTkFrame(self._scroll, fg_color="#1e2a1e" if is_active else "#1e1e1e", corner_radius=4)
        row.pack(fill="x", pady=1)
        self._row_frames.append(row)

        # Status dot
        ctk.CTkLabel(row, text="🟢" if is_active else "⚫", width=_COL_WIDTHS[0]).grid(row=0, column=0, padx=4, pady=3)

        # Name — click to rename
        name_var = ctk.StringVar(value=session.display_name)
        name_lbl = ctk.CTkLabel(row, textvariable=name_var, width=_COL_WIDTHS[1], anchor="w", cursor="hand2")
        name_lbl.grid(row=0, column=1, padx=4, pady=3, sticky="w")
        name_lbl.bind("<Button-1>", lambda e, s=session, v=name_var, lbl=name_lbl, r=row: self._start_rename(s, v, lbl, r))

        # Session ID (truncated)
        sid = session.session_id
        sid_display = sid[:22] + "…" if len(sid) > 22 else sid
        ctk.CTkLabel(row, text=sid_display, width=_COL_WIDTHS[2], anchor="w", font=ctk.CTkFont(size=10)).grid(row=0, column=2, padx=4, pady=3, sticky="w")

        # Project directory (truncated from left)
        cwd = session.cwd
        cwd_display = "…" + cwd[-34:] if len(cwd) > 34 else cwd
        ctk.CTkLabel(row, text=cwd_display, width=_COL_WIDTHS[3], anchor="w", font=ctk.CTkFont(size=10)).grid(row=0, column=3, padx=4, pady=3, sticky="w")

        # Started
        ctk.CTkLabel(row, text=_fmt_started(session.started_at), width=_COL_WIDTHS[4], anchor="w", font=ctk.CTkFont(size=10)).grid(row=0, column=4, padx=4, pady=3, sticky="w")

        # Duration
        ctk.CTkLabel(row, text=fmt_duration(session.duration_seconds), width=_COL_WIDTHS[5], anchor="w", font=ctk.CTkFont(size=10)).grid(row=0, column=5, padx=4, pady=3, sticky="w")

        # Token counts
        for col_i, val in enumerate([
            session.usage.input_tokens,
            session.usage.output_tokens,
            session.usage.cache_read_input_tokens,
            session.usage.cache_creation_input_tokens,
        ], start=6):
            ctk.CTkLabel(row, text=fmt_tokens(val), width=_COL_WIDTHS[col_i], anchor="e", font=ctk.CTkFont(size=10)).grid(row=0, column=col_i, padx=4, pady=3)

        # Actions
        acts = ctk.CTkFrame(row, fg_color="transparent", width=_COL_WIDTHS[10])
        acts.grid(row=0, column=10, padx=4, pady=3)
        if is_active and session.pid:
            ctk.CTkButton(acts, text="⏹", width=30, height=24,
                          fg_color="#6b1010", hover_color="#8b0000",
                          command=lambda s=session: self._kill(s)).pack(side="left", padx=1)
        ctk.CTkButton(acts, text="🗑", width=30, height=24,
                      fg_color="#3b3b3b", hover_color="#555",
                      command=lambda s=session: self._delete(s)).pack(side="left", padx=1)

    def _start_rename(self, session: Session, name_var: ctk.StringVar, label: ctk.CTkLabel, row: ctk.CTkFrame):
        label.grid_remove()
        entry = ctk.CTkEntry(row, textvariable=name_var, width=_COL_WIDTHS[1])
        entry.grid(row=0, column=1, padx=4, pady=3, sticky="w")
        entry.focus_set()
        entry.select_range(0, "end")

        def commit(_event=None):
            new_name = name_var.get().strip()
            if new_name:
                self._store.set_custom_name(session.session_id, new_name)
            entry.grid_remove()
            label.grid()

        entry.bind("<Return>", commit)
        entry.bind("<FocusOut>", commit)

    def _kill(self, session: Session):
        if session.pid:
            _kill_pid(session.pid)
        self.after(600, self.refresh)

    def _delete(self, session: Session):
        dlg = ctk.CTkToplevel(self)
        dlg.title("Confirm Delete")
        dlg.geometry("400x140")
        dlg.grab_set()
        ctk.CTkLabel(
            dlg,
            text=f"Kill process (if running) and delete history files for:\n\"{session.display_name}\"?",
            wraplength=360,
        ).pack(pady=18)
        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack()

        def confirm():
            if session.status == "active" and session.pid:
                _kill_pid(session.pid)
            _delete_jsonl(session.session_id)
            self._store.remove_session(session.session_id)
            dlg.destroy()
            self.refresh()

        ctk.CTkButton(btn_row, text="Delete", fg_color="#8b0000", hover_color="#a00000", command=confirm).pack(side="left", padx=8)
        ctk.CTkButton(btn_row, text="Cancel", command=dlg.destroy).pack(side="left", padx=8)
```

- [ ] **Step 2: Verify import**

```powershell
python -c "from ui.sessions_tab import SessionsTab; print('OK')"
```

Expected: `OK`

- [ ] **Step 3: Commit**

```powershell
git add ui/sessions_tab.py
git commit -m "feat: add sessions tab with kill, delete, rename, sort, and filter"
```

---

### Task 8: ui/dashboard_tab.py

**Files:**
- Create: `ui/dashboard_tab.py`

- [ ] **Step 1: Create ui/dashboard_tab.py**

```python
from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import Callable, Optional
import customtkinter as ctk
from core.store import SessionStore
from core.models import Session
from ui.widgets.charts import BarChart, LineChart, fmt_tokens
from ui.sessions_tab import fmt_duration

_PERIODS = {"Day": 1, "Week": 7, "Month": 30}


class _StatCard(ctk.CTkFrame):
    def __init__(self, parent, title: str, **kwargs):
        super().__init__(parent, fg_color="#2b2b2b", corner_radius=8, **kwargs)
        ctk.CTkLabel(self, text=title, font=ctk.CTkFont(size=11), text_color="#999999").pack(pady=(10, 2))
        self._var = ctk.StringVar(value="—")
        ctk.CTkLabel(self, textvariable=self._var, font=ctk.CTkFont(size=22, weight="bold")).pack(pady=(0, 10))

    def set(self, value: str):
        self._var.set(value)


class DashboardTab(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        store: SessionStore,
        navigate_to_session: Optional[Callable[[str], None]] = None,
        **kwargs,
    ):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._store = store
        self._navigate = navigate_to_session
        self._period = "Week"
        self._breakdown_rows: list[ctk.CTkFrame] = []
        self._build_ui()

    def _build_ui(self):
        # Period selector
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=8, pady=(8, 4))
        ctk.CTkLabel(top, text="Period:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(0, 8))
        self._period_btns: dict[str, ctk.CTkButton] = {}
        for label in _PERIODS:
            btn = ctk.CTkButton(top, text=label, width=72, height=28,
                                command=lambda l=label: self._set_period(l))
            btn.pack(side="left", padx=3)
            self._period_btns[label] = btn
        self._highlight()

        # Stat cards
        cards = ctk.CTkFrame(self, fg_color="transparent")
        cards.pack(fill="x", padx=8, pady=4)
        self._c_input  = _StatCard(cards, "Total Input Tokens")
        self._c_output = _StatCard(cards, "Total Output Tokens")
        self._c_cache  = _StatCard(cards, "Total Cache Read")
        self._c_active = _StatCard(cards, "Active Sessions")
        for c in (self._c_input, self._c_output, self._c_cache, self._c_active):
            c.pack(side="left", fill="x", expand=True, padx=4)

        # Charts
        charts_row = ctk.CTkFrame(self, fg_color="transparent")
        charts_row.pack(fill="both", expand=True, padx=8, pady=4)
        self._bar = BarChart(charts_row, title="Token Usage by Period")
        self._bar.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self._line = LineChart(charts_row, title="Token Trend")
        self._line.pack(side="left", fill="both", expand=True, padx=(4, 0))

        # Session breakdown
        ctk.CTkLabel(self, text="Session Breakdown", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=12, pady=(4, 0))
        self._breakdown = ctk.CTkScrollableFrame(self, fg_color="transparent", height=190)
        self._breakdown.pack(fill="x", padx=8, pady=(2, 8))

        self.refresh()

    def _set_period(self, label: str):
        self._period = label
        self._highlight()
        self.refresh()

    def _highlight(self):
        for label, btn in self._period_btns.items():
            btn.configure(fg_color="#1f6aa5" if label == self._period else "#3b3b3b")

    def refresh(self):
        days = _PERIODS[self._period]
        daily = self._store.get_daily_stats(days=days)
        period_sessions = self._store.get_sessions_for_period(days=days)

        # Stat cards
        total_in    = sum(d.usage.input_tokens              for d in daily)
        total_out   = sum(d.usage.output_tokens             for d in daily)
        total_cache = sum(d.usage.cache_read_input_tokens   for d in daily)
        self._c_input.set(fmt_tokens(total_in))
        self._c_output.set(fmt_tokens(total_out))
        self._c_cache.set(fmt_tokens(total_cache))
        self._c_active.set(str(self._store.get_active_session_count()))

        # Chart data
        if self._period == "Day":
            labels, in_v, out_v, cr_v, cc_v = self._hourly(period_sessions)
        else:
            labels = [d.date[5:] for d in daily]  # MM-DD
            in_v  = [d.usage.input_tokens              for d in daily]
            out_v = [d.usage.output_tokens             for d in daily]
            cr_v  = [d.usage.cache_read_input_tokens   for d in daily]
            cc_v  = [d.usage.cache_creation_input_tokens for d in daily]

        self._bar.update(labels, in_v, out_v, cr_v, cc_v)
        self._line.update(labels, in_v, out_v, cr_v, cc_v)

        # Breakdown table
        for f in self._breakdown_rows:
            f.destroy()
        self._breakdown_rows.clear()

        hdrs   = ["Name",  "Session ID",  "Project Dir",  "Input", "Output", "Cache R", "Cache C", "Msgs", "Duration"]
        widths = [150,      210,           190,            80,      80,       70,        70,        50,     85]

        hdr_row = ctk.CTkFrame(self._breakdown, fg_color="#2b2b2b", corner_radius=4)
        hdr_row.pack(fill="x", pady=(0, 1))
        self._breakdown_rows.append(hdr_row)
        for i, (h, w) in enumerate(zip(hdrs, widths)):
            ctk.CTkLabel(hdr_row, text=h, width=w, anchor="w",
                         font=ctk.CTkFont(size=10, weight="bold")).grid(row=0, column=i, padx=4, pady=2)

        for s in sorted(period_sessions, key=lambda s: s.usage.input_tokens, reverse=True):
            self._add_breakdown_row(s, widths)

    def _hourly(self, sessions: list[Session]):
        buckets: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
        for s in sessions:
            h = s.started_at.astimezone(timezone.utc).hour
            buckets[h][0] += s.usage.input_tokens
            buckets[h][1] += s.usage.output_tokens
            buckets[h][2] += s.usage.cache_read_input_tokens
            buckets[h][3] += s.usage.cache_creation_input_tokens
        hours = sorted(buckets)
        return (
            [f"{h:02d}:00" for h in hours],
            [buckets[h][0] for h in hours],
            [buckets[h][1] for h in hours],
            [buckets[h][2] for h in hours],
            [buckets[h][3] for h in hours],
        )

    def _add_breakdown_row(self, session: Session, widths: list[int]):
        sid_display = session.session_id[:20] + "…" if len(session.session_id) > 20 else session.session_id
        cwd_display = "…" + session.cwd[-26:] if len(session.cwd) > 26 else session.cwd
        cells = [
            (session.display_name,                              "w"),
            (sid_display,                                       "w"),
            (cwd_display,                                       "w"),
            (fmt_tokens(session.usage.input_tokens),            "e"),
            (fmt_tokens(session.usage.output_tokens),           "e"),
            (fmt_tokens(session.usage.cache_read_input_tokens), "e"),
            (fmt_tokens(session.usage.cache_creation_input_tokens), "e"),
            (str(session.message_count),                        "e"),
            (fmt_duration(session.duration_seconds),            "e"),
        ]
        row = ctk.CTkFrame(self._breakdown, fg_color="#1e1e1e", corner_radius=4)
        row.pack(fill="x", pady=1)
        self._breakdown_rows.append(row)
        for i, ((text, anchor), w) in enumerate(zip(cells, widths)):
            ctk.CTkLabel(row, text=text, width=w, anchor=anchor,
                         font=ctk.CTkFont(size=10)).grid(row=0, column=i, padx=4, pady=2)
        if self._navigate:
            row.bind("<Button-1>", lambda e, sid=session.session_id: self._navigate(sid))
            row.configure(cursor="hand2")
```

- [ ] **Step 2: Verify import**

```powershell
python -c "from ui.dashboard_tab import DashboardTab; print('OK')"
```

Expected: `OK`

- [ ] **Step 3: Commit**

```powershell
git add ui/dashboard_tab.py
git commit -m "feat: add dashboard tab with period selector, stat cards, and session breakdown"
```

---

### Task 9: ui/app.py + main.py

**Files:**
- Create: `ui/app.py`
- Create: `main.py`

- [ ] **Step 1: Create ui/app.py**

```python
from __future__ import annotations
import customtkinter as ctk
from core.store import SessionStore
from core.watcher import ClaudeWatcher
from core.parser import load_all_sessions
from ui.sessions_tab import SessionsTab
from ui.dashboard_tab import DashboardTab

_POLL_MS = 2000


class App(ctk.CTk):
    def __init__(self, store: SessionStore, watcher: ClaudeWatcher):
        super().__init__()
        self._store = store
        self._watcher = watcher

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title("Claude Session Tracker")
        self.geometry("1280x800")
        self.minsize(1000, 600)

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(_POLL_MS, self._poll)

    def _build_ui(self):
        self._tabs = ctk.CTkTabview(self)
        self._tabs.pack(fill="both", expand=True, padx=8, pady=8)
        self._tabs.add("Sessions")
        self._tabs.add("Dashboard")

        self._sessions_tab = SessionsTab(self._tabs.tab("Sessions"), self._store)
        self._sessions_tab.pack(fill="both", expand=True)

        self._dashboard_tab = DashboardTab(
            self._tabs.tab("Dashboard"),
            self._store,
            navigate_to_session=self._go_to_session,
        )
        self._dashboard_tab.pack(fill="both", expand=True)

    def _go_to_session(self, session_id: str):
        self._tabs.set("Sessions")
        self._sessions_tab._search_var.set(session_id[:8])

    def _poll(self):
        self._watcher.drain()
        sessions = load_all_sessions()
        self._store.update_sessions(sessions)
        current = self._tabs.get()
        if current == "Sessions":
            self._sessions_tab.refresh()
        else:
            self._dashboard_tab.refresh()
        self.after(_POLL_MS, self._poll)

    def _on_close(self):
        self._watcher.stop()
        self.destroy()
```

- [ ] **Step 2: Create main.py**

```python
from core.store import SessionStore
from core.watcher import ClaudeWatcher
from core.parser import load_all_sessions
from ui.app import App


def main():
    store = SessionStore()
    store.update_sessions(load_all_sessions())
    watcher = ClaudeWatcher()
    watcher.start()
    App(store, watcher).mainloop()


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Run the app and verify manually**

```powershell
python main.py
```

Verify the following:
- App window opens in dark theme with "Claude Session Tracker" title
- Sessions tab shows your actual Claude Code sessions with correct token counts
- Session names are editable inline (click the name)
- Dashboard tab loads with Week period selected, stat cards show real totals
- Bar and line charts render with correct labels
- Period toggle (Day/Week/Month) updates both charts and breakdown table
- Closing the window exits cleanly with no hanging process

- [ ] **Step 4: Commit**

```powershell
git add ui/app.py main.py
git commit -m "feat: wire app, store, and watcher into runnable desktop application"
```

---

### Task 10: build/build.py

**Files:**
- Create: `build/build.py`

- [ ] **Step 1: Create build/build.py**

```python
"""Run `python build/build.py` from the project root to produce dist/claude-tracker.exe"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def build():
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--windowed",
        "--name", "claude-tracker",
        "--hidden-import", "customtkinter",
        "--hidden-import", "matplotlib.backends.backend_tkagg",
        "--hidden-import", "PIL._tkinter_finder",
        "--collect-all", "customtkinter",
        str(ROOT / "main.py"),
    ]
    subprocess.run(cmd, check=True, cwd=ROOT)
    print("\nBuild complete → dist/claude-tracker.exe")


if __name__ == "__main__":
    build()
```

- [ ] **Step 2: Run the build**

```powershell
python build/build.py
```

Expected: PyInstaller completes without error. `dist/claude-tracker.exe` is produced (expect ~60-90 MB).

- [ ] **Step 3: Test the exe**

```powershell
.\dist\claude-tracker.exe
```

Verify:
- App opens identically to `python main.py`
- Sessions tab shows real session data
- Token counts match what `python main.py` shows
- Kill, Delete, and Rename all work
- Dashboard charts render correctly
- Closing the exe exits with no leftover processes

- [ ] **Step 4: Commit**

```powershell
git add build/build.py
git commit -m "feat: add PyInstaller build script → dist/claude-tracker.exe"
```

---

## Self-Review

### Spec Coverage

| Spec requirement | Task |
|---|---|
| Sessions tab — flat list, all columns | Task 7 |
| Inline rename saves to SQLite | Task 7 `_start_rename`, Task 4 |
| Kill button — terminate process only | Task 7 `_kill` + `_kill_pid` |
| Delete button — kill + delete files, confirmation dialog | Task 7 `_delete` |
| Search/filter bar | Task 7 `_on_filter` |
| Column-header click to sort | Task 7 `_on_sort` |
| Dashboard Day/Week/Month toggle | Task 8 `_set_period` |
| 4 stat cards (input, output, cache read, active) | Task 8 `_StatCard` |
| Bar chart — side-by-side bars, exact labels | Task 6 `BarChart` |
| Line chart — one line per token type | Task 6 `LineChart` |
| Session breakdown table sorted by input tokens | Task 8 `refresh` |
| Clicking breakdown row navigates to Sessions tab | Task 8 `_add_breakdown_row`, Task 9 `_go_to_session` |
| Real-time updates via watchdog + 2-second poll | Task 5, Task 9 `_poll` |
| All token counts from actual JSONL `usage` fields | Task 3 `parse_token_usage` |
| Custom names persist across restarts | Task 4 SQLite |
| Single exe, full shutdown on window close | Task 9 `_on_close`, Task 10 |
| No outbound network calls | N/A — no network code anywhere |
| Tracks sessions from any directory on machine | Task 3 `load_all_sessions` scans `~/.claude/projects/` globally |
| Session ID displayed from Claude Code | Task 7 — Session ID column |
| Historical (ended) sessions shown | Task 3 JSONL scan for sessions not in `sessions/` |

All 19 requirements covered. No gaps.

### Placeholder Scan
None found.

### Type Consistency
- `TokenUsage.__add__` defined Task 2, consumed in Task 4 `get_daily_stats`
- `Session.display_name` property defined Task 2, used in Tasks 7 and 8
- `fmt_tokens` defined in `ui/widgets/charts.py` Task 6, imported by Tasks 7 and 8
- `fmt_duration` defined in `ui/sessions_tab.py` Task 7, imported by Task 8
- `ClaudeWatcher.drain()` defined Task 5, called in Task 9 `_poll`
- `SessionStore.get_sessions_for_period(days)` defined Task 4, called in Task 8
- `SessionStore.get_daily_stats(days)` defined Task 4, called in Task 8

All consistent across tasks.
