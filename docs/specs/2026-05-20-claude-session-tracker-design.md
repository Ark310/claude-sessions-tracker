# Claude Session Tracker — Design Spec
**Date:** 2026-05-20  
**Status:** Approved

---

## Overview

A local-only desktop GUI application that tracks Claude Code sessions on the machine, displays real-time token usage, and allows session management (renaming, killing, deleting). Packaged as a single `.exe` (Python + CustomTkinter + PyInstaller). No network access — all data is read from Claude Code's local files. The entire application shuts down when the window is closed.

---

## Architecture

### Approach
Single Python process using a background thread (`watchdog`) for file-system event detection. Events flow through a thread-safe queue to the in-memory store, which the UI polls via `after()` on the main thread.

### Data Sources (read-only, Claude Code files)
| File/Directory | Data Extracted |
|---|---|
| `~/.claude/sessions/*.json` | Active session: PID, session ID, cwd, startedAt, status |
| `~/.claude/projects/<dir>/<session-id>.jsonl` | Per-message token usage: input, output, cache_read, cache_creation |
| `~/.claude/stats-cache.json` | Daily aggregates (supplementary, not primary source) |

Token counts are summed directly from JSONL `message.usage` fields — never estimated.

### Module Layout

```
claude-session-tracker/
├── main.py                        # Entry point — starts app, wires layers together
├── core/
│   ├── watcher.py                 # watchdog observer on ~/.claude/, emits change events
│   ├── parser.py                  # reads/parses Claude Code files into model objects
│   ├── store.py                   # in-memory state + SQLite for custom names
│   └── models.py                  # dataclasses: Session, TokenUsage, DailyStats
├── ui/
│   ├── app.py                     # CTk root window, tab bar, theme
│   ├── sessions_tab.py            # Sessions list view
│   ├── dashboard_tab.py           # Dashboard with charts
│   └── widgets/
│       └── charts.py              # Reusable bar + line chart widgets (matplotlib)
├── build/
│   └── build.py                   # PyInstaller build script → claude-tracker.exe
├── data/
│   └── tracker.db                 # SQLite (auto-created) — custom session names only
└── requirements.txt
```

### Data Flow
1. `watcher.py` detects FS events under `~/.claude/` → pushes typed events to queue
2. `parser.py` reads changed files → returns `Session` / `TokenUsage` model objects
3. `store.py` merges into in-memory state, persists custom names to SQLite
4. UI tabs call `store.get_*()` on each `after()` tick and refresh their widgets

---

## Sessions Tab

### Columns
| Column | Source |
|---|---|
| Status | Green dot (active) / Grey dot (ended) — live from sessions JSON |
| Name | Custom name from SQLite; defaults to session UUID |
| Session ID | UUID from Claude Code |
| Project Directory | `cwd` from session JSON |
| Started | `startedAt` timestamp |
| Duration | Live-updating for active; fixed for ended |
| Input Tokens | Sum of `input_tokens` across all JSONL messages |
| Output Tokens | Sum of `output_tokens` |
| Cache Read | Sum of `cache_read_input_tokens` |
| Cache Created | Sum of `cache_creation_input_tokens` |
| Actions | Kill (🔴) + Delete (🗑) buttons |

### Behaviors
- Default sort: Started descending (most recent first); column-header click re-sorts
- Search/filter bar: filters by name, project directory, or session ID
- **Inline rename:** click Name cell → editable field → Enter saves to SQLite
- **Kill button:** enabled only for active sessions; sends SIGTERM to PID; button greys out immediately
- **Delete button:** active or ended sessions; confirmation dialog ("Kill process + delete history files?"); terminates PID if alive, then deletes the `.jsonl` file
- Active session rows update token counts and duration in real-time as JSONL is appended

---

## Dashboard Tab

### Period Selector
Toggle buttons: `Day` | `Week` | `Month` — updates all charts and the breakdown table.

### Zone 1 — Period Summary

**4 Stat Cards (row):**
- Total Input Tokens
- Total Output Tokens
- Total Cache Read Tokens
- Active Sessions (live count)

**Bar Chart:**
Side-by-side bars for the selected period:
- Input Tokens (blue)
- Output Tokens (green)
- Cache Read Tokens (orange)
- Cache Created Tokens (purple)

Each bar labeled with its exact count.

**Line Chart:**
Trend lines over the selected period (one line per token type):
- X-axis: hours (Day view) or days (Week/Month view)
- Y-axis: token count

### Zone 2 — Session Breakdown Table
Sessions with activity in the selected period, sorted by Input Tokens descending.

| Column | Notes |
|---|---|
| Session Name | Custom name or UUID |
| Session ID | Full UUID |
| Project Directory | Working dir |
| Input Tokens | Actual sum |
| Output Tokens | Actual sum |
| Cache Read | Actual sum |
| Cache Created | Actual sum |
| Messages | Count of assistant messages |
| Duration | Total session duration |

Clicking a row navigates to that session in the Sessions tab.

---

## Storage

### SQLite (`data/tracker.db`)
Single table — custom session names only. Everything else is read live from Claude Code files.

```sql
CREATE TABLE session_names (
    session_id TEXT PRIMARY KEY,
    custom_name TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

### No other persistence
All token data, timestamps, and session metadata are read directly from `~/.claude/` at runtime. The DB exists solely to persist user-assigned names across app restarts.

---

## Packaging

- **Build tool:** PyInstaller (one-file mode → single `claude-tracker.exe`)
- **Window mode:** `--windowed` (no console window)
- **Icon:** custom `.ico` included in build
- **Output:** `dist/claude-tracker.exe`
- **Dependencies:** customtkinter, matplotlib, watchdog, pyinstaller

Running `python build/build.py` produces the final exe in `dist/`.

---

## Constraints

- No outbound network calls of any kind
- Reads `~/.claude/` with read-only access (except Kill/Delete actions which use OS process termination and file deletion)
- All token counts are actual values from JSONL — no estimates
- Full shutdown on window close (no tray, no background process)
- Works across all Claude Code sessions on the machine regardless of which directory they were started from (by watching the global `~/.claude/sessions/` directory)
