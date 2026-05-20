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

_HEADERS    = ["",   "Type",  "Name",  "Session ID",  "Project Directory",  "Started",    "Duration", "Model",       "Input", "Output", "Cache R", "Cache C", "Actions"]
_COL_WIDTHS = [28,   130,     160,     250,           230,                  110,          80,         150,           70,      70,       70,        70,        80]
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
        "Model":             lambda s: (s.model or "").lower(),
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
        self._row_frames: dict[str, ctk.CTkFrame] = {}
        self._row_vars: dict[str, dict[str, ctk.StringVar]] = {}
        self._row_status: dict[str, str] = {}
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
            add="+",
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

        # Row container inside content frame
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

    def _create_row(self, session: Session):
        is_active = session.status == "active"
        row = ctk.CTkFrame(self._scroll, fg_color="#1e2a1e" if is_active else "#1e1e1e", corner_radius=4)
        row.pack(fill="x", pady=1)

        row_vars: dict[str, ctk.StringVar] = {}

        def _sv(key: str, value: str) -> ctk.StringVar:
            v = ctk.StringVar(value=value)
            row_vars[key] = v
            return v

        # col 0: status dot
        ctk.CTkLabel(row, textvariable=_sv("dot", "🟢" if is_active else "⚫"),
                     width=_COL_WIDTHS[0]).grid(row=0, column=0, padx=4, pady=3)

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

        # col 5: started (static)
        ctk.CTkLabel(row, text=_fmt_started(session.started_at), width=_COL_WIDTHS[5], anchor="w",
                     font=ctk.CTkFont(size=10)).grid(row=0, column=5, padx=4, pady=3, sticky="w")

        # col 6: duration
        ctk.CTkLabel(row, textvariable=_sv("duration", fmt_duration(session.duration_seconds)),
                     width=_COL_WIDTHS[6], anchor="w", font=ctk.CTkFont(size=10)).grid(
            row=0, column=6, padx=4, pady=3, sticky="w")

        # col 7: model
        ctk.CTkLabel(row, textvariable=_sv("model", session.model or "—"),
                     width=_COL_WIDTHS[7], anchor="w", font=ctk.CTkFont(size=10)).grid(
            row=0, column=7, padx=4, pady=3, sticky="w")

        # cols 8–11: token counts
        for col_i, (key, val) in enumerate(zip(
            ["input", "output", "cache_r", "cache_c"],
            [session.usage.input_tokens, session.usage.output_tokens,
             session.usage.cache_read_input_tokens, session.usage.cache_creation_input_tokens],
        ), start=8):
            ctk.CTkLabel(row, textvariable=_sv(key, fmt_tokens(val)),
                         width=_COL_WIDTHS[col_i], anchor="e",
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
        self._row_vars[session.session_id] = row_vars
        self._row_status[session.session_id] = session.status

    def _update_row(self, session: Session):
        row_vars = self._row_vars.get(session.session_id, {})
        if "name" in row_vars:
            row_vars["name"].set(session.display_name)
        if "duration" in row_vars:
            row_vars["duration"].set(fmt_duration(session.duration_seconds))
        if "model" in row_vars:
            row_vars["model"].set(session.model or "—")
        if "input" in row_vars:
            row_vars["input"].set(fmt_tokens(session.usage.input_tokens))
        if "output" in row_vars:
            row_vars["output"].set(fmt_tokens(session.usage.output_tokens))
        if "cache_r" in row_vars:
            row_vars["cache_r"].set(fmt_tokens(session.usage.cache_read_input_tokens))
        if "cache_c" in row_vars:
            row_vars["cache_c"].set(fmt_tokens(session.usage.cache_creation_input_tokens))
        self._row_status[session.session_id] = session.status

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
