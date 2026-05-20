from __future__ import annotations
from datetime import datetime
from typing import Any, Optional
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
    import json as _json
    # Delete JSONL conversation file
    path = find_jsonl_for_session(session_id)
    if path and path.exists():
        path.unlink()
    # Delete the PID-named session stub from ~/.claude/sessions/ to prevent it reappearing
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

        ctk.CTkButton(btn_row, text="Delete", fg_color="#8b0000", hover_color="#a00000", command=confirm).pack(side="left", padx=8)
        ctk.CTkButton(btn_row, text="Cancel", command=dlg.destroy).pack(side="left", padx=8)
