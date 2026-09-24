# Claude Session Tracker v1.3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the unrebuilt exe (still running v1.1 code), eliminate session-list flickering with true incremental updates, add a Model column showing which Claude model each session used, and ensure a reliable build pipeline that always produces a fresh exe in `dist/`.

**Architecture:** Three targeted code changes — `core/models.py` (add field), `core/parser.py` (extract model during token parsing), `ui/sessions_tab.py` (Model column + StringVar-based in-place updates) — followed by a fixed build script and a verified exe rebuild.

**Tech Stack:** Python 3.11, customtkinter 5.2.2, PyInstaller 6.6.0, tkinter (stdlib), pytest 8.1.1

---

## File Map

| File | Change |
|------|--------|
| `core/models.py` | Add `model: Optional[str] = None` field to `Session` |
| `core/parser.py` | `parse_token_usage` returns 3-tuple; callers updated; `Session` gets `model=` |
| `ui/sessions_tab.py` | Add Model column; replace destroy-recreate refresh with StringVar in-place updates |
| `build/build.py` | Fix distpath/workpath/specpath to `C:\BuildTemp\claude-tracker\`; explicit copy-back |
| `tests/test_models.py` | Test `model` field |
| `tests/test_parser.py` | Update `test_parse_token_usage` for 3-tuple; add model-extraction test |

---

## Task 1: Add `model` Field to Session Dataclass

**Files:**
- Modify: `core/models.py`
- Test: `tests/test_models.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_models.py`:

```python
def test_session_model_field_stored():
    s = Session(
        session_id="abc-123",
        pid=None,
        cwd="/home/user",
        started_at=datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc),
        status="ended",
        custom_name=None,
        model="claude-sonnet-4-6",
    )
    assert s.model == "claude-sonnet-4-6"


def test_session_model_field_defaults_to_none():
    s = Session(
        session_id="abc-123",
        pid=None,
        cwd="/home/user",
        started_at=datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc),
        status="ended",
        custom_name=None,
    )
    assert s.model is None
```

- [ ] **Step 2: Run test to verify it fails**

```
cd "C:\path\to\claude-sessions-tracker"
python -m pytest tests/test_models.py::test_session_model_field_stored tests/test_models.py::test_session_model_field_defaults_to_none -v
```

Expected: FAIL — `Session.__init__() got an unexpected keyword argument 'model'`

- [ ] **Step 3: Add the field to `core/models.py`**

In `core/models.py`, after `auto_name: Optional[str] = None` (line 43), add:

```python
    model: Optional[str] = None
```

The `Session` dataclass after the change (fields section only):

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
    model: Optional[str] = None
```

- [ ] **Step 4: Run all model tests**

```
python -m pytest tests/test_models.py -v
```

Expected: All 12 tests PASS

- [ ] **Step 5: Commit**

```
git -C "C:\path\to\claude-sessions-tracker" add core/models.py tests/test_models.py
git -C "C:\path\to\claude-sessions-tracker" commit -m "feat: add model field to Session dataclass"
```

---

## Task 2: Extract Model Name in `parse_token_usage`

**Files:**
- Modify: `core/parser.py`
- Test: `tests/test_parser.py`

- [ ] **Step 1: Write the failing tests**

Replace the existing `test_parse_token_usage` in `tests/test_parser.py` and add a model test:

```python
def test_parse_token_usage(tmp_path):
    f = tmp_path / "session.jsonl"
    messages = [
        {"type": "user", "timestamp": "2026-05-20T10:00:00Z", "message": {}},
        {"type": "assistant", "message": {"model": "claude-sonnet-4-6", "usage": {
            "input_tokens": 100, "output_tokens": 50,
            "cache_read_input_tokens": 10, "cache_creation_input_tokens": 5,
        }}},
        {"type": "assistant", "message": {"model": "claude-sonnet-4-6", "usage": {
            "input_tokens": 200, "output_tokens": 30,
            "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
        }}},
    ]
    _write_jsonl(f, messages)
    usage, msg_count, model = parse_token_usage(f)
    assert usage.input_tokens == 300
    assert usage.output_tokens == 80
    assert usage.cache_read_input_tokens == 10
    assert usage.cache_creation_input_tokens == 5
    assert msg_count == 2
    assert model == "claude-sonnet-4-6"


def test_parse_token_usage_missing_file(tmp_path):
    usage, count, model = parse_token_usage(tmp_path / "nonexistent.jsonl")
    assert usage.total() == 0
    assert count == 0
    assert model is None


def test_parse_token_usage_no_model_field(tmp_path):
    f = tmp_path / "session.jsonl"
    messages = [
        {"type": "assistant", "message": {"usage": {
            "input_tokens": 50, "output_tokens": 10,
            "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
        }}},
    ]
    _write_jsonl(f, messages)
    usage, msg_count, model = parse_token_usage(f)
    assert usage.input_tokens == 50
    assert model is None
```

- [ ] **Step 2: Run tests to verify they fail**

```
python -m pytest tests/test_parser.py::test_parse_token_usage tests/test_parser.py::test_parse_token_usage_missing_file tests/test_parser.py::test_parse_token_usage_no_model_field -v
```

Expected: FAIL — `cannot unpack non-iterable … 2-tuple`

- [ ] **Step 3: Update `parse_token_usage` in `core/parser.py`**

Replace the function (lines 69–92) with:

```python
def parse_token_usage(jsonl_path: Path) -> tuple[TokenUsage, int, Optional[str]]:
    usage = TokenUsage()
    message_count = 0
    model: Optional[str] = None
    try:
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if obj.get("type") == "assistant":
                        msg = obj.get("message", {})
                        u = msg.get("usage", {})
                        if u:
                            usage.input_tokens += u.get("input_tokens", 0)
                            usage.output_tokens += u.get("output_tokens", 0)
                            usage.cache_read_input_tokens += u.get("cache_read_input_tokens", 0)
                            usage.cache_creation_input_tokens += u.get("cache_creation_input_tokens", 0)
                            message_count += 1
                        if model is None:
                            model = msg.get("model") or None
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    return usage, message_count, model
```

- [ ] **Step 4: Update the two callers in `load_all_sessions` in `core/parser.py`**

**Caller 1** — inside the `sessions_dir` loop (around line 192):

Old:
```python
            if jsonl_path:
                usage, msg_count = parse_token_usage(jsonl_path)
                session.usage = usage
                session.message_count = msg_count
```

New:
```python
            if jsonl_path:
                usage, msg_count, model = parse_token_usage(jsonl_path)
                session.usage = usage
                session.message_count = msg_count
                session.model = model
```

**Caller 2** — inside the `projects_dir` loop (around line 206):

Old:
```python
                usage, msg_count = parse_token_usage(jsonl_file)
```

New:
```python
                usage, msg_count, model = parse_token_usage(jsonl_file)
```

And in the `Session(...)` constructor call in that same block, add `model=model` as a keyword argument. The full constructor call becomes:

```python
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
                    model=model,
                )
```

- [ ] **Step 5: Run all parser tests**

```
python -m pytest tests/test_parser.py -v
```

Expected: All 11 tests PASS

- [ ] **Step 6: Run full test suite**

```
python -m pytest -v
```

Expected: All tests PASS

- [ ] **Step 7: Commit**

```
git -C "C:\path\to\claude-sessions-tracker" add core/parser.py tests/test_parser.py
git -C "C:\path\to\claude-sessions-tracker" commit -m "feat: extract model name from JSONL assistant entries"
```

---

## Task 3: Add Model Column + Incremental Refresh to Sessions Tab

**Files:**
- Modify: `ui/sessions_tab.py`

No automated UI tests — manual verification steps are described at the end of this task.

- [ ] **Step 1: Update column definitions at the top of `ui/sessions_tab.py`**

Replace lines 13–15:

```python
_HEADERS    = ["",   "Type",  "Name",  "Session ID",  "Project Directory",  "Started",    "Duration", "Model",       "Input", "Output", "Cache R", "Cache C", "Actions"]
_COL_WIDTHS = [28,   130,     160,     250,           230,                  110,          80,         150,           70,      70,       70,        70,        80]
_CONTENT_MIN_W = sum(_COL_WIDTHS) + len(_COL_WIDTHS) * 9
```

- [ ] **Step 2: Update `_SORT_KEYS` dict in `SessionsTab`**

In `_SORT_KEYS` (lines 59–70), add the Model key after "Duration":

```python
    _SORT_KEYS: dict[str, Any] = {
        "Type":              lambda s: (1 if s.is_subagent else 0),
        "Name":              lambda s: s.display_name.lower(),
        "Session ID":        lambda s: s.session_id,
        "Project Directory": lambda s: s.cwd.lower(),
        "Started":           lambda s: s.started_at,
        "Duration":          lambda s: s.duration_seconds or 0.0,
        "Model":             lambda s: (s.model or "").lower(),
        "Input":             lambda s: s.usage.input_tokens,
        "Output":            lambda s: s.usage.output_tokens,
        "Cache R":           lambda s: s.usage.cache_read_input_tokens,
        "Cache C":           lambda s: s.usage.cache_creation_input_tokens,
    }
```

- [ ] **Step 3: Replace instance variable declarations in `__init__`**

Replace lines 78–79 (inside `__init__`):

Old:
```python
        self._row_frames: list[ctk.CTkFrame] = []
```

New:
```python
        self._row_frames: dict[str, ctk.CTkFrame] = {}
        self._row_vars: dict[str, dict[str, ctk.StringVar]] = {}
        self._row_status: dict[str, str] = {}
```

- [ ] **Step 4: Replace the full `refresh` method**

Replace the existing `refresh` method (lines 169–188) with:

```python
    def refresh(self):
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

        # Remove rows for sessions no longer in the filtered list
        current_ids = {s.session_id for s in sessions}
        gone = [sid for sid in list(self._row_frames) if sid not in current_ids]
        for sid in gone:
            self._row_frames[sid].destroy()
            del self._row_frames[sid]
            self._row_vars.pop(sid, None)
            self._row_status.pop(sid, None)

        # Update existing / create new rows
        for s in sessions:
            sid = s.session_id
            if sid in self._row_frames:
                old_status = self._row_status.get(sid)
                if old_status != s.status:
                    # Status changed (active→ended): recreate row in place
                    self._row_frames[sid].destroy()
                    del self._row_frames[sid]
                    del self._row_vars[sid]
                    del self._row_status[sid]
                    self._create_row(s)
                else:
                    self._update_row(s)
            else:
                self._create_row(s)

        # Reorder rows to match sorted order (pack_forget + repack, no widget recreation)
        for s in sessions:
            self._row_frames[s.session_id].pack_forget()
        for s in sessions:
            self._row_frames[s.session_id].pack(fill="x", pady=1)
```

- [ ] **Step 5: Add `_create_row` method**

Add after `refresh`, before `_add_row`:

```python
    def _create_row(self, session: Session):
        is_active = session.status == "active"
        row = ctk.CTkFrame(self._scroll, fg_color="#1e2a1e" if is_active else "#1e1e1e", corner_radius=4)
        row.pack(fill="x", pady=1)

        vars: dict[str, ctk.StringVar] = {}

        def _sv(key: str, value: str) -> ctk.StringVar:
            v = ctk.StringVar(value=value)
            vars[key] = v
            return v

        # col 0: status dot
        dot_sv = _sv("dot", "🟢" if is_active else "⚫")
        ctk.CTkLabel(row, textvariable=dot_sv, width=_COL_WIDTHS[0]).grid(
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
        name_sv = _sv("name", session.display_name)
        name_lbl = ctk.CTkLabel(row, textvariable=name_sv, width=_COL_WIDTHS[2], anchor="w", cursor="hand2")
        name_lbl.grid(row=0, column=2, padx=4, pady=3, sticky="w")
        name_lbl.bind("<Button-1>", lambda e, s=session, v=name_sv, lbl=name_lbl, r=row: self._start_rename(s, v, lbl, r))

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

        # col 5: started (static — never changes)
        ctk.CTkLabel(row, text=_fmt_started(session.started_at), width=_COL_WIDTHS[5], anchor="w",
                     font=ctk.CTkFont(size=10)).grid(row=0, column=5, padx=4, pady=3, sticky="w")

        # col 6: duration
        dur_sv = _sv("duration", fmt_duration(session.duration_seconds))
        ctk.CTkLabel(row, textvariable=dur_sv, width=_COL_WIDTHS[6], anchor="w",
                     font=ctk.CTkFont(size=10)).grid(row=0, column=6, padx=4, pady=3, sticky="w")

        # col 7: model
        model_sv = _sv("model", session.model or "—")
        ctk.CTkLabel(row, textvariable=model_sv, width=_COL_WIDTHS[7], anchor="w",
                     font=ctk.CTkFont(size=10)).grid(row=0, column=7, padx=4, pady=3, sticky="w")

        # cols 8–11: token counts
        token_keys = ["input", "output", "cache_r", "cache_c"]
        token_vals = [
            session.usage.input_tokens,
            session.usage.output_tokens,
            session.usage.cache_read_input_tokens,
            session.usage.cache_creation_input_tokens,
        ]
        for col_i, (key, val) in enumerate(zip(token_keys, token_vals), start=8):
            sv = _sv(key, fmt_tokens(val))
            ctk.CTkLabel(row, textvariable=sv, width=_COL_WIDTHS[col_i], anchor="e",
                         font=ctk.CTkFont(size=10)).grid(row=0, column=col_i, padx=4, pady=3)

        # col 12: actions
        acts = ctk.CTkFrame(row, fg_color="transparent", width=_COL_WIDTHS[12])
        acts.grid(row=0, column=12, padx=4, pady=3)
        if is_active and session.pid:
            ctk.CTkButton(acts, text="⏹", width=30, height=24,
                          fg_color="#6b1010", hover_color="#8b0000",
                          command=lambda s=session: self._kill(s)).pack(side="left", padx=1)
        ctk.CTkButton(acts, text="🗑", width=30, height=24,
                      fg_color="#3b3b3b", hover_color="#555",
                      command=lambda s=session: self._delete(s)).pack(side="left", padx=1)

        self._bind_scroll(row)
        self._row_frames[session.session_id] = row
        self._row_vars[session.session_id] = vars
        self._row_status[session.session_id] = session.status
```

- [ ] **Step 6: Add `_update_row` method**

Add immediately after `_create_row`:

```python
    def _update_row(self, session: Session):
        vars = self._row_vars.get(session.session_id, {})
        if "name" in vars:
            vars["name"].set(session.display_name)
        if "duration" in vars:
            vars["duration"].set(fmt_duration(session.duration_seconds))
        if "model" in vars:
            vars["model"].set(session.model or "—")
        if "input" in vars:
            vars["input"].set(fmt_tokens(session.usage.input_tokens))
        if "output" in vars:
            vars["output"].set(fmt_tokens(session.usage.output_tokens))
        if "cache_r" in vars:
            vars["cache_r"].set(fmt_tokens(session.usage.cache_read_input_tokens))
        if "cache_c" in vars:
            vars["cache_c"].set(fmt_tokens(session.usage.cache_creation_input_tokens))
        self._row_status[session.session_id] = session.status
```

- [ ] **Step 7: Delete the old `_add_row` method**

Remove the entire `_add_row` method (lines 190–259 in the original file). It is fully replaced by `_create_row`.

- [ ] **Step 8: Verify no references to `_add_row` remain**

```
python -m grep -n "_add_row" "ui/sessions_tab.py"
```

If any lines are found, remove or update them. Expected: no matches.

- [ ] **Step 9: Run the full test suite**

```
python -m pytest -v
```

Expected: All tests PASS (no UI tests for sessions_tab — verified manually below)

- [ ] **Step 10: Manual smoke-test (run the app)**

```
python main.py
```

Verify:
- Sessions tab shows "Model" column between Duration and Input
- Sessions list renders without any flash/flicker on load
- Wait 60 seconds — list updates smoothly (StringVars, no recreate flash)
- Click "⟳ Refresh Now" — instant update, no flicker
- Column header "Model" is clickable and sorts correctly
- Existing rename-on-click still works (click a name, edit, press Enter)
- Kill / Delete buttons still function

- [ ] **Step 11: Commit**

```
git -C "C:\path\to\claude-sessions-tracker" add ui/sessions_tab.py
git -C "C:\path\to\claude-sessions-tracker" commit -m "feat: add Model column and incremental flicker-free refresh to sessions tab"
```

---

## Task 4: Fix Build Script and Rebuild Exe

**Files:**
- Modify: `build/build.py`

- [ ] **Step 1: Rewrite `build/build.py`**

Replace the entire file contents with:

```python
"""Run `python build/build.py` from the project root to produce dist/claude-tracker.exe"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
BUILD_TMP = Path("C:/BuildTemp/claude-tracker")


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
    print(f"Backed up existing exe -> {dest.relative_to(ROOT)}")


def build():
    backup_existing()
    BUILD_TMP.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--windowed",
        "--name", "claude-tracker",
        "--distpath", str(BUILD_TMP / "dist"),
        "--workpath", str(BUILD_TMP / "build"),
        "--specpath", str(BUILD_TMP),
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

    built_exe = BUILD_TMP / "dist" / "claude-tracker.exe"
    dest_dir = ROOT / "dist"
    dest_dir.mkdir(exist_ok=True)
    dest = dest_dir / "claude-tracker.exe"
    shutil.copy2(str(built_exe), str(dest))
    print(f"\nBuild complete -> dist/claude-tracker.exe ({dest.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
```

- [ ] **Step 2: Run the full test suite one final time before building**

```
python -m pytest -v
```

Expected: All tests PASS. Do not proceed to build if any test fails.

- [ ] **Step 3: Run the build**

```
python build/build.py
```

Expected output ends with:
```
Build complete -> dist/claude-tracker.exe (XX,XXX,XXX bytes)
```

- [ ] **Step 4: Verify the exe timestamp is fresh**

```powershell
(Get-Item "dist\claude-tracker.exe").LastWriteTime
```

Expected: Today's date (2026-05-20) with a time reflecting the just-completed build (should be several minutes after 11:48 AM which was the old build).

- [ ] **Step 5: Verify backup was created**

```powershell
Get-ChildItem "dist\backup\"
```

Expected: `claude-tracker-v1.1.exe` (or next version number) present.

- [ ] **Step 6: Launch the new exe and verify v1.2+v1.3 features**

```
dist\claude-tracker.exe
```

Verify all of these are visible:
- [ ] App launches without a visible CMD window
- [ ] Sessions tab has columns: (dot) | Type | Name | Session ID | Project Directory | Started | Duration | **Model** | Input | Output | Cache R | Cache C | Actions
- [ ] "Type" column shows "Top-level" or "Subagent of <8-char-id>"
- [ ] "Model" column shows model names (e.g. `claude-sonnet-4-6`) or `—` if not yet parsed
- [ ] "⟳ Refresh Now" button appears top-right
- [ ] Scrolling — both vertical (mouse wheel) and horizontal (scrollbar) — works
- [ ] No flicker when the app is idle for 60 seconds
- [ ] No flicker when clicking "⟳ Refresh Now"

- [ ] **Step 7: Commit**

```
git -C "C:\path\to\claude-sessions-tracker" add build/build.py
git -C "C:\path\to\claude-sessions-tracker" commit -m "fix: build to C:\\BuildTemp to avoid Defender blocking; explicit copy-back to dist/"
```

---

## Self-Review Checklist

**Spec coverage:**
- ✅ Exe never updated → Task 4 fixes build pipeline and rebuilds
- ✅ Flickering → Task 3 replaces destroy-recreate with StringVar in-place updates
- ✅ Agent/subagent naming → Already in v1.2 code (Type column, auto_name); verified via Task 3 column layout
- ✅ Model column → Tasks 1+2+3 add field, extract it, display it
- ✅ 60s poll + manual refresh → Already in v1.2 code in `app.py` (preserved)

**Placeholder scan:** No TBDs, no "implement later", no incomplete steps.

**Type consistency:**
- `parse_token_usage` returns `tuple[TokenUsage, int, Optional[str]]` — all three callers destructure with `usage, msg_count, model = ...`
- `Session.model: Optional[str]` — used as `session.model or "—"` in UI
- `_row_frames: dict[str, ctk.CTkFrame]` — keyed by `session_id` string throughout
- `_row_vars: dict[str, dict[str, ctk.StringVar]]` — inner keys: `"dot"`, `"name"`, `"duration"`, `"model"`, `"input"`, `"output"`, `"cache_r"`, `"cache_c"` — all referenced consistently in `_update_row`
- Column indices in `_create_row`: 0=dot, 1=type, 2=name, 3=sid, 4=cwd, 5=started, 6=duration, 7=model, 8=input, 9=output, 10=cache_r, 11=cache_c, 12=actions — matches `_COL_WIDTHS` (13 entries)
