# Claude Session Tracker v1.2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reduce UI flickering with a 60s auto-refresh + manual Refresh button, add agent/subagent detection with auto-naming, a Type column in the Sessions tab, canvas-based bi-directional scroll, and automatic exe backup before each build.

**Architecture:** Changes layer across all modules — models gain two new fields (`parent_session_id`, `auto_name`) and an `is_subagent` property; parser gains `extract_agent_info()` that reads the first user message of `agent-*` JSONL files; the app's poll interval drops from 2 s to 60 s with a new Refresh button; the sessions tab gains a Type column and replaces `CTkScrollableFrame` with a `tk.Canvas` + `ttk.Scrollbar` pair for bi-directional scroll; build.py backs up the existing exe before each run.

**Tech Stack:** Python 3.12, CustomTkinter 5.2.2, tkinter Canvas + ttk.Scrollbar, pytest 8.1.1, PyInstaller 6.6.0

---

## Key Discovery — How Claude Code Marks Subagents

Subagent JSONL files live in `~/.claude/projects/` and are named `agent-<16-char-hex>.jsonl` (e.g. `agent-ab89ba68b1adea1ca.jsonl`). Every line in the file contains a `"sessionId"` field that holds the **parent** interactive session's UUID. The first `"type": "user"` line's `message.content` is the task prompt sent to the subagent; its first line becomes the `auto_name`.

Regular (top-level) sessions are UUID-named: `95cede35-b622-44df-97a5-487725005608.jsonl`.

Detection rule: `session_id.startswith("agent-")` → subagent.

---

## File Structure

| File | Change |
|---|---|
| `core/models.py` | Add `parent_session_id`, `auto_name` fields; add `is_subagent` property; update `display_name` |
| `core/parser.py` | Add `extract_agent_info()`; update `load_all_sessions()` to call it for agent sessions |
| `ui/app.py` | Change `_POLL_MS = 60_000`; add toolbar with Refresh button; add `_manual_refresh()` |
| `ui/sessions_tab.py` | Add Type column; replace `CTkScrollableFrame` with Canvas bi-scroll; bind mousewheel recursively |
| `build/build.py` | Add `backup_existing()` that moves old exe to `dist/backup/claude-tracker-v1.N.exe` |
| `tests/test_models.py` | 4 new tests for new fields/properties |
| `tests/test_parser.py` | 2 new tests for `extract_agent_info` |

---

### Task 1: Extend Session model with agent metadata

**Files:**
- Modify: `core/models.py:31-52`
- Modify: `tests/test_models.py`

- [ ] **Step 1: Write failing tests**

Add to the bottom of `tests/test_models.py` (keep the existing 6 tests intact):

```python
from datetime import timezone


def test_session_is_subagent_false_for_uuid():
    s = Session(
        session_id="abc12345-0000-0000-0000-000000000000",
        pid=None, cwd="", started_at=datetime.now(timezone.utc),
        status="ended", custom_name=None,
    )
    assert s.is_subagent is False


def test_session_is_subagent_true_for_agent_prefix():
    s = Session(
        session_id="agent-ab89ba68b1adea1ca",
        pid=None, cwd="", started_at=datetime.now(timezone.utc),
        status="ended", custom_name=None,
    )
    assert s.is_subagent is True


def test_session_display_name_falls_back_to_auto_name():
    s = Session(
        session_id="agent-ab89ba68b1adea1ca",
        pid=None, cwd="", started_at=datetime.now(timezone.utc),
        status="ended", custom_name=None,
        auto_name="Implement Task 1: Set up project",
    )
    assert s.display_name == "Implement Task 1: Set up project"


def test_session_custom_name_overrides_auto_name():
    s = Session(
        session_id="agent-ab89ba68b1adea1ca",
        pid=None, cwd="", started_at=datetime.now(timezone.utc),
        status="ended", custom_name="My Custom Name",
        auto_name="Auto Name",
    )
    assert s.display_name == "My Custom Name"
```

- [ ] **Step 2: Run tests to confirm they fail**

```
pytest tests/test_models.py::test_session_is_subagent_false_for_uuid tests/test_models.py::test_session_is_subagent_true_for_agent_prefix tests/test_models.py::test_session_display_name_falls_back_to_auto_name tests/test_models.py::test_session_custom_name_overrides_auto_name -v
```

Expected: 4 FAILED (AttributeError: no `is_subagent`, `auto_name`)

- [ ] **Step 3: Update Session dataclass in core/models.py**

Replace the entire `Session` dataclass (lines 31–52) with:

```python
@dataclass
class Session:
    session_id: str
    pid: Optional[int]
    cwd: str
    started_at: datetime
    status: Literal["active", "ended"]
    custom_name: Optional[str]
    usage: TokenUsage = field(default_factory=TokenUsage)
    updated_at: Optional[datetime] = None
    message_count: int = 0
    parent_session_id: Optional[str] = None
    auto_name: Optional[str] = None

    @property
    def display_name(self) -> str:
        return self.custom_name or self.auto_name or self.session_id

    @property
    def is_subagent(self) -> bool:
        return self.session_id.startswith("agent-")

    @property
    def duration_seconds(self) -> Optional[float]:
        if self.updated_at is not None:
            return (self.updated_at - self.started_at).total_seconds()
        return None
```

- [ ] **Step 4: Run all tests**

```
pytest tests/ -v
```

Expected: 23 passed (19 old + 4 new)

- [ ] **Step 5: Commit**

```
git add core/models.py tests/test_models.py
git commit -m "feat(v1.2): add parent_session_id, auto_name, is_subagent to Session"
```

---

### Task 2: Detect agent sessions and extract auto-name in parser

**Files:**
- Modify: `core/parser.py`
- Modify: `tests/test_parser.py`

The function `extract_agent_info(jsonl_path)` reads the file once, grabbing:
- `parent_session_id`: the `"sessionId"` field from the first line that has it
- `auto_name`: the first line of `message.content` from the first `"type": "user"` entry, truncated to 60 chars, stripped of leading `# * \`` characters

`load_all_sessions()` calls this only for files whose stem starts with `"agent-"`.

- [ ] **Step 1: Write failing tests**

Add to the bottom of `tests/test_parser.py`:

```python
def test_extract_agent_info(tmp_path):
    jsonl = tmp_path / "agent-abc123.jsonl"
    jsonl.write_text(
        '{"type":"user","sessionId":"parent-uuid-1234","message":{"role":"user",'
        '"content":"Implement Task 1: Set up project\\n\\nMore details here..."}}\n'
        '{"type":"assistant","sessionId":"parent-uuid-1234","message":{"role":"assistant",'
        '"usage":{"input_tokens":10,"output_tokens":5,'
        '"cache_read_input_tokens":0,"cache_creation_input_tokens":0}}}\n',
        encoding="utf-8",
    )
    from core.parser import extract_agent_info
    parent_sid, auto_name = extract_agent_info(jsonl)
    assert parent_sid == "parent-uuid-1234"
    assert auto_name == "Implement Task 1: Set up project"


def test_extract_agent_info_missing_file(tmp_path):
    from core.parser import extract_agent_info
    parent_sid, auto_name = extract_agent_info(tmp_path / "nonexistent.jsonl")
    assert parent_sid is None
    assert auto_name is None
```

- [ ] **Step 2: Run tests to confirm they fail**

```
pytest tests/test_parser.py::test_extract_agent_info tests/test_parser.py::test_extract_agent_info_missing_file -v
```

Expected: 2 FAILED (ImportError: cannot import name `extract_agent_info`)

- [ ] **Step 3: Add extract_agent_info to core/parser.py**

Insert the new function after `parse_session_file` (after line 29, before `parse_token_usage`):

```python
def extract_agent_info(jsonl_path: Path) -> tuple[Optional[str], Optional[str]]:
    parent_session_id: Optional[str] = None
    auto_name: Optional[str] = None
    try:
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if parent_session_id is None:
                        sid = obj.get("sessionId")
                        if sid:
                            parent_session_id = sid
                    if auto_name is None and obj.get("type") == "user":
                        content = obj.get("message", {}).get("content", "")
                        if isinstance(content, str) and content.strip():
                            first_line = content.strip().split("\n")[0]
                            auto_name = first_line[:60].strip(" #*`")
                        elif isinstance(content, list):
                            for block in content:
                                if isinstance(block, dict) and block.get("type") == "text":
                                    text = block.get("text", "")
                                    if text.strip():
                                        first_line = text.strip().split("\n")[0]
                                        auto_name = first_line[:60].strip(" #*`")
                                        break
                    if parent_session_id is not None and auto_name is not None:
                        break
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    return parent_session_id, auto_name
```

- [ ] **Step 4: Update the projects loop in load_all_sessions**

In `load_all_sessions`, find the inner `for jsonl_file in project_dir.glob("*.jsonl"):` loop (currently lines ~163–187). Replace the body of that loop with:

```python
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
                parent_session_id: Optional[str] = None
                auto_name: Optional[str] = None
                if session_id.startswith("agent-"):
                    parent_session_id, auto_name = extract_agent_info(jsonl_file)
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
                    parent_session_id=parent_session_id,
                    auto_name=auto_name,
                )
                sessions.append(session)
                seen_ids.add(session_id)
```

- [ ] **Step 5: Run all tests**

```
pytest tests/ -v
```

Expected: 25 passed (23 + 2 new)

- [ ] **Step 6: Commit**

```
git add core/parser.py tests/test_parser.py
git commit -m "feat(v1.2): detect agent sessions, extract parent_session_id and auto_name"
```

---

### Task 3: Reduce poll interval to 60 s and add Refresh button

**Files:**
- Modify: `ui/app.py`

No automated tests for this task (UI). Verify manually: launch the app, confirm the title bar says "Claude Session Tracker", the Refresh button appears top-right, and clicking it triggers an immediate data reload without waiting 60 s.

- [ ] **Step 1: Replace ui/app.py entirely**

```python
from __future__ import annotations
import customtkinter as ctk
from core.store import SessionStore
from core.watcher import ClaudeWatcher
from core.parser import load_all_sessions
from ui.sessions_tab import SessionsTab
from ui.dashboard_tab import DashboardTab

_POLL_MS = 60_000


class App(ctk.CTk):
    def __init__(self, store: SessionStore, watcher: ClaudeWatcher):
        super().__init__()
        self._store = store
        self._watcher = watcher
        self._poll_id: str | None = None

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title("Claude Session Tracker")
        self.geometry("1280x800")
        self.minsize(800, 600)

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_id = self.after(_POLL_MS, self._poll)

    def _build_ui(self):
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.pack(fill="x", padx=8, pady=(6, 0))
        ctk.CTkButton(
            toolbar, text="⟳ Refresh Now", width=120, height=28,
            command=self._manual_refresh,
        ).pack(side="right")

        self._tabs = ctk.CTkTabview(self)
        self._tabs.pack(fill="both", expand=True, padx=8, pady=(4, 8))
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
        self._sessions_tab.filter_to(session_id)

    def _manual_refresh(self):
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
        self._poll()

    def _poll(self):
        if not self.winfo_exists():
            return
        self._watcher.drain()
        sessions = load_all_sessions()
        self._store.update_sessions(sessions)
        current = self._tabs.get()
        if current == "Sessions":
            self._sessions_tab.refresh()
        else:
            self._dashboard_tab.refresh()
        self._poll_id = self.after(_POLL_MS, self._poll)

    def _on_close(self):
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
        self._watcher.stop()
        self.destroy()
```

- [ ] **Step 2: Run all tests**

```
pytest tests/ -v
```

Expected: 25 passed

- [ ] **Step 3: Commit**

```
git add ui/app.py
git commit -m "feat(v1.2): reduce auto-refresh to 60s, add manual Refresh Now button"
```

---

### Task 4: Add Type column and bi-directional scroll to Sessions tab

**Files:**
- Modify: `ui/sessions_tab.py`

**Column layout after this task (indices 0–11):**

| Index | Header | Width (px) |
|-------|--------|-----------|
| 0 | "" (status dot) | 28 |
| 1 | "Type" | 130 |
| 2 | "Name" | 160 |
| 3 | "Session ID" | 250 |
| 4 | "Project Directory" | 230 |
| 5 | "Started" | 110 |
| 6 | "Duration" | 80 |
| 7 | "Input" | 70 |
| 8 | "Output" | 70 |
| 9 | "Cache R" | 70 |
| 10 | "Cache C" | 70 |
| 11 | "Actions" | 80 |

**Scroll architecture:** A `tk.Canvas` wraps a single CTkFrame (`self._content`) that contains both the header row and the row container. `ttk.Scrollbar` instances handle v + h scroll. `_bind_scroll(widget)` recurses over every child widget after each row is added so that mousewheel scrolls the canvas from anywhere on the table.

The rename entry is now at grid column 2 (was 1) and uses `_COL_WIDTHS[2]` for its width.

- [ ] **Step 1: Replace ui/sessions_tab.py entirely**

```python
from __future__ import annotations
import tkinter as tk
from tkinter import ttk
from datetime import datetime
from typing import Any, Optional
import customtkinter as ctk
import psutil
from core.store import SessionStore
from core.models import Session
from core.parser import find_jsonl_for_session
from ui.widgets.charts import fmt_tokens

_HEADERS    = ["",   "Type",  "Name",  "Session ID",  "Project Directory",  "Started",    "Duration", "Input", "Output", "Cache R", "Cache C", "Actions"]
_COL_WIDTHS = [28,   130,     160,     250,           230,                  110,          80,         70,      70,       70,        70,        80]
_CONTENT_MIN_W = sum(_COL_WIDTHS) + len(_COL_WIDTHS) * 9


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
    import json as _json
    path = find_jsonl_for_session(session_id)
    if path and path.exists():
        path.unlink()
    from core.parser import CLAUDE_DIR
    sessions_dir = CLAUDE_DIR / "sessions"
    if sessions_dir.exists():
        for f in sessions_dir.glob("*.json"):
            try:
                data = _json.loads(f.read_text(encoding="utf-8"))
                if data.get("sessionId") == session_id:
                    f.unlink()
                    break
            except Exception:
                continue


class SessionsTab(ctk.CTkFrame):
    _SORT_KEYS: dict[str, Any] = {
        "Type":              lambda s: (1 if s.is_subagent else 0),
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

        # Canvas + dual scrollbars — header and rows scroll together
        table_outer = tk.Frame(self, bg="#1a1a1a")
        table_outer.pack(fill="both", expand=True, padx=8, pady=4)
        table_outer.grid_rowconfigure(0, weight=1)
        table_outer.grid_columnconfigure(0, weight=1)

        self._canvas = tk.Canvas(table_outer, bg="#1a1a1a", highlightthickness=0)
        v_scroll = ttk.Scrollbar(table_outer, orient="vertical", command=self._canvas.yview)
        h_scroll = ttk.Scrollbar(table_outer, orient="horizontal", command=self._canvas.xview)
        self._canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

        self._canvas.grid(row=0, column=0, sticky="nsew")
        v_scroll.grid(row=0, column=1, sticky="ns")
        h_scroll.grid(row=1, column=0, sticky="ew")

        # Single content frame inside canvas — header + rows both live here
        self._content = ctk.CTkFrame(self._canvas, fg_color="transparent")
        self._canvas_win = self._canvas.create_window((0, 0), window=self._content, anchor="nw")

        self._content.bind(
            "<Configure>",
            lambda e: self._canvas.configure(scrollregion=self._canvas.bbox("all")),
        )
        self._canvas.bind(
            "<Configure>",
            lambda e: self._canvas.itemconfigure(
                self._canvas_win, width=max(e.width, _CONTENT_MIN_W)
            ),
        )
        self._canvas.bind(
            "<MouseWheel>",
            lambda e: self._canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"),
        )

        # Header row
        hdr = ctk.CTkFrame(self._content, fg_color="#2b2b2b", corner_radius=6)
        hdr.pack(fill="x", pady=(0, 2))
        for i, (h, w) in enumerate(zip(_HEADERS, _COL_WIDTHS)):
            lbl = ctk.CTkLabel(hdr, text=h, width=w, anchor="w",
                               font=ctk.CTkFont(size=11, weight="bold"))
            lbl.grid(row=0, column=i, padx=4, pady=4, sticky="w")
            if h not in ("", "Actions"):
                lbl.configure(cursor="hand2")
                lbl.bind("<Button-1>", lambda e, col=h: self._on_sort(col))
        self._bind_scroll(hdr)

        # Row container (rows added by refresh())
        self._scroll = ctk.CTkFrame(self._content, fg_color="transparent")
        self._scroll.pack(fill="x")

        self.refresh()

    def _bind_scroll(self, widget: tk.Widget):
        widget.bind(
            "<MouseWheel>",
            lambda e: self._canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"),
            add="+",
        )
        for child in widget.winfo_children():
            self._bind_scroll(child)

    def filter_to(self, session_id: str) -> None:
        self._search_var.set(session_id[:8])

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

        key_fn = self._SORT_KEYS.get(self._sort_col, lambda s: s.started_at)
        sessions.sort(key=key_fn, reverse=not self._sort_asc)

        for s in sessions:
            self._add_row(s)

    def _add_row(self, session: Session):
        is_active = session.status == "active"
        row = ctk.CTkFrame(self._scroll, fg_color="#1e2a1e" if is_active else "#1e1e1e", corner_radius=4)
        row.pack(fill="x", pady=1)
        self._row_frames.append(row)

        # col 0: status dot
        ctk.CTkLabel(row, text="🟢" if is_active else "⚫", width=_COL_WIDTHS[0]).grid(
            row=0, column=0, padx=4, pady=3)

        # col 1: type
        if session.is_subagent:
            parent_short = (session.parent_session_id or "")[:8]
            type_text = f"Subagent of {parent_short}" if parent_short else "Subagent"
            type_color = "#6ab0f5"
        else:
            type_text = "Top-level"
            type_color = "#888888"
        ctk.CTkLabel(row, text=type_text, width=_COL_WIDTHS[1], anchor="w",
                     font=ctk.CTkFont(size=10), text_color=type_color).grid(
            row=0, column=1, padx=4, pady=3, sticky="w")

        # col 2: name — click to rename
        name_var = ctk.StringVar(value=session.display_name)
        name_lbl = ctk.CTkLabel(row, textvariable=name_var, width=_COL_WIDTHS[2], anchor="w", cursor="hand2")
        name_lbl.grid(row=0, column=2, padx=4, pady=3, sticky="w")
        name_lbl.bind("<Button-1>", lambda e, s=session, v=name_var, lbl=name_lbl, r=row: self._start_rename(s, v, lbl, r))

        # col 3: session ID (truncated)
        sid = session.session_id
        sid_display = sid[:22] + "…" if len(sid) > 22 else sid
        ctk.CTkLabel(row, text=sid_display, width=_COL_WIDTHS[3], anchor="w",
                     font=ctk.CTkFont(size=10)).grid(row=0, column=3, padx=4, pady=3, sticky="w")

        # col 4: project directory (truncated left)
        cwd = session.cwd
        cwd_display = "…" + cwd[-34:] if len(cwd) > 34 else cwd
        ctk.CTkLabel(row, text=cwd_display, width=_COL_WIDTHS[4], anchor="w",
                     font=ctk.CTkFont(size=10)).grid(row=0, column=4, padx=4, pady=3, sticky="w")

        # col 5: started
        ctk.CTkLabel(row, text=_fmt_started(session.started_at), width=_COL_WIDTHS[5], anchor="w",
                     font=ctk.CTkFont(size=10)).grid(row=0, column=5, padx=4, pady=3, sticky="w")

        # col 6: duration
        ctk.CTkLabel(row, text=fmt_duration(session.duration_seconds), width=_COL_WIDTHS[6], anchor="w",
                     font=ctk.CTkFont(size=10)).grid(row=0, column=6, padx=4, pady=3, sticky="w")

        # cols 7–10: token counts
        for col_i, val in enumerate([
            session.usage.input_tokens,
            session.usage.output_tokens,
            session.usage.cache_read_input_tokens,
            session.usage.cache_creation_input_tokens,
        ], start=7):
            ctk.CTkLabel(row, text=fmt_tokens(val), width=_COL_WIDTHS[col_i], anchor="e",
                         font=ctk.CTkFont(size=10)).grid(row=0, column=col_i, padx=4, pady=3)

        # col 11: actions
        acts = ctk.CTkFrame(row, fg_color="transparent", width=_COL_WIDTHS[11])
        acts.grid(row=0, column=11, padx=4, pady=3)
        if is_active and session.pid:
            ctk.CTkButton(acts, text="⏹", width=30, height=24,
                          fg_color="#6b1010", hover_color="#8b0000",
                          command=lambda s=session: self._kill(s)).pack(side="left", padx=1)
        ctk.CTkButton(acts, text="🗑", width=30, height=24,
                      fg_color="#3b3b3b", hover_color="#555",
                      command=lambda s=session: self._delete(s)).pack(side="left", padx=1)

        self._bind_scroll(row)

    def _start_rename(self, session: Session, name_var: ctk.StringVar, label: ctk.CTkLabel, row: ctk.CTkFrame):
        label.grid_remove()
        entry = ctk.CTkEntry(row, textvariable=name_var, width=_COL_WIDTHS[2])
        entry.grid(row=0, column=2, padx=4, pady=3, sticky="w")
        entry.focus_set()
        entry.select_range(0, "end")

        def commit(_event=None):
            entry.unbind("<Return>")
            entry.unbind("<FocusOut>")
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

        ctk.CTkButton(btn_row, text="Delete", fg_color="#8b0000", hover_color="#a00000",
                      command=confirm).pack(side="left", padx=8)
        ctk.CTkButton(btn_row, text="Cancel", command=dlg.destroy).pack(side="left", padx=8)
```

- [ ] **Step 2: Run all tests**

```
pytest tests/ -v
```

Expected: 25 passed

- [ ] **Step 3: Commit**

```
git add ui/sessions_tab.py
git commit -m "feat(v1.2): add Type column and bi-directional canvas scroll to sessions table"
```

---

### Task 5: Auto-backup old exe before each build

**Files:**
- Modify: `build/build.py`

No automated tests. Verify manually: run `python build/build.py` and confirm `dist/backup/claude-tracker-v1.1.exe` exists after the build, and `dist/claude-tracker.exe` is the new binary.

- [ ] **Step 1: Replace build/build.py entirely**

```python
"""Run `python build/build.py` from the project root to produce dist/claude-tracker.exe"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def backup_existing():
    existing = ROOT / "dist" / "claude-tracker.exe"
    if not existing.exists():
        return
    backup_dir = ROOT / "dist" / "backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    version = 1
    while (backup_dir / f"claude-tracker-v1.{version}.exe").exists():
        version += 1
    dest = backup_dir / f"claude-tracker-v1.{version}.exe"
    shutil.move(str(existing), str(dest))
    print(f"Backed up existing exe → {dest.relative_to(ROOT)}")


def build():
    backup_existing()
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--windowed",
        "--name", "claude-tracker",
        "--hidden-import", "customtkinter",
        "--hidden-import", "matplotlib.backends.backend_tkagg",
        "--hidden-import", "PIL._tkinter_finder",
        "--hidden-import", "watchdog.observers.winapi",
        "--hidden-import", "psutil._pswindows",
        "--collect-all", "customtkinter",
        "--collect-all", "numpy",
        str(ROOT / "main.py"),
    ]
    subprocess.run(cmd, check=True, cwd=ROOT)
    print("\nBuild complete → dist/claude-tracker.exe")


if __name__ == "__main__":
    build()
```

- [ ] **Step 2: Run all tests to confirm nothing broke**

```
pytest tests/ -v
```

Expected: 25 passed

- [ ] **Step 3: Run the build**

```
python build/build.py
```

Expected console output includes:
```
Backed up existing exe → dist\backup\claude-tracker-v1.1.exe
...
Build complete → dist/claude-tracker.exe
```

If Windows Defender blocks `runw.exe` during build, run the following workaround (builds to a temp directory outside the OneDrive path which Defender scrutinises):

```powershell
$env:TMPDIR = "C:\BuildTemp\claude-tracker"
New-Item -ItemType Directory -Force $env:TMPDIR
python build/build.py
```

Then copy the resulting exe back:
```powershell
Copy-Item "C:\BuildTemp\claude-tracker\dist\claude-tracker.exe" ".\dist\claude-tracker.exe"
```

- [ ] **Step 4: Commit build.py (do not commit the exe)**

```
git add build/build.py
git commit -m "feat(v1.2): auto-backup old exe to dist/backup/ before each build"
```

---

## Post-Implementation Verification

After all 5 tasks are complete and committed, run the full test suite one final time:

```
pytest tests/ -v
```

Expected: **25 passed**

Then launch the app manually:

```
python main.py
```

Check:
- [ ] "⟳ Refresh Now" button appears top-right
- [ ] No screen flicker while idle (no auto-refresh for 60 s)
- [ ] Clicking Refresh Now triggers immediate reload
- [ ] Sessions tab shows "Type" column: "Top-level" (grey) for regular sessions, "Subagent of <8-char-id>" (blue) for agent sessions
- [ ] Agent sessions show auto-extracted name in the Name column (first line of task prompt)
- [ ] Horizontal scrollbar appears at bottom of sessions table when window is narrow
- [ ] Mousewheel scrolls the table vertically from anywhere on the table
- [ ] Renaming a session still works (click Name cell → entry appears → Enter saves)
